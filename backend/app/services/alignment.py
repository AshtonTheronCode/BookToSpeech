"""Matching a transcript to the PDF's pages. Pure functions: words in, markers out.

For each page we take its first few words (the "probe") and look for the place in the
transcript where they are spoken, using fuzzy matching so small differences ("Mr." vs
"Mister", a misheard name) don't matter. Each match becomes an auto marker.
"""
import re

from rapidfuzz import fuzz

from app.services.sync_math import Marker, contradicts

PROBE_WORDS = 8  # words from the top of each page that we look for
MIN_PAGE_WORDS = 4  # pages with fewer words (covers, images) are skipped
MIN_SCORE = 80  # rapidfuzz similarity (0-100) needed to accept a match
# How far past the previous match to search, in transcript words (about 25 minutes of speech).
# Pages come in order, so searching forward only is faster and avoids matching a phrase
# that happens to appear again later in the book.
SEARCH_AHEAD_WORDS = 4000

TimedWord = tuple[str, float]  # (word, seconds on the whole-book timeline)


def normalize(text: str) -> list[str]:
    """Lower-case words without punctuation, so PDF text and transcript look alike."""
    text = re.sub(r"-\s*\r?\n\s*", "", text)  # "cap-\ntain" -> "captain"
    text = text.replace("’", "").replace("'", "")  # "didn't" and "didn’t" -> "didnt"
    return re.findall(r"[^\W_]+", text.lower())


def find_page_starts(pages: list[list[str]], transcript: list[TimedWord]) -> list[Marker]:
    """pages[0] is page 1's normalized words. Returns (page, seconds) for every page found."""
    spoken = [word for word, _ in transcript]
    markers: list[Marker] = []
    cursor = 0  # only search after the previous match

    for page_number, words in enumerate(pages, start=1):
        if len(words) < MIN_PAGE_WORDS:
            continue
        probe = " ".join(words[:PROBE_WORDS])
        size = min(PROBE_WORDS, len(words))
        best_score, best_index = 0.0, -1
        last_start = min(len(spoken) - size, cursor + SEARCH_AHEAD_WORDS)
        for index in range(cursor, last_start + 1):
            # Whisper sometimes splits a word ("Yangchen" -> "young chen") or merges two,
            # so also try one word fewer and one more
            for length in (size - 1, size, size + 1):
                score = fuzz.ratio(probe, " ".join(spoken[index : index + length]))
                if score > best_score:
                    best_score, best_index = score, index
        if best_score >= MIN_SCORE:
            markers.append((page_number, transcript[best_index][1]))
            cursor = best_index + 1
    return markers


def keep_auto_markers(auto: list[Marker], manual: list[Marker]) -> list[Marker]:
    """Manual markers always win: drop auto markers that contradict any manual one."""
    return [marker for marker in auto if not any(contradicts(m, marker) for m in manual)]
