"""All reader-facing words are in text.yaml: none is typed into the code too, and every entry is used."""
import re
from pathlib import Path

from topic_mail import checks

from congress_common.text import TEXT, head

SRC = Path(__file__).resolve().parents[1] / "src" / "congress_common"
OWNER = {"actions": "actions.py", "upcoming": "upcoming.py"}   # the module that reads each section


def test_sections_have_owners():
    assert set(TEXT) == set(OWNER)


def test_every_text_key_is_used_by_its_owner():
    for section, keys in TEXT.items():
        code = (SRC / OWNER[section]).read_text(encoding="utf-8")
        for k in keys:
            assert re.search(rf"""["']{k}["']""", code), f"text.yaml {section}.{k} is not used in {OWNER[section]}"


def test_every_text_key_is_used():
    assert not checks.unused_text_keys(TEXT, SRC.glob("*.py"))


def test_no_text_typed_into_code():
    assert not checks.text_in_code_problems(TEXT, SRC.glob("*.py"))


def test_head():
    assert head(TEXT["actions"]["sent_to"]) == "Sent to "
