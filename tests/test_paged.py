"""congress._paged: a short read against the API's own count is an error, not a quieter week."""
import pytest

from congress_common import congress, http


def test_a_short_read_raises(monkeypatch):
    monkeypatch.setattr(http, "get", lambda url, params, key: {"actions": [{"x": 1}] * 3, "pagination": {"count": 9}})
    with pytest.raises(RuntimeError, match="received 3 actions, the API reports 9"):
        congress._paged("https://api.congress.gov/v3/x", {}, "actions")


def test_all_pages_read_matches_the_count(monkeypatch):
    pages = {0: {"actions": [{"x": 1}] * 250, "pagination": {"count": 300, "next": "n"}},
             250: {"actions": [{"x": 1}] * 50, "pagination": {"count": 300}}}
    monkeypatch.setattr(http, "get", lambda url, params, key: pages[params["offset"]])
    assert len(congress._paged("https://api.congress.gov/v3/x", {}, "actions")) == 300


def test_no_count_or_an_empty_list_with_count_zero_is_fine(monkeypatch):
    monkeypatch.setattr(http, "get", lambda url, params, key: {"actions": [], "pagination": {"count": 0}})
    assert congress._paged("https://api.congress.gov/v3/x", {}, "actions") == []
    monkeypatch.setattr(http, "get", lambda url, params, key: {"actions": [{"x": 1}]})
    assert len(congress._paged("https://api.congress.gov/v3/x", {}, "actions")) == 1
