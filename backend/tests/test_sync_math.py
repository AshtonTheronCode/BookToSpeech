"""Unit tests for sync_math. Run from backend/:  python -m pytest"""
import pytest

from app.services.sync_math import build_anchors, contradicts, page_starts, page_to_time, time_to_page

MINUTE = 60.0


def test_readme_example_audio_to_page():
    # README: page 1 at 0:00, page 10 at 12:00, page 20 at 26:00 -> 18:00 is page 14
    anchors = build_anchors([(10, 12 * MINUTE), (20, 26 * MINUTE)], page_count=30, total_seconds=40 * MINUTE)
    assert time_to_page(18 * MINUTE, anchors, page_count=30) == 14


def test_page_to_time_is_the_reverse():
    anchors = build_anchors([(10, 12 * MINUTE), (20, 26 * MINUTE)], page_count=30, total_seconds=40 * MINUTE)
    assert page_to_time(10, anchors) == pytest.approx(12 * MINUTE)
    assert page_to_time(15, anchors) == pytest.approx(19 * MINUTE)  # halfway from page 10 to 20


def test_no_markers_spreads_pages_evenly():
    anchors = build_anchors([], page_count=100, total_seconds=1000.0)
    assert time_to_page(0, anchors, page_count=100) == 1
    assert time_to_page(505, anchors, page_count=100) == 51
    assert page_to_time(51, anchors) == pytest.approx(500)


def test_a_page_start_belongs_to_that_page_despite_rounding():
    starts = page_starts([(7, 123.456)], page_count=50, total_seconds=3333.3)
    anchors = build_anchors([(7, 123.456)], page_count=50, total_seconds=3333.3)
    for page, start in enumerate(starts, start=1):
        assert time_to_page(start, anchors, page_count=50) == page


def test_going_back_returns_to_the_previous_page():
    anchors = build_anchors([(10, 600.0), (11, 660.0)], page_count=20, total_seconds=1200.0)
    assert time_to_page(665, anchors, page_count=20) == 11
    assert time_to_page(665 - 10, anchors, page_count=20) == 10  # back 10 seconds


def test_times_outside_the_audio_are_clamped():
    anchors = build_anchors([(1, 30.0)], page_count=10, total_seconds=600.0)  # intro before page 1
    assert time_to_page(5, anchors, page_count=10) == 1
    assert time_to_page(99_999, anchors, page_count=10) == 10


def test_markers_outside_the_book_are_ignored():
    assert build_anchors([(0, 5.0), (99, 50.0)], page_count=10, total_seconds=100.0) == [(1, 0.0), (11, 100.0)]


def test_page_starts_has_one_entry_per_page_and_never_goes_backwards():
    starts = page_starts([(5, 100.0), (6, 400.0)], page_count=10, total_seconds=1000.0)
    assert len(starts) == 10
    assert starts[0] == 0.0
    assert starts == sorted(starts)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ((20, 26 * MINUTE), (20, 25 * MINUTE), True),  # same page: replaced
        ((20, 26 * MINUTE), (22, 25 * MINUTE), True),  # later page, earlier time
        ((10, 12 * MINUTE), (22, 25 * MINUTE), False),  # consistent
        ((30, 20 * MINUTE), (22, 25 * MINUTE), True),  # earlier page, later time
        ((30, 40 * MINUTE), (22, 25 * MINUTE), False),  # consistent
    ],
)
def test_contradicts(old, new, expected):
    assert contradicts(old, new) is expected
