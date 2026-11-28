"""The last line of every Congress email: 'Written with Claude. [How this is made](...) · [Code](...)'.

congress-ai-weekly always says "Written with Claude."; tracker-weekly says it only when the email has Claude's
text in it (claude=False drops those words). Same output as each pipeline wrote before. The words are in text.yaml (footer).
"""
from __future__ import annotations

from .markdown import link
from .text import TEXT

T = TEXT["footer"]


def footer(how_url: str, repo_url: str, claude: bool = True) -> str:
    return (T["claude"] if claude else "") + f"{link(T['how'], how_url)} · {link(T['code'], repo_url)}"
