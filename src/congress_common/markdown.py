"""Markdown helpers shared by the Congress emails: escaping, links, dates, title cuts.

Moved unchanged from congress-ai-weekly's render.py (tracker-weekly had identical esc, url and short_date).
"""
from __future__ import annotations

import datetime as dt
import html
from urllib.parse import quote as urlquote

TITLE_MAX = 90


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


def truncate(s: str, n: int = TITLE_MAX) -> str:
    s = " ".join(str(s or "").split())
    if len(s) <= n:
        return s
    cut = s[:n - 1].rsplit(" ", 1)[0].rstrip(",;:—-")
    return cut + "…"
