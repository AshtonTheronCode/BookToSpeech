"""Endpoints for the bookshelf and the reader."""
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import selectinload
from sqlmodel import Session, func, select

from app.config import LIBRARY_DIR
from app.database import SessionDep
from app.models import (
    AudioTrack,
    Book,
    BookDetail,
    BookRead,
    BookNote,
    BookStatus,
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
from app.services.sync_math import contradicts, page_starts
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

# From the README "Supported formats" table (.jpeg is the same format as .jpg)
BOOK_EXTENSIONS = {".pdf"}
AUDIO_EXTENSIONS = {".mp3", ".m4a", ".m4b", ".aac", ".ogg", ".wav", ".flac"}
COVER_EXTENSIONS = {".jpg", ".jpeg", ".png"}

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


@router.put("/{book_id}/status")
def set_status(book_id: int, update: StatusUpdate, session: SessionDep) -> BookRead:
    book = get_book_or_404(session, book_id)
    book.status = update.status
    session.add(book)
    session.commit()
    session.refresh(book)
    return BookRead.from_book(book)


def check_extension(upload: UploadFile, allowed: set[str]) -> None:
    if Path(upload.filename or "").suffix.lower() not in allowed:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{upload.filename}: expected one of {', '.join(sorted(allowed))}",
        )


def pick_title(
    typed: str | None,
    album: str | None,
    pdf_title: str | None,
    book_file: UploadFile | None,
    audio: list[UploadFile],
) -> str:
    # Typed title, album tag, PDF title, PDF file name, first audio file name
    for candidate in (typed, album, pdf_title):
        if candidate and candidate.strip():
            return candidate.strip()
    if book_file:
        return Path(book_file.filename or "").stem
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
) -> BookRead:
    # Browsers send an empty-named part for a file input left empty
    book_file = book_file if book_file and book_file.filename else None
    cover = cover if cover and cover.filename else None
    audio = [upload for upload in audio_files if upload.filename]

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

            book_title = pick_title(title, tags.album, pdf.title, book_file, audio)
            folder_name = move_to_library(tmp, book_title)

        book = Book(
            title=book_title,
            folder_name=folder_name,
            author=tags.author or pdf.author,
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
