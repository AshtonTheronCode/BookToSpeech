"""Database tables. Only Book for now - the others come in later phases."""
from datetime import datetime
from enum import Enum

from sqlmodel import Field, SQLModel


class BookStatus(str, Enum):
    NEW = "new"
    STARTED = "started"
    FINISHED = "finished"


class Book(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str
    author: str | None = None
    # Paths are relative to LIBRARY_DIR, e.g. "12/book.pdf"
    cover_path: str | None = None
    book_file_path: str | None = None
    book_format: str | None = None
    page_count: int | None = None
    status: BookStatus = BookStatus.NEW
    current_page: int = 1
    audio_position_seconds: float = 0.0
    last_opened_at: datetime | None = None
