from congress_common import congress


def test_the_week_a_congress_begins_and_the_weeks_after_take_both():
    import datetime as dt
    f = lambda a, b: congress.congresses_for(dt.date.fromisoformat(a), dt.date.fromisoformat(b))  # noqa: E731
    assert f("2026-12-21", "2026-12-27") == [119]
    assert f("2026-12-28", "2027-01-03") == [119, 120]           # Jan 3 is a Sunday: the week ends in the 120th
    assert f("2027-01-04", "2027-01-10") == [119, 120]           # bills of the 119th are still being signed
    assert f("2027-02-01", "2027-02-07") == [120]
    assert f("2025-12-29", "2026-01-04") == [119]                # a new year, the same Congress
