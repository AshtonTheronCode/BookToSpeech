"""Audio-page sync maths. Pure functions: numbers in, numbers out - no database, no web.

An *anchor* is a (page, seconds) point meaning "this page starts at this time".
Between two anchors, every page is assumed to take the same time (linear interpolation).
Two anchors always exist: page 1 starts at 0, and the audio ends where the page after
the last page would start. Sync markers add anchors in between.
"""
import math

Anchor = tuple[float, float]  # (page, seconds)
Marker = tuple[int, float]  # (page, seconds) from a SyncMarker

# Float rounding can turn 14.0 into 13.999999999; this keeps it on page 14
EPSILON = 1e-9


def build_anchors(markers: list[Marker], page_count: int, total_seconds: float) -> list[Anchor]:
    points: dict[int, float] = {1: 0.0, page_count + 1: total_seconds}
    for page, seconds in markers:
        if 1 <= page <= page_count:
            points[page] = seconds  # a marker on page 1 replaces the "page 1 at 0:00" guess

    # Keep only anchors where time moves forward, so every segment has a positive length
    anchors: list[Anchor] = []
    for page, seconds in sorted(points.items()):
        if not anchors or seconds > anchors[-1][1]:
            anchors.append((page, seconds))
    return anchors


def time_to_page(seconds: float, anchors: list[Anchor], page_count: int) -> int:
    """Which page is being read at this moment of the audio."""
    for (page0, time0), (page1, time1) in zip(anchors, anchors[1:]):
        if seconds < time1:
            progress = (seconds - time0) / (time1 - time0)
            page = math.floor(page0 + progress * (page1 - page0) + EPSILON)
            return min(max(page, 1), page_count)
    return page_count


def page_to_time(page: int, anchors: list[Anchor]) -> float:
    """When this page starts in the audio - the same sum in reverse."""
    for (page0, time0), (page1, time1) in zip(anchors, anchors[1:]):
        if page < page1:
            return time0 + (page - page0) / (page1 - page0) * (time1 - time0)
    return anchors[-1][1]


def page_starts(markers: list[Marker], page_count: int, total_seconds: float) -> list[float]:
    """Start time of every page: index 0 is page 1. Sent to the reader as its page map."""
    anchors = build_anchors(markers, page_count, total_seconds)
    return [page_to_time(page, anchors) for page in range(1, page_count + 1)]


def contradicts(old: Marker, new: Marker) -> bool:
    """True if two markers can't both be right: same page, or later page at an earlier time."""
    old_page, old_seconds = old
    new_page, new_seconds = new
    if old_page == new_page:
        return True
    if old_page < new_page:
        return old_seconds >= new_seconds
    return old_seconds <= new_seconds
