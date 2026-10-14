"""SQLite connection and the per-request session."""
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlmodel import Session, SQLModel, create_engine

from app.config import DATABASE_PATH

# check_same_thread=False: FastAPI may use the connection from a different
# thread than the one that opened it, which SQLite blocks by default
engine = create_engine(
    f"sqlite:///{DATABASE_PATH.as_posix()}",
    connect_args={"check_same_thread": False},
)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


# Use as a parameter type in endpoints: def list_books(session: SessionDep)
SessionDep = Annotated[Session, Depends(get_session)]
