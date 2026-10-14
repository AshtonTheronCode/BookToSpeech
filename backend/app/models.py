"""Database tables. Book and AudioTrack for now - the others come in later phases."""
from datetime import datetime
from enum import Enum

from sqlmodel import Field, Relationship, SQLModel


class BookStatus(str, Enum):
    NEW = "new"
    STARTED = "started"
    FINISHED = "finished"


class Book(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    # Folder inside LIBRARY_DIR, set once at upload and never renamed
    folder_name: str = Field(unique=True)
    author: str | None = None
    # Paths are relative to LIBRARY_DIR, e.g. "The Hobbit/book.pdf"
    cover_path: str | None = None
    book_file_path: str | None = None
    book_format: str | None = None
    page_count: int | None = None
    status: BookStatus = BookStatus.NEW
    current_page: int = 1
    audio_position_seconds: float = 0.0
    last_opened_at: datetime | None = None

    # Not a column - SQLAlchemy loads these from the audiotrack table
    audio_tracks: list["AudioTrack"] = Relationship(back_populates="book")


class AudioTrack(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    book_id: int = Field(foreign_key="book.id")
    # Relative to LIBRARY_DIR, e.g. "The Hobbit/audio_001.mp3"
    file_path: str
    # Position in the book's timeline: 0 is the first file
    order_index: int
    duration_seconds: float | None = None

    book: Book | None = Relationship(back_populates="audio_tracks")


# --- API models (DTOs): sent to the client, no table ---


class BookRead(SQLModel):
    id: int
    title: str
    author: str | None
    status: BookStatus
    page_count: int | None
    current_page: int
    audio_position_seconds: float
    last_opened_at: datetime | None
    cover_url: str | None
    total_duration_seconds: float | None
    has_audio: bool
    has_book: bool

    @classmethod
    def from_book(cls, book: Book) -> "BookRead":
        durations = [track.duration_seconds for track in book.audio_tracks]
        # Only a complete total is useful - a partial one would quietly be wrong
        all_known = len(durations) > 0 and all(d is not None for d in durations)
        return cls(
            id=book.id,
            title=book.title,
            author=book.author,
            status=book.status,
            page_count=book.page_count,
            current_page=book.current_page,
            audio_position_seconds=book.audio_position_seconds,
            last_opened_at=book.last_opened_at,
            cover_url=f"/api/books/{book.id}/cover" if book.cover_path else None,
            total_duration_seconds=sum(durations) if all_known else None,
            has_audio=len(durations) > 0,
            has_book=book.book_file_path is not None,
        )
