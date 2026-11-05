"""Runs Whisper auto-sync in the background, one book at a time.

The status lives in memory (the reader asks for it every few seconds). The expensive part,
the transcripts, is cached on disk, so a job that was cancelled or cut short by closing the
app skips every finished audio file next time.
"""
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from sqlmodel import Session

from app.config import LIBRARY_DIR
from app.database import engine
from app.models import Book, MarkerSource, SyncMarker, total_duration
from app.services.alignment import TimedWord, find_page_starts, keep_auto_markers, normalize

logger = logging.getLogger(__name__)

TRANSCRIBE_SHARE = 0.95  # transcribing is ~95% of the work; matching and saving are the rest


@dataclass
class AlignmentStatus:
    state: str = "idle"  # idle | running | done | failed | cancelled
    progress: float = 0.0  # 0 to 1
    message: str = ""
    markers_added: int = 0


def read_pages(pdf_path: Path) -> list[list[str]]:
    """Every page's text as normalized words; pages[0] is page 1."""
    with pdfium.PdfDocument(pdf_path) as pdf:
        return [normalize(page.get_textpage().get_text_range()) for page in pdf]


class AlignmentJobs:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._statuses: dict[int, AlignmentStatus] = {}
        self._running_book: int | None = None
        self._cancel = threading.Event()  # a thread-safe flag, like a CancellationToken
        self._model: Any = None  # loaded once, then reused for every book
        self._device = ""

    def status(self, book_id: int) -> AlignmentStatus:
        return self._statuses.get(book_id, AlignmentStatus())

    def start(self, book_id: int) -> bool:
        """False if Whisper is already busy (with this or another book)."""
        with self._lock:  # two quick clicks can't start two jobs
            if self._running_book is not None:
                return False
            self._running_book = book_id
            self._cancel.clear()
            self._statuses[book_id] = AlignmentStatus(state="running", message="Starting...")
        threading.Thread(target=self._run, args=(book_id,), daemon=True).start()
        return True

    def is_running(self, book_id: int) -> bool:
        return self._running_book == book_id

    def cancel(self, book_id: int) -> None:
        if self._running_book == book_id:
            self._cancel.set()  # checked between transcript segments
            self._statuses[book_id].message = "Cancelling... (finishing the current step)"

    def _run(self, book_id: int) -> None:
        # Imported here, not at the top: faster-whisper is heavy, and most app starts never use it
        from app.services.transcription import Cancelled

        status = self._statuses[book_id]
        try:
            status.markers_added = self._align(book_id, status)
            status.state, status.progress = "done", 1.0
            status.message = f"Added {status.markers_added} auto markers"
        except Cancelled:
            status.state = "cancelled"
            status.message = "Cancelled. Finished parts are saved and skipped next time."
        except Exception as error:
            logger.exception("Auto-sync failed")
            status.state, status.message = "failed", f"Auto-sync failed: {error}"
        finally:
            with self._lock:
                self._running_book = None

    def _align(self, book_id: int, status: AlignmentStatus) -> int:
        from app.services.transcription import load_model

        # Read what we need, then close the session: transcribing takes many minutes
        with Session(engine) as session:
            book = session.get(Book, book_id)
            if book is None or book.book_file_path is None:
                raise ValueError("this book has no PDF")
            tracks = sorted(book.audio_tracks, key=lambda track: track.order_index)
            files = [(LIBRARY_DIR / t.file_path, t.duration_seconds or 0.0) for t in tracks]
            pdf_path = LIBRARY_DIR / book.book_file_path
            folder = LIBRARY_DIR / book.folder_name
            total = total_duration(book) or 1.0

        status.message = "Reading the PDF"
        pages = read_pages(pdf_path)

        if self._model is None:
            status.message = "Loading Whisper (the first time it downloads, about 150 MB)"
            self._model, self._device = load_model()

        transcript: list[TimedWord] = []
        done_seconds = 0.0  # where this file starts on the whole-book timeline
        for number, (audio_path, duration) in enumerate(files, start=1):
            transcribing = f"Transcribing part {number} of {len(files)} ({self._device})"
            status.message = f"Preparing part {number} of {len(files)} (finding speech)"

            # Default arguments freeze this loop's values; a plain closure would see the last loop's
            def on_progress(
                fraction: float, start: float = done_seconds, length: float = duration, text: str = transcribing
            ) -> None:
                status.progress = TRANSCRIBE_SHARE * (start + fraction * length) / total
                if not self._cancel.is_set():
                    status.message = text  # the first words have arrived

            cache_path = folder / f"transcript_{number:03d}.json"
            for word, seconds in self._transcribe(audio_path, cache_path, on_progress):
                # One spoken "word" can hold several ("well-known"); file time -> whole-book time
                transcript.extend((piece, done_seconds + seconds) for piece in normalize(word))
            done_seconds += duration

        status.message = "Matching pages"
        status.progress = TRANSCRIBE_SHARE
        return self._save(book_id, find_page_starts(pages, transcript))

    def _transcribe(
        self, audio_path: Path, cache_path: Path, on_progress: Callable[[float], None]
    ) -> list[tuple[str, float]]:
        from app.services.transcription import Cancelled, load_model, transcribe_track

        try:
            return transcribe_track(self._model, audio_path, cache_path, on_progress, self._cancel.is_set)
        except Cancelled:
            raise
        except Exception:
            if self._device != "GPU":
                raise
            # GPUs can fail in ways a CPU doesn't (drivers, memory) - try once more on the CPU
            logger.warning("Transcribing on the GPU failed, retrying on the CPU", exc_info=True)
            self._model, self._device = load_model(prefer_gpu=False)
            return transcribe_track(self._model, audio_path, cache_path, on_progress, self._cancel.is_set)

    def _save(self, book_id: int, found: list[tuple[int, float]]) -> int:
        with Session(engine) as session:
            book = session.get(Book, book_id)
            if book is None:
                return 0
            # Re-running replaces the old auto markers; manual markers are never touched
            manual = []
            for marker in book.sync_markers:
                if marker.source == MarkerSource.AUTO:
                    session.delete(marker)
                else:
                    manual.append((marker.page, marker.audio_seconds))
            kept = keep_auto_markers(found, manual)
            for page, seconds in kept:
                session.add(SyncMarker(book_id=book_id, page=page, audio_seconds=seconds, source=MarkerSource.AUTO))
            session.commit()
            return len(kept)


# One for the whole app, like a singleton service
jobs = AlignmentJobs()
