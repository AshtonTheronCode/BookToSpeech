from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import LIBRARY_DIR


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runs once at startup, before the first request
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    yield
    # Code after yield runs on shutdown (nothing needed yet)


app = FastAPI(title="BookToSpeech", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
