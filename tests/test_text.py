"""All reader-facing words are in text.yaml: none is typed into the code too, and every entry is used."""
import ast
import re
from pathlib import Path

from congress_common.text import TEXT, head

SRC = Path(__file__).resolve().parents[1] / "src" / "congress_common"
OWNER = {"footer": "footer.py", "actions": "actions.py", "upcoming": "upcoming.py"}   # the module that reads each section


def code_strings(path: Path) -> list[str]:
    """Every string written in the code, except docstrings (they describe the output) and regular expressions given
    to re (they match Congress.gov's text, such as "Reported by" in an action, not the email's)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", None) == "re":
            skip |= {id(c) for a in n.args[:1] for c in ast.walk(a)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip]


def segments(template: str) -> list[str]:
    """The fixed words of a template, between its {placeholders}, that are at least two words long."""
    return [s.strip() for s in re.split(r"\{[^}]*\}", template) if len(s.split()) >= 2]


def test_sections_have_owners():
    assert set(TEXT) == set(OWNER)


def test_every_text_key_is_used():
    for section, keys in TEXT.items():
        code = (SRC / OWNER[section]).read_text(encoding="utf-8")
        for k in keys:
            assert re.search(rf"""["']{k}["']""", code), f"text.yaml {section}.{k} is not used in {OWNER[section]}"


def test_no_text_typed_into_code():
    strings = {p.name: code_strings(p) for p in SRC.glob("*.py")}
    for section, keys in TEXT.items():
        for k, v in keys.items():
            for seg in segments(v):
                for name, ss in strings.items():
                    assert not any(seg[:40] in s for s in ss), f"{name} repeats text.yaml {section}.{k}: {seg[:40]!r}"


def test_head():
    assert head(TEXT["actions"]["sent_to"]) == "Sent to "
