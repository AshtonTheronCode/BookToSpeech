"""Unit tests for the transcript-to-page matching. Run from backend/:  python -m pytest"""
from app.services.alignment import find_page_starts, keep_auto_markers, normalize


def timed(text: str, start: float = 0.0, step: float = 0.5) -> list[tuple[str, float]]:
    """A fake transcript: one word every half second."""
    return [(word, start + i * step) for i, word in enumerate(normalize(text))]


def test_normalize_matches_pdf_and_speech():
    assert normalize("“Please, please!” Yangchen said.") == ["please", "please", "yangchen", "said"]
    assert normalize("She didn’t know the cap-\r\ntain.") == ["she", "didnt", "know", "the", "captain"]


def test_each_page_is_found_where_its_first_words_are_spoken():
    pages = [
        normalize("Jetsun paced down the hallway, trying to stay ahead of the screams."),
        normalize("They split up to search different sections of the ancient vault."),
    ]
    transcript = timed(
        "Blackstone presents. Jetsun paced down the hallway trying to stay ahead of the screams "
        "and more. They split up to search different sections of the ancient vault."
    )
    assert find_page_starts(pages, transcript) == [(1, 1.0), (2, 8.0)]


def test_small_recognition_mistakes_still_match():
    pages = [normalize("Yangchen quickly put a stop to it, propping her up.")]
    transcript = timed("intro words here young chen quickly put a stop to it propping her up")
    assert find_page_starts(pages, transcript) == [(1, 1.5)]


def test_pages_without_text_and_unspoken_pages_are_skipped():
    pages = [
        [],  # a cover image
        normalize("Copyright notice that the narrator never reads out loud at all."),
        normalize("Jetsun paced down the hallway, trying to stay ahead."),
    ]
    transcript = timed("Jetsun paced down the hallway trying to stay ahead")
    assert find_page_starts(pages, transcript) == [(3, 0.0)]


def test_search_only_moves_forward():
    # Page 2 repeats page 1's opening; it must match the second occurrence, not the first
    pages = [normalize("the door swung open and she cried"), normalize("the door swung open and she cried")]
    transcript = timed("the door swung open and she cried later on the door swung open and she cried")
    assert find_page_starts(pages, transcript) == [(1, 0.0), (2, 4.5)]


def test_manual_markers_win_over_auto_markers():
    manual = [(10, 600.0)]
    auto = [(5, 300.0), (10, 590.0), (12, 580.0), (20, 1200.0)]
    # p10 auto: same page as a manual one. p12 at 580s: a later page earlier than the manual p10.
    assert keep_auto_markers(auto, manual) == [(5, 300.0), (20, 1200.0)]
