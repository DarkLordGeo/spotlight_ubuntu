"""Fast fuzzy scoring, modelled on Ulauncher's get_score (favor word starts and short texts)."""

import unicodedata
from functools import lru_cache


@lru_cache(maxsize=4096)
def normalize(text: str) -> str:
    # casefold + strip accents, so "motorhead" matches "Motörhead"
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def _initials(text: str) -> str:
    return "".join(w[0] for w in text.replace("-", " ").replace("_", " ").split() if w)


def score(query: str, text: str) -> float:
    """Return 0..100. 0 means no match."""
    if not query or not text:
        return 0.0
    q, t = normalize(query), normalize(text)
    length_penalty = min(len(t) - len(q), 40) * 0.1
    if t == q:
        return 100.0
    if t.startswith(q):
        return 92.0 - length_penalty
    pos = t.find(q)
    if pos > 0 and not t[pos - 1].isalnum():
        return 84.0 - length_penalty  # match at a word start
    if len(q) > 1 and _initials(t).startswith(q):
        return 80.0 - length_penalty  # "vsc" -> "Visual Studio Code"
    if pos > 0:
        return 70.0 - length_penalty - min(pos, 20) * 0.2
    # subsequence: every query char appears in order
    idx, gaps, last = 0, 0, -1
    for ch in q:
        idx = t.find(ch, idx)
        if idx < 0:
            return 0.0
        if last >= 0:
            gaps += idx - last - 1
        last = idx
        idx += 1
    if len(q) < 3:
        return 0.0
    return max(0.0, 55.0 - gaps * 1.5 - length_penalty)


def highlight_span(query: str, text: str):
    """(start, end) of a contiguous match for bolding, or None."""
    q, t = normalize(query), normalize(text)
    if len(t) != len(text):  # normalization changed length; skip highlighting
        return None
    pos = t.find(q)
    return (pos, pos + len(q)) if q and pos >= 0 else None
