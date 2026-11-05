"""Unit tests for metadata reading that need no real audiobook. Run from backend/:  python -m pytest"""
import wave

import pytest

from app.services.metadata import clean_pdf_author, clean_pdf_title, read_duration


def make_wav(path, seconds: float, rate: int = 16000) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(b"\x00\x00" * int(seconds * rate))  # silence is enough to measure length


def test_duration_is_exact(tmp_path):
    # tmp_path is a fresh temporary folder pytest gives each test
    make_wav(tmp_path / "part.wav", 12.5)
    assert read_duration(tmp_path / "part.wav") == pytest.approx(12.5, abs=0.01)


def test_unreadable_audio_gives_none_instead_of_an_error(tmp_path):
    (tmp_path / "broken.mp3").write_bytes(b"not audio")
    assert read_duration(tmp_path / "broken.mp3") is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("Microsoft Word - draft.docx", None), ("Untitled", None), ("  The Dawn of Yangchen ", "The Dawn of Yangchen")],
)
def test_junk_pdf_titles_are_ignored(value, expected):
    assert clean_pdf_title(value) == expected


def test_junk_pdf_authors_are_ignored():
    assert clean_pdf_author("Owner") is None
    assert clean_pdf_author("F. C. Yee") == "F. C. Yee"
