"""Endpoints for the bookshelf."""
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlmodel import func, select

from app.database import SessionDep
from app.models import AudioTrack, Book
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


@router.get("")
def list_books(session: SessionDep) -> list[Book]:
    statement = select(Book).order_by(func.lower(Book.title))
    return list(session.exec(statement).all())


def check_extension(upload: UploadFile, allowed: set[str]) -> None:
    if Path(upload.filename or "").suffix.lower() not in allowed:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{upload.filename}: expected one of {', '.join(sorted(allowed))}",
        )


def pick_title(typed: str | None, book_file: UploadFile | None, audio: list[UploadFile]) -> str:
    # Typed title, else PDF file name, else first audio file name (metadata comes in step 4)
    if typed and typed.strip():
        return typed.strip()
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
) -> Book:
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
    book_title = pick_title(title, book_file, audio)

    folder_name = None
    try:
        with temp_upload_folder() as tmp:
            book_path = save_as(book_file.filename, book_file.file, tmp, "book") if book_file else None
            audio_paths = save_audio_files([(upload.filename, upload.file) for upload in audio], tmp)
            cover_path = save_as(cover.filename, cover.file, tmp, "cover") if cover else None
            folder_name = move_to_library(tmp, book_title)

        book = Book(
            title=book_title,
            folder_name=folder_name,
            book_file_path=f"{folder_name}/{book_path.name}" if book_path else None,
            book_format="pdf" if book_path else None,
            cover_path=f"{folder_name}/{cover_path.name}" if cover_path else None,
        )
        book.audio_tracks = [
            AudioTrack(file_path=f"{folder_name}/{path.name}", order_index=index)
            for index, path in enumerate(audio_paths)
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
    return book
