"""Markdown helpers shared by the Congress emails: escaping, links, dates, title cuts.

Moved unchanged from congress-ai-weekly's render.py (tracker-weekly had identical esc, url and short_date).
"""
from __future__ import annotations

import datetime as dt
import html
import re
from urllib.parse import quote as urlquote

# Titles (CRS reports, hearings, Record headings, CBO estimates, bills) are shown whole up to this many characters.
# It was 90 until 2026-11-30, which cut "...Infrastructure for Artificial…" (CRS IF12899) and "...Challenges for
# Small…" (a House hearing) before the word that says what they are about; long official titles are fine in an email.
TITLE_MAX = 150


def esc(s) -> str:
    s = html.escape(" ".join(str(s if s is not None else "").split()), quote=False)
    for ch in "\\*_[]`":
        s = s.replace(ch, "\\" + ch)
    return s


def url(u: str) -> str:
    return urlquote(str(u), safe=":/?#=&%@+,;~.-_!$")


def link(text: str, u: str) -> str:
    return f"[{esc(text)}]({url(u)})"


def short_date(d, year: int | None = None) -> str:
    try:
        x = dt.date.fromisoformat(str(d)[:10])
    except ValueError:
        return str(d)
    return f"{x:%b} {x.day}" + (f", {x.year}" if year and x.year != year else "")


# Where a title too long to show whole is cut, in order of preference: the part before one of these reads as a whole
# title ("Main Title: subtitle", "Program, also known as ...", "Committee-Notice of Meeting").
STRONG_BREAKS = (": ", " — ", " – ", "; ", " - ", ", also known as ", "-Notice ")
WEAK_BREAKS = (" (", ", ")
MIN_KEPT = 0.5          # a break is used only when what precedes it is at least half the limit
# A cut never ends on one of these: "...Infrastructure for…" promises a word the reader never gets.
FUNCTION_WORDS = frozenset("a an and as at by during for from in into of on or over the to under via with also "
                           "including between among against about".split())
OPENERS = {"(": ")", "“": "”", "[": "]"}


def _clean_end(head: str) -> str:
    """head with no unclosed parenthesis or quote, no trailing punctuation and no trailing function word."""
    while True:
        before = head
        for o, c in OPENERS.items():
            if head.count(o) > head.count(c):
                head = head[:head.rfind(o)]
        if head.count('"') % 2:
            head = head[:head.rfind('"')]
        head = head.rstrip(" ,;:—–-")
        words = head.split(" ")
        if len(words) > 1 and words[-1].lower().strip(",;:.") in FUNCTION_WORDS:
            head = " ".join(words[:-1])
        if head == before:
            return head


def truncate(s: str, n: int = TITLE_MAX) -> str:
    """s whole when it is at most n characters; else at most n characters ending in "…", cut at a natural break
    (": ", " — ", "; ", ", also known as", ...) when one keeps at least half the limit, else before the last function
    word that keeps half, else at a word; never ending on a function word ("for", "of", "and"), an unclosed
    parenthesis or quote, or punctuation."""
    s = " ".join(str(s or "").split())
    if len(s) <= n:
        return s
    room = n - 1                                     # the "…"
    for breaks in (STRONG_BREAKS, WEAK_BREAKS):
        at = [m.start() for b in breaks for m in re.finditer(re.escape(b), s) if n * MIN_KEPT <= m.start() <= room]
        if at:
            head = _clean_end(s[:max(at)])
            if len(head) >= n * MIN_KEPT:
                return head + "…"
    head = s[:room] if s[room] == " " or " " not in s[:room] else s[:room + 1].rsplit(" ", 1)[0]
    # end at a whole phrase: before the last function word ("...Across Agencies for Artificial" -> "...Across
    # Agencies"), so the cut doesn't fall between a phrase and the word that says what it is about
    words = head.split(" ")
    last = max((i for i, w in enumerate(words) if i and w.lower().strip(",;:.") in FUNCTION_WORDS), default=0)
    if last and len(" ".join(words[:last])) >= n * MIN_KEPT:
        head = " ".join(words[:last])
    head = _clean_end(head)
    return (head or s[:room]) + "…"
