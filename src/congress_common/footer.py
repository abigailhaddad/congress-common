"""The last line of every Congress email: 'Written with Claude. [How this is made](...) · [Code](...)'.

congress-ai-weekly always says "Written with Claude."; tracker-weekly says it only when the email has Claude's
text in it (claude=False drops those words). Same output as each pipeline wrote before.
"""
from __future__ import annotations

from .markdown import link


def footer(how_url: str, repo_url: str, claude: bool = True) -> str:
    return ("Written with Claude. " if claude else "") + f"{link('How this is made', how_url)} · {link('Code', repo_url)}"
