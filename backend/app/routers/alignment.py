"""Endpoints for Whisper auto-sync: start it, ask how far it is, cancel it."""
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, status

from app.database import SessionDep
from app.models import AlignmentRead, total_duration
from app.routers.books import get_book_or_404
from app.services.alignment_jobs import jobs

router = APIRouter(prefix="/api/books", tags=["auto-sync"])


@router.get("/{book_id}/alignment")
def get_alignment(book_id: int, session: SessionDep) -> AlignmentRead:
    get_book_or_404(session, book_id)
    return AlignmentRead(**asdict(jobs.status(book_id)))


# 202 Accepted: "started, but not finished" - the reader polls the GET above for progress
@router.post("/{book_id}/alignment", status_code=status.HTTP_202_ACCEPTED)
def start_alignment(book_id: int, session: SessionDep) -> AlignmentRead:
    book = get_book_or_404(session, book_id)
    if not book.book_file_path or not book.page_count or total_duration(book) is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Auto-sync needs a PDF and audio files with known durations"
        )
    if not jobs.start(book_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Whisper is already working on a book. Try again when it's done.")
    return AlignmentRead(**asdict(jobs.status(book_id)))


@router.delete("/{book_id}/alignment")
def cancel_alignment(book_id: int, session: SessionDep) -> AlignmentRead:
    get_book_or_404(session, book_id)
    jobs.cancel(book_id)
    return AlignmentRead(**asdict(jobs.status(book_id)))
