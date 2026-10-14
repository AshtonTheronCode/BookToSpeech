"""Saving uploaded files into the library: one folder per book, named after its title."""
import re
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from app.config import LIBRARY_DIR, UPLOAD_TEMP_DIR

CHUNK_SIZE = 1024 * 1024  # copy 1 MB at a time
# Keeps full paths well under Windows' 260-character limit
MAX_FOLDER_NAME_LENGTH = 100

# Characters Windows forbids in file and folder names, plus control characters
FORBIDDEN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Device names Windows reserves, even with an extension ("CON.txt")
RESERVED_NAMES = (
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)


def safe_folder_name(title: str) -> str:
    name = FORBIDDEN_CHARS.sub("_", title)
    # Windows silently drops trailing dots and spaces, so remove them ourselves
    name = name[:MAX_FOLDER_NAME_LENGTH].strip().rstrip(". ")
    if not name:
        return "Untitled"
    if name.split(".")[0].upper() in RESERVED_NAMES:
        name = f"_{name}"
    return name


def unique_folder_name(title: str, library_dir: Path = LIBRARY_DIR) -> str:
    base = safe_folder_name(title)
    name = base
    number = 2
    while (library_dir / name).exists():
        name = f"{base} ({number})"
        number += 1
    return name


def natural_sort_key(name: str) -> list[int | str]:
    # "Part10.mp3" -> ["part", 10, ".mp3"], so 2 sorts before 10
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"([0-9]+)", name)
    ]


@contextmanager
def temp_upload_folder(temp_root: Path = UPLOAD_TEMP_DIR) -> Iterator[Path]:
    """A fresh folder for one upload, deleted if anything inside the with-block fails."""
    folder = temp_root / uuid.uuid4().hex
    folder.mkdir(parents=True)
    try:
        yield folder
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def save_file(source: BinaryIO, dest: Path) -> None:
    with dest.open("wb") as out:
        shutil.copyfileobj(source, out, CHUNK_SIZE)


def save_as(filename: str, source: BinaryIO, folder: Path, stem: str) -> Path:
    """Save under a fixed name, keeping the extension: ("My Book.PDF", stem="book") -> book.pdf"""
    dest = folder / f"{stem}{Path(filename).suffix.lower()}"
    save_file(source, dest)
    return dest


def save_audio_files(files: list[tuple[str, BinaryIO]], folder: Path) -> list[Path]:
    """Save in natural-sort order as audio_001.mp3, audio_002.mp3, ..."""
    ordered = sorted(files, key=lambda file: natural_sort_key(file[0]))
    saved = []
    for number, (filename, source) in enumerate(ordered, start=1):
        saved.append(save_as(filename, source, folder, f"audio_{number:03d}"))
    return saved


def move_to_library(temp_folder: Path, title: str, library_dir: Path = LIBRARY_DIR) -> str:
    """Rename the temp folder to its final name and return that name for Book.folder_name."""
    folder_name = unique_folder_name(title, library_dir)
    # Same drive, so this is instant. Windows refuses to rename onto an existing folder.
    temp_folder.rename(library_dir / folder_name)
    return folder_name


def delete_book_folder(folder_name: str, library_dir: Path = LIBRARY_DIR) -> None:
    # An empty or odd name could point at the library itself, so refuse it
    if not folder_name or folder_name != safe_folder_name(folder_name):
        raise ValueError(f"Unsafe folder name: {folder_name!r}")
    shutil.rmtree(library_dir / folder_name, ignore_errors=True)


def clear_temp_uploads(temp_root: Path = UPLOAD_TEMP_DIR) -> None:
    """Delete leftovers from uploads that crashed halfway. Only call at startup."""
    shutil.rmtree(temp_root, ignore_errors=True)
