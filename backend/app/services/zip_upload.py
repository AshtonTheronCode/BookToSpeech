"""Uploading a whole book as one .zip: find the PDF, the audio files and a cover inside it.

The files are read straight out of the archive (nothing is unpacked to disk first) and handed
to the normal upload pipeline as if they had been uploaded separately.
"""
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import BinaryIO

from app.config import AUDIO_EXTENSIONS, BOOK_EXTENSIONS, COVER_EXTENSIONS
from app.services.storage import natural_sort_key

MAX_FILES = 2000
MAX_TOTAL_BYTES = 20 * 1024**3  # 20 GB unpacked - guards against "zip bombs"
COVER_WORDS = ("cover", "front", "folder")  # names that usually mean "the cover image"


class ZipUploadError(ValueError):
    """The zip can't be used; the message is shown to the user."""


@dataclass
class IncomingFile:
    """An uploaded file, or one inside the zip - the upload pipeline treats both the same."""

    filename: str
    file: BinaryIO


@dataclass
class ZipContents:
    book: str | None = None
    audio: list[str] = field(default_factory=list)
    cover: str | None = None


def classify(names: list[str]) -> ZipContents:
    """Pure function: which names in the zip are the PDF, the audio and the cover."""
    files = [
        name
        for name in names
        if not name.endswith("/")  # folders
        and "__MACOSX/" not in name  # macOS adds hidden copies of every file
        and not PurePosixPath(name).name.startswith(".")
    ]

    def with_extension(extensions: set[str]) -> list[str]:
        return sorted((n for n in files if PurePosixPath(n).suffix.lower() in extensions), key=natural_sort_key)

    pdfs = with_extension(BOOK_EXTENSIONS)
    audio = with_extension(AUDIO_EXTENSIONS)
    images = with_extension(COVER_EXTENSIONS)
    if len(pdfs) > 1:
        raise ZipUploadError(f"The zip holds {len(pdfs)} PDFs - put one book per zip")
    if not pdfs and not audio:
        raise ZipUploadError("The zip has no PDF or audio files")
    named_covers = [n for n in images if any(word in PurePosixPath(n).stem.lower() for word in COVER_WORDS)]
    cover = (named_covers or images or [None])[0]
    return ZipContents(book=pdfs[0] if pdfs else None, audio=audio, cover=cover)


@contextmanager
def open_zip(source: BinaryIO) -> Iterator[tuple[IncomingFile | None, list[IncomingFile], IncomingFile | None]]:
    """Opens the book's files inside the zip; they are closed when the with-block ends."""
    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile:
        raise ZipUploadError("That file isn't a valid zip") from None

    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES:
            raise ZipUploadError(f"The zip holds more than {MAX_FILES} files")
        if sum(entry.file_size for entry in entries) > MAX_TOTAL_BYTES:
            raise ZipUploadError("The zip unpacks to more than 20 GB")
        contents = classify([entry.filename for entry in entries])

        def member(name: str | None) -> IncomingFile | None:
            return IncomingFile(name, archive.open(name)) if name else None

        yield member(contents.book), [IncomingFile(n, archive.open(n)) for n in contents.audio], member(contents.cover)
