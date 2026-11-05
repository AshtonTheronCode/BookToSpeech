"""Database tables. Book and AudioTrack for now - the others come in later phases."""
from datetime import datetime
from enum import Enum
from typing import Any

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
    narrator: str | None = None  # added in Phase 9 (see ADDED_COLUMNS in database.py)
    # Paths are relative to LIBRARY_DIR, e.g. "The Hobbit/book.pdf"
    cover_path: str | None = None
    book_file_path: str | None = None
    book_format: str | None = None
    page_count: int | None = None
    status: BookStatus = BookStatus.NEW
    current_page: int = 1
    audio_position_seconds: float = 0.0
    last_opened_at: datetime | None = None

    # Not columns - SQLAlchemy loads these from the audiotrack and syncmarker tables
    audio_tracks: list["AudioTrack"] = Relationship(back_populates="book")
    sync_markers: list["SyncMarker"] = Relationship(back_populates="book")


class AudioTrack(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    book_id: int = Field(foreign_key="book.id")
    # Relative to LIBRARY_DIR, e.g. "The Hobbit/audio_001.mp3"
    file_path: str
    # Position in the book's timeline: 0 is the first file
    order_index: int
    duration_seconds: float | None = None

    book: Book | None = Relationship(back_populates="audio_tracks")


class MarkerSource(str, Enum):
    MANUAL = "manual"  # placed by the user
    AUTO = "auto"  # made by Whisper alignment (Phase 8)


class SyncMarker(SQLModel, table=True):
    """One sync point: this page starts at this moment of the audio."""

    id: int | None = Field(default=None, primary_key=True)
    book_id: int = Field(foreign_key="book.id", index=True)
    page: int
    # Seconds on the whole-book timeline
    audio_seconds: float
    source: MarkerSource = MarkerSource.MANUAL

    book: Book | None = Relationship(back_populates="sync_markers")


class BookNote(SQLModel, table=True):
    """One running note per book. book_id is the primary key, so a book can't have two."""

    book_id: int = Field(foreign_key="book.id", primary_key=True)
    content: str = ""  # Markdown text
    updated_at: datetime


class Highlight(SQLModel, table=True):
    """One highlight from the PDF viewer. `data` is the viewer's own serialized annotation (JSON),
    stored unchanged so it can be handed back exactly; page and color are copied out as columns."""

    id: int | None = Field(default=None, primary_key=True)
    book_id: int = Field(foreign_key="book.id", index=True)
    page: int
    color: str  # e.g. "#fff98b"
    data: str  # JSON text


def total_duration(book: Book) -> float | None:
    """Whole-book audio length, or None if there is no audio or any track's duration is unknown."""
    durations = [track.duration_seconds for track in book.audio_tracks]
    if not durations or any(d is None for d in durations):
        return None
    return sum(d for d in durations if d is not None)


# --- API models (DTOs): sent to the client, no table ---


class BookRead(SQLModel):
    id: int
    title: str
    author: str | None
    narrator: str | None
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
        return cls(
            id=book.id,
            title=book.title,
            author=book.author,
            narrator=book.narrator,
            status=book.status,
            page_count=book.page_count,
            current_page=book.current_page,
            audio_position_seconds=book.audio_position_seconds,
            last_opened_at=book.last_opened_at,
            cover_url=f"/api/books/{book.id}/cover" if book.cover_path else None,
            # Only a complete total is useful - a partial one would quietly be wrong
            total_duration_seconds=total_duration(book),
            has_audio=len(book.audio_tracks) > 0,
            has_book=book.book_file_path is not None,
        )


class TrackRead(SQLModel):
    id: int
    order_index: int
    duration_seconds: float | None
    audio_url: str


class BookDetail(BookRead):
    """Everything the reader needs: the BookRead fields plus the PDF and the ordered tracks."""

    pdf_url: str | None
    tracks: list[TrackRead]

    @classmethod
    def from_book(cls, book: Book) -> "BookDetail":
        tracks = sorted(book.audio_tracks, key=lambda track: track.order_index)
        return cls(
            **BookRead.from_book(book).model_dump(),
            pdf_url=f"/api/books/{book.id}/file" if book.book_file_path else None,
            tracks=[
                TrackRead(
                    id=track.id,
                    order_index=track.order_index,
                    duration_seconds=track.duration_seconds,
                    audio_url=f"/api/books/{book.id}/tracks/{track.id}/audio",
                )
                for track in tracks
            ],
        )


class MarkerRead(SQLModel):
    id: int
    page: int
    audio_seconds: float
    source: MarkerSource


class SyncMap(SQLModel):
    """Everything the reader needs to keep the page and the audio together."""

    markers: list[MarkerRead]
    # page_starts[0] is when page 1 starts, [1] page 2, ... Empty when sync isn't possible.
    page_starts: list[float]


class AlignmentRead(SQLModel):
    state: str  # idle | running | done | failed | cancelled
    progress: float  # 0 to 1
    message: str
    markers_added: int


class NoteRead(SQLModel):
    content: str
    updated_at: datetime | None  # None until the first save


# --- Request bodies: sent by the client ---


class ProgressUpdate(SQLModel):
    current_page: int = Field(ge=1)
    # Position on the whole-book timeline, across all audio files
    audio_position_seconds: float = Field(ge=0)


class StatusUpdate(SQLModel):
    status: BookStatus


class MarkerCreate(SQLModel):
    page: int = Field(ge=1)
    audio_seconds: float = Field(ge=0)


class BookUpdate(SQLModel):
    """PATCH body: only the fields that are sent change. An empty author or narrator clears it."""

    title: str | None = Field(default=None, max_length=300)
    author: str | None = Field(default=None, max_length=300)
    narrator: str | None = Field(default=None, max_length=300)


class HighlightsUpdate(SQLModel):
    """PUT body: every highlight of the book. Each item is the viewer's annotation object."""

    highlights: list[dict[str, Any]] = Field(max_length=5000)


class NoteUpdate(SQLModel):
    # A generous limit (about a 300-page novel) so a runaway paste can't fill the disk
    content: str = Field(max_length=1_000_000)
