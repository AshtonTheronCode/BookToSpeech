"""Reading titles, authors, durations, page counts and covers from uploaded files.

Every reader catches its own errors and returns None (or an empty result),
so a metadata problem never fails an upload - that field just stays empty.
"""
import logging
from dataclasses import dataclass
from pathlib import Path

import av
import pypdfium2 as pdfium
from tinytag import TinyTag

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
    narrator: str | None = None


@dataclass
class PdfInfo:
    page_count: int | None = None
    title: str | None = None
    author: str | None = None


def clean_text(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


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
    # tinytag (MIT) gives every format - mp3 ID3 frames, m4b atoms, flac comments - the same names
    try:
        tag = TinyTag.get(path, duration=False)
        return AudioTags(
            album=clean_text(tag.album),
            author=clean_text(tag.albumartist) or clean_text(tag.artist),
            # Audiobook tools usually put the narrator in the "composer" tag
            narrator=clean_text(tag.composer),
        )
    except Exception:
        logger.warning("Could not read tags from %s", path.name, exc_info=True)
        return AudioTags()


def read_duration(path: Path) -> float | None:
    """Adds up the length of every audio packet without decoding the sound: exact to a few
    milliseconds and fast (~0.3 s per hour of audio). Estimates from the bitrate were ~3 s
    off per file on VBR MP3s, which would make the page sync drift across a long book."""
    try:
        with av.open(str(path)) as container:
            stream = container.streams.audio[0]
            ticks = sum(packet.duration or 0 for packet in container.demux(stream))
            seconds = float(ticks * stream.time_base) if stream.time_base else 0.0
            return seconds or None
    except Exception:
        logger.warning("Could not read the duration of %s", path.name, exc_info=True)
        return None


def save_embedded_cover(audio_path: Path, folder: Path) -> Path | None:
    try:
        # Pictures are read together with the tags, so tags=True is needed here too
        tag = TinyTag.get(audio_path, duration=False, image=True)
        picture = tag.images.front_cover or tag.images.any
        image = picture.data if picture else None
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
