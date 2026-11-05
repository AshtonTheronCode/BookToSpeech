"""Unit tests for sorting a zip's contents. Run from backend/:  python -m pytest"""
import pytest

from app.services.zip_upload import ZipUploadError, classify


def test_finds_book_audio_and_cover_in_natural_order():
    contents = classify(
        ["The Hobbit/", "The Hobbit/Part10.mp3", "The Hobbit/Part2.mp3", "The Hobbit/book.PDF", "The Hobbit/cover.jpg"]
    )
    assert contents.book == "The Hobbit/book.PDF"
    assert contents.audio == ["The Hobbit/Part2.mp3", "The Hobbit/Part10.mp3"]
    assert contents.cover == "The Hobbit/cover.jpg"


def test_cd_folders_stay_in_order_even_with_the_same_file_names():
    contents = classify(["CD2/Track01.mp3", "CD1/Track02.mp3", "CD1/Track01.mp3"])
    assert contents.audio == ["CD1/Track01.mp3", "CD1/Track02.mp3", "CD2/Track01.mp3"]


def test_an_image_named_cover_wins_over_others():
    contents = classify(["a.mp3", "back.jpg", "inlay.png", "Front Cover.png"])
    assert contents.cover == "Front Cover.png"


def test_mac_junk_hidden_files_and_other_files_are_ignored():
    contents = classify(["book.pdf", "__MACOSX/._book.pdf", ".DS_Store", "readme.txt", "info.nfo"])
    assert contents.book == "book.pdf"
    assert contents.audio == []
    assert contents.cover is None


def test_two_pdfs_are_refused():
    with pytest.raises(ZipUploadError, match="2 PDFs"):
        classify(["one.pdf", "two.pdf"])


def test_a_zip_without_book_or_audio_is_refused():
    with pytest.raises(ZipUploadError, match="no PDF or audio"):
        classify(["cover.jpg", "notes.txt"])
