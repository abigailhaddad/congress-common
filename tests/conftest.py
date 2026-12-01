import pytest

from congress_common import http


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test reaches the network: a test that needs a response fakes http.get (or passes its own get)."""
    def refuse(url, *a, **k):
        raise RuntimeError(f"no network in tests: {url}")
    monkeypatch.setattr(http, "get", refuse)
