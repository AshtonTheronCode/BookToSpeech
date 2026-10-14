from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401 - importing registers the tables with SQLModel
from app.config import LIBRARY_DIR
from app.database import create_db_and_tables
from app.routers import books
from app.services.storage import clear_temp_uploads


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runs once at startup, before the first request
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    clear_temp_uploads()
    create_db_and_tables()
    yield
    # Code after yield runs on shutdown (nothing needed yet)


app = FastAPI(title="BookToSpeech", lifespan=lifespan)
app.include_router(books.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
