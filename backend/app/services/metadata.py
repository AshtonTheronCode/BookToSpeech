"""Reading titles, authors, durations, page counts and covers from uploaded files.

Every reader catches its own errors and returns None (or an empty result),
so a metadata problem never fails an upload - that field just stays empty.
"""
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mutagen
import pypdfium2 as pdfium
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.mp4 import MP4Tags

logger = logging.getLogger(__name__)

COVER_WIDTH = 600  # pixels, for covers rendered from a PDF page
PNG_SIGNATURE = b"\x89PNG"

# PDF metadata that describes the software or the Windows account, not the book
JUNK_TITLE_PREFIXES = ("untitled", "microsoft word - ", "microsoft powerpoint - ")
JUNK_TITLE_SUFFIXES = (".doc", ".docx", ".pdf", ".indd")
JUNK_AUTHORS = {"owner", "user", "admin", "administrator", "unknown"}


@dataclass
class AudioTags:
    album: str | None = None
    author: str | None = None


@dataclass
class PdfInfo:
    page_count: int | None = None
    title: str | None = None
    author: str | None = None


def first_tag(tags: Any, key: str) -> str | None:
    # Easy-mode tags are lists of strings, e.g. {"artist": ["F. C. Yee"]}
    values = tags.get(key) if tags else None
    if values and values[0].strip():
        return values[0].strip()
    return None


def clean_pdf_title(value: str | None) -> str | None:
    title = (value or "").strip()
    lower = title.lower()
    if not title or lower.startswith(JUNK_TITLE_PREFIXES) or lower.endswith(JUNK_TITLE_SUFFIXES):
        return None
    return title


def clean_pdf_author(value: str | None) -> str | None:
    author = (value or "").strip()
    if not author or author.lower() in JUNK_AUTHORS:
        return None
    return author


def read_audio_tags(path: Path) -> AudioTags:
    try:
        audio = mutagen.File(path, easy=True)
        tags = audio.tags if audio else None
        return AudioTags(
            album=first_tag(tags, "album"),
            author=first_tag(tags, "albumartist") or first_tag(tags, "artist"),
        )
    except Exception:
        logger.warning("Could not read tags from %s", path.name, exc_info=True)
        return AudioTags()


def read_duration(path: Path) -> float | None:
    try:
        audio = mutagen.File(path)  # None if mutagen doesn't recognise the file
        if audio is None or not audio.info.length:
            return None
        return audio.info.length
    except Exception:
        logger.warning("Could not read the duration of %s", path.name, exc_info=True)
        return None


def embedded_picture(audio: Any) -> bytes | None:
    # Each format stores pictures differently, so easy mode can't help here
    if audio is None:
        return None
    if isinstance(audio.tags, ID3):  # mp3 (and wav)
        pictures = audio.tags.getall("APIC")
        return pictures[0].data if pictures else None
    if isinstance(audio.tags, MP4Tags):  # m4a, m4b
        covers = audio.tags.get("covr")
        return bytes(covers[0]) if covers else None
    if isinstance(audio, FLAC):
        return audio.pictures[0].data if audio.pictures else None
    return None


def save_embedded_cover(audio_path: Path, folder: Path) -> Path | None:
    try:
        image = embedded_picture(mutagen.File(audio_path))
        if not image:
            return None
        extension = ".png" if image.startswith(PNG_SIGNATURE) else ".jpg"
        dest = folder / f"cover{extension}"
        dest.write_bytes(image)
        return dest
    except Exception:
        logger.warning("Could not read the cover from %s", audio_path.name, exc_info=True)
        return None


def read_pdf_info(path: Path) -> PdfInfo:
    try:
        # The with-block closes the PDF, so Windows can rename its folder afterwards
        with pdfium.PdfDocument(path) as pdf:
            metadata = pdf.get_metadata_dict()
            return PdfInfo(
                page_count=len(pdf),
                title=clean_pdf_title(metadata.get("Title")),
                author=clean_pdf_author(metadata.get("Author")),
            )
    except Exception:
        logger.warning("Could not read PDF info from %s", path.name, exc_info=True)
        return PdfInfo()


def render_pdf_cover(pdf_path: Path, folder: Path) -> Path | None:
    try:
        with pdfium.PdfDocument(pdf_path) as pdf:
            page = pdf[0]
            bitmap = page.render(scale=COVER_WIDTH / page.get_width())
            dest = folder / "cover.jpg"
            bitmap.to_pil().convert("RGB").save(dest, "JPEG", quality=85)
            return dest
    except Exception:
        logger.warning("Could not render a cover from %s", pdf_path.name, exc_info=True)
        return None
