import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from app import models  # noqa: F401 - importing registers the tables with SQLModel
from app.config import FRONTEND_DIR, LIBRARY_DIR
from app.database import create_db_and_tables
from app.routers import alignment, books
from app.services.storage import clear_temp_uploads

# Python guesses content types from a table that, on Windows, may not know .mjs.
# Sent as text/plain, the PDF viewer's worker (a JavaScript module) would refuse to run.
mimetypes.add_type("text/javascript", ".mjs")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Runs once at startup, before the first request
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    clear_temp_uploads()
    create_db_and_tables()
    yield
    # Code after yield runs on shutdown (nothing needed yet)


class SpaStaticFiles(StaticFiles):
    """The built Angular files. An address like /books/1 isn't a file but a route inside
    Angular, so unknown paths get index.html and Angular's router takes it from there."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            # Unknown /api/... addresses stay a real 404
            if error.status_code == 404 and not path.startswith("api"):
                return await super().get_response("index.html", scope)
            raise


app = FastAPI(title="BookToSpeech", lifespan=lifespan)
app.include_router(books.router)
app.include_router(alignment.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Mounted last, so every /api route above is matched first.
# During development `ng serve` serves Angular instead, so this only runs after `ng build`.
if FRONTEND_DIR.is_dir():
    app.mount("/", SpaStaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
