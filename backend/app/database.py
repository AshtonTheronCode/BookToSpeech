"""SQLite connection and the per-request session."""
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from app.config import DATABASE_PATH

# check_same_thread=False: FastAPI may use the connection from a different
# thread than the one that opened it, which SQLite blocks by default
engine = create_engine(
    f"sqlite:///{DATABASE_PATH.as_posix()}",
    connect_args={"check_same_thread": False},
)


# SQLite ignores foreign keys unless each new connection turns them on
@event.listens_for(engine, "connect")
def enable_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    dbapi_connection.execute("PRAGMA foreign_keys = ON")


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


# Use as a parameter type in endpoints: def list_books(session: SessionDep)
SessionDep = Annotated[Session, Depends(get_session)]
