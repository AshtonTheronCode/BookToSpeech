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
