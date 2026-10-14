"""Endpoints for the bookshelf."""
from fastapi import APIRouter
from sqlmodel import func, select

from app.database import SessionDep
from app.models import Book

router = APIRouter(prefix="/api/books", tags=["books"])


@router.get("")
def list_books(session: SessionDep) -> list[Book]:
    statement = select(Book).order_by(func.lower(Book.title))
    return list(session.exec(statement).all())
