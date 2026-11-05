"""Endpoints for the bookshelf and the reader."""
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import selectinload
from sqlmodel import Session, func, select

from app.config import AUDIO_EXTENSIONS, BOOK_EXTENSIONS, COVER_EXTENSIONS, LIBRARY_DIR
from app.database import SessionDep
from app.models import (
    AudioTrack,
    Book,
    BookDetail,
    BookRead,
    BookNote,
    BookStatus,
    BookUpdate,
    Highlight,
    HighlightsUpdate,
    MarkerCreate,
    MarkerRead,
    NoteRead,
    NoteUpdate,
    ProgressUpdate,
    StatusUpdate,
    SyncMap,
    SyncMarker,
    total_duration,
)
from app.services.alignment_jobs import jobs
from app.services.sync_math import contradicts, page_starts
from app.services.zip_upload import IncomingFile, ZipUploadError, open_zip

# A file uploaded on its own, or one taken out of a zip: both have .filename and .file
Incoming = UploadFile | IncomingFile
from app.services.metadata import (
    AudioTags,
    PdfInfo,
    read_audio_tags,
    read_duration,
    read_pdf_info,
    render_pdf_cover,
    save_embedded_cover,
)
from app.services.storage import (
    delete_book_folder,
    move_to_library,
    natural_sort_key,
    save_as,
    save_audio_files,
    temp_upload_folder,
)

router = APIRouter(prefix="/api/books", tags=["books"])

# Python's guess for .m4b is "application/octet-stream", which browsers won't play
AUDIO_MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".m4b": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
}

# The last 2 seconds of audio already count as "the end" (credits, rounding)
END_MARGIN_SECONDS = 2.0


def get_book_or_404(session: Session, book_id: int) -> Book:
    book = session.get(Book, book_id)
    if book is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Book not found")
    return book


def library_file_or_404(relative_path: str | None) -> Path:
    if relative_path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This book has no such file")
    path = LIBRARY_DIR / relative_path
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File is missing from the library")
    return path


def reached_end(book: Book) -> bool:
    at_last_page = book.page_count is not None and book.current_page >= book.page_count
    total = total_duration(book)
    at_audio_end = total is not None and book.audio_position_seconds >= total - END_MARGIN_SECONDS
    return at_last_page or at_audio_end


@router.get("")
def list_books(session: SessionDep) -> list[BookRead]:
    # selectinload = EF's .Include(): all tracks in one query, not one per book
    statement = (
        select(Book)
        .options(selectinload(Book.audio_tracks))
        .order_by(func.lower(Book.title))
    )
    return [BookRead.from_book(book) for book in session.exec(statement).all()]


@router.get("/{book_id}")
def get_book(book_id: int, session: SessionDep) -> BookDetail:
    return BookDetail.from_book(get_book_or_404(session, book_id))


@router.patch("/{book_id}")
def update_book(book_id: int, update: BookUpdate, session: SessionDep) -> BookRead:
    book = get_book_or_404(session, book_id)
    # exclude_unset: only the fields the client actually sent, so a PATCH never wipes the others
    changes = update.model_dump(exclude_unset=True)
    if "title" in changes:
        title = (changes["title"] or "").strip()
        if not title:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The title can't be empty")
        book.title = title  # the folder keeps its name (Phase 2 decision)
    if "author" in changes:
        book.author = (changes["author"] or "").strip() or None
    if "narrator" in changes:
        book.narrator = (changes["narrator"] or "").strip() or None
    session.add(book)
    session.commit()
    session.refresh(book)
    return BookRead.from_book(book)


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_book(book_id: int, session: SessionDep) -> None:
    book = get_book_or_404(session, book_id)
    if jobs.is_running(book_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Auto-sync is running for this book. Cancel it first.")
    folder_name = book.folder_name
    # Children first: foreign keys don't allow a book row to go while rows still point at it
    for marker in book.sync_markers:
        session.delete(marker)
    for track in book.audio_tracks:
        session.delete(track)
    note = session.get(BookNote, book_id)
    if note is not None:
        session.delete(note)
    for highlight in session.exec(select(Highlight).where(Highlight.book_id == book_id)):
        session.delete(highlight)
    # Send the child deletes now. The note and highlights have no relationship declared on
    # Book, so SQLAlchemy doesn't know they must go first and might delete the book before them.
    session.flush()
    session.delete(book)
    session.commit()
    # Files last: if the database delete had failed, the book would still be complete
    delete_book_folder(folder_name)


@router.get("/{book_id}/cover")
def get_cover(book_id: int, session: SessionDep) -> FileResponse:
    book = get_book_or_404(session, book_id)
    if book.cover_path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This book has no cover")
    return FileResponse(library_file_or_404(book.cover_path))


@router.get("/{book_id}/file")
def get_book_file(book_id: int, session: SessionDep) -> FileResponse:
    book = get_book_or_404(session, book_id)
    return FileResponse(library_file_or_404(book.book_file_path), media_type="application/pdf")


# FileResponse supports HTTP Range requests, so the player can jump into a long file
@router.get("/{book_id}/tracks/{track_id}/audio")
def get_track_audio(book_id: int, track_id: int, session: SessionDep) -> FileResponse:
    track = session.get(AudioTrack, track_id)
    if track is None or track.book_id != book_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Track not found")
    path = library_file_or_404(track.file_path)
    return FileResponse(path, media_type=AUDIO_MEDIA_TYPES.get(path.suffix.lower()))


@router.put("/{book_id}/progress")
def save_progress(book_id: int, progress: ProgressUpdate, session: SessionDep) -> BookRead:
    book = get_book_or_404(session, book_id)
    was_at_end = reached_end(book)

    book.current_page = progress.current_page
    book.audio_position_seconds = progress.audio_position_seconds
    book.last_opened_at = datetime.now(UTC)  # SQLModel requires timezone-aware datetimes

    if book.status == BookStatus.NEW and (book.current_page > 1 or book.audio_position_seconds > 0):
        book.status = BookStatus.STARTED
    # Only on *arriving* at the end, so "Mark as unfinished" isn't undone by the next save
    if book.status != BookStatus.FINISHED and not was_at_end and reached_end(book):
        book.status = BookStatus.FINISHED

    session.add(book)
    session.commit()
    session.refresh(book)
    return BookRead.from_book(book)


def build_sync_map(book: Book) -> SyncMap:
    markers = sorted(book.sync_markers, key=lambda marker: marker.page)
    total = total_duration(book)
    starts: list[float] = []
    if book.page_count and total:  # sync needs both a PDF and audio
        starts = page_starts([(m.page, m.audio_seconds) for m in markers], book.page_count, total)
    return SyncMap(
        markers=[
            MarkerRead(id=m.id, page=m.page, audio_seconds=m.audio_seconds, source=m.source)
            for m in markers
        ],
        page_starts=starts,
    )


@router.get("/{book_id}/sync")
def get_sync(book_id: int, session: SessionDep) -> SyncMap:
    return build_sync_map(get_book_or_404(session, book_id))


@router.post("/{book_id}/markers", status_code=status.HTTP_201_CREATED)
def add_marker(book_id: int, marker: MarkerCreate, session: SessionDep) -> SyncMap:
    book = get_book_or_404(session, book_id)
    total = total_duration(book)
    if not book.page_count or total is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Sync needs a PDF and audio with known durations")
    if marker.page > book.page_count:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This book only has {book.page_count} pages")
    if marker.audio_seconds > total:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That time is past the end of the audio")

    # Newest wins: remove older markers that can't both be right with this one
    new = (marker.page, marker.audio_seconds)
    for old in book.sync_markers:
        if contradicts((old.page, old.audio_seconds), new):
            session.delete(old)
    session.add(SyncMarker(book_id=book_id, page=marker.page, audio_seconds=marker.audio_seconds))
    session.commit()
    session.refresh(book)
    return build_sync_map(book)


@router.delete("/{book_id}/markers/{marker_id}")
def delete_marker(book_id: int, marker_id: int, session: SessionDep) -> SyncMap:
    marker = session.get(SyncMarker, marker_id)
    if marker is None or marker.book_id != book_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Marker not found")
    session.delete(marker)
    session.commit()
    return build_sync_map(get_book_or_404(session, book_id))


@router.delete("/{book_id}/markers")
def clear_markers(book_id: int, session: SessionDep) -> SyncMap:
    book = get_book_or_404(session, book_id)
    for marker in book.sync_markers:
        session.delete(marker)
    session.commit()
    session.refresh(book)
    return build_sync_map(book)


@router.get("/{book_id}/note")
def get_note(book_id: int, session: SessionDep) -> NoteRead:
    get_book_or_404(session, book_id)
    note = session.get(BookNote, book_id)
    if note is None:
        return NoteRead(content="", updated_at=None)  # no note yet: start empty
    return NoteRead(content=note.content, updated_at=note.updated_at)


@router.put("/{book_id}/note")
def save_note(book_id: int, update: NoteUpdate, session: SessionDep) -> NoteRead:
    get_book_or_404(session, book_id)
    # "Upsert": update the note if it exists, otherwise insert it
    note = session.get(BookNote, book_id) or BookNote(book_id=book_id, updated_at=datetime.now(UTC))
    note.content = update.content
    note.updated_at = datetime.now(UTC)
    session.add(note)
    session.commit()
    session.refresh(note)
    return NoteRead(content=note.content, updated_at=note.updated_at)


HIGHLIGHT_ANNOTATION_TYPE = 9  # pdf.js's number for a highlight


def color_hex(color: Any) -> str:
    """pdf.js colours are [red, green, blue] lists of 0-255; anything odd becomes yellow."""
    try:
        red, green, blue = (max(0, min(255, int(part))) for part in list(color)[:3])
        return f"#{red:02x}{green:02x}{blue:02x}"
    except (TypeError, ValueError):
        return "#ffff00"


@router.get("/{book_id}/highlights")
def get_highlights(book_id: int, session: SessionDep) -> list[dict[str, Any]]:
    get_book_or_404(session, book_id)
    rows = session.exec(select(Highlight).where(Highlight.book_id == book_id).order_by(Highlight.page))
    return [json.loads(row.data) for row in rows]


@router.put("/{book_id}/highlights")
def save_highlights(book_id: int, update: HighlightsUpdate, session: SessionDep) -> dict[str, int]:
    book = get_book_or_404(session, book_id)
    page_count = book.page_count or 0
    new_rows = []
    for item in update.highlights:
        page_index = item.get("pageIndex")
        if item.get("annotationType") != HIGHLIGHT_ANNOTATION_TYPE or not isinstance(page_index, int):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only highlights can be saved here")
        if not 0 <= page_index < page_count:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Page {page_index + 1} isn't in this book")
        data = json.dumps(item)
        if len(data) > 100_000:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "One highlight is unexpectedly large")
        new_rows.append(Highlight(book_id=book_id, page=page_index + 1, color=color_hex(item.get("color")), data=data))

    # Replace the whole set in one transaction: the reader always sends every highlight
    for old in session.exec(select(Highlight).where(Highlight.book_id == book_id)):
        session.delete(old)
    session.add_all(new_rows)
    session.commit()
    return {"saved": len(new_rows)}


@router.put("/{book_id}/status")
def set_status(book_id: int, update: StatusUpdate, session: SessionDep) -> BookRead:
    book = get_book_or_404(session, book_id)
    book.status = update.status
    session.add(book)
    session.commit()
    session.refresh(book)
    return BookRead.from_book(book)


def check_extension(upload: Incoming, allowed: set[str]) -> None:
    if Path(upload.filename or "").suffix.lower() not in allowed:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{upload.filename}: expected one of {', '.join(sorted(allowed))}",
        )


def pick_title(
    typed: str | None,
    album: str | None,
    pdf_title: str | None,
    book_file: Incoming | None,
    audio: list[Incoming],
    zip_name: str | None = None,
) -> str:
    # Typed title, album tag, PDF title, PDF file name, zip file name, first audio file name
    for candidate in (typed, album, pdf_title):
        if candidate and candidate.strip():
            return candidate.strip()
    if book_file:
        return Path(book_file.filename or "").stem
    if zip_name:
        return zip_name  # "The Hobbit.zip" says more than "Part01.mp3"
    first = min(audio, key=lambda upload: natural_sort_key(upload.filename or ""))
    return Path(first.filename or "").stem


@router.post("", status_code=status.HTTP_201_CREATED)
def create_book(
    session: SessionDep,
    title: Annotated[str | None, Form()] = None,
    book_file: Annotated[UploadFile | None, File()] = None,
    # A plain list (not "| None") so /docs shows file pickers for it
    audio_files: Annotated[list[UploadFile], File()] = [],
    cover: Annotated[UploadFile | None, File()] = None,
    book_zip: Annotated[UploadFile | None, File()] = None,
) -> BookRead:
    # Browsers send an empty-named part for a file input left empty
    book_file = book_file if book_file and book_file.filename else None
    cover = cover if cover and cover.filename else None
    audio = [upload for upload in audio_files if upload.filename]
    zip_upload = book_zip if book_zip and book_zip.filename else None

    if zip_upload is None:
        return add_book(session, title, book_file, audio, cover)

    # One zip with everything inside, read straight out of the archive
    if book_file or audio or cover:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload either one zip or separate files, not both")
    check_extension(zip_upload, {".zip"})
    zip_name = Path(zip_upload.filename or "").stem
    try:
        # Only opening the zip raises ZipUploadError (not a zip, no PDF or audio, too big...)
        with open_zip(zip_upload.file) as (zip_book, zip_audio, zip_cover):
            return add_book(session, title, zip_book, zip_audio, zip_cover, zip_name)
    except ZipUploadError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from None


def add_book(
    session: Session,
    title: str | None,
    book_file: Incoming | None,
    audio: list[Incoming],
    cover: Incoming | None,
    zip_name: str | None = None,
) -> BookRead:
    """The upload pipeline, the same for separate files and for a zip's contents."""
    # Every check happens before anything touches the disk
    if not book_file and not audio:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload a PDF, audio files, or both")
    if book_file:
        check_extension(book_file, BOOK_EXTENSIONS)
    for upload in audio:
        check_extension(upload, AUDIO_EXTENSIONS)
    if cover:
        check_extension(cover, COVER_EXTENSIONS)

    folder_name = None
    try:
        with temp_upload_folder() as tmp:
            book_path = save_as(book_file.filename, book_file.file, tmp, "book") if book_file else None
            audio_paths = save_audio_files([(upload.filename, upload.file) for upload in audio], tmp)
            cover_path = save_as(cover.filename, cover.file, tmp, "cover") if cover else None

            # Metadata is read here, before the rename. A failed read leaves that field empty.
            tags = read_audio_tags(audio_paths[0]) if audio_paths else AudioTags()
            pdf = read_pdf_info(book_path) if book_path else PdfInfo()
            durations = [read_duration(path) for path in audio_paths]
            if not cover_path and audio_paths:
                cover_path = save_embedded_cover(audio_paths[0], tmp)
            if not cover_path and book_path:
                cover_path = render_pdf_cover(book_path, tmp)

            book_title = pick_title(title, tags.album, pdf.title, book_file, audio, zip_name)
            folder_name = move_to_library(tmp, book_title)

        book = Book(
            title=book_title,
            folder_name=folder_name,
            author=tags.author or pdf.author,
            narrator=tags.narrator,
            book_file_path=f"{folder_name}/{book_path.name}" if book_path else None,
            book_format="pdf" if book_path else None,
            page_count=pdf.page_count,
            cover_path=f"{folder_name}/{cover_path.name}" if cover_path else None,
        )
        book.audio_tracks = [
            AudioTrack(file_path=f"{folder_name}/{path.name}", order_index=index, duration_seconds=duration)
            for index, (path, duration) in enumerate(zip(audio_paths, durations))
        ]
        session.add(book)
        session.commit()
    except BaseException:
        # All-or-nothing: undo the database and remove the finished folder
        session.rollback()
        if folder_name:
            delete_book_folder(folder_name)
        raise

    session.refresh(book)
    return BookRead.from_book(book)
