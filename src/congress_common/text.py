"""The words congress-common writes into the emails, read from text.yaml (shipped inside the package)."""
from __future__ import annotations

from importlib.resources import files

import yaml

TEXT: dict[str, dict[str, str]] = yaml.safe_load(files(__package__).joinpath("text.yaml").read_text(encoding="utf-8"))


def head(template: str) -> str:
    """The fixed words a template starts with, before its first {placeholder}: "Sent to {committee}" -> "Sent to "."""
    return template.split("{", 1)[0]
