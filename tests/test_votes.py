"""votes.py: has the House already voted on a floor-schedule bill? Recorded from clerk.house.gov/evs/2026 on
2026-12-01: roll 327 (Nov 19, H R 4464), 328 (Nov 30, S 4394), 329 (Nov 30, H R 3100, the newest real roll) and 330
(past the end: 200 with '<xml>Error sanitizing file ...</xml>')."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from congress_common import upcoming, votes

FIX = Path(__file__).resolve().parent / "fixtures" / "clerk"
ROLL = {n: (FIX / f"roll{n}.xml").read_text(encoding="utf-8") for n in (327, 328, 329, 330)}
MON = dt.date(2026, 11, 30)
TODAY = dt.date(2026, 12, 1)


def clerk(last=329, calls=None):
    """A fake Clerk for 2026: rolls 1..last are real (older ones dated Nov 19 or earlier), past last the empty body."""
    def get(url, *a, **k):
        if calls is not None:
            calls.append(url)
        m = re.fullmatch(r"https://clerk\.house\.gov/evs/2026/roll(\d+)\.xml", url)
        assert m, url
        n = int(m.group(1))
        if n > last:
            return ROLL[330].replace("roll330", f"roll{n:03d}")
        if n in ROLL and n <= 329:
            return ROLL[n]
        return ROLL[327].replace("<rollcall-num>327<", f"<rollcall-num>{n}<")
    return get


def test_parse_a_real_roll_and_the_past_the_end_body():
    r = votes.parse_roll(ROLL[329])
    assert r == {"roll": 329, "date": dt.date(2026, 11, 30), "legis_num": "H R 3100", "congress": 119,
                 "question": "On Motion to Suspend the Rules and Pass, as Amended"}
    assert votes.parse_roll(ROLL[330]) is None
    with pytest.raises(Exception):
        votes.parse_roll("<html><body>Service Unavailable")      # a broken feed is not 'no more rolls'


def test_legis_key():
    assert votes.legis_key("H R 2347", 119) == "119-hr-2347"
    assert votes.legis_key("H RES 1530", 119) == "119-hres-1530"
    assert votes.legis_key("S 4394", 119) == "119-s-4394"
    assert votes.legis_key("", 119) is None and votes.legis_key("QUORUM", 119) is None


def test_newest_roll_is_the_last_with_an_action_date():
    assert votes.newest_roll(2026, clerk()) == 329
    assert votes.newest_roll(2026, clerk(last=512)) == 512
    assert votes.newest_roll(2026, clerk(last=0)) == 0


def test_rolls_since_scans_back_to_the_monday():
    calls = []
    rs = votes.rolls_since(MON, TODAY, clerk(calls=calls))
    assert [r["roll"] for r in rs] == [329, 328]                  # 327 is Nov 19: the scan stops there


def entry(key, week="2026-11-30"):
    return {"key": key, "floor_text": "x", "category": "c", "week": week}


def test_a_bill_with_a_roll_call_since_its_monday_is_dropped():
    kept, info = votes.check([entry("119-hr-3100"), entry("119-hr-2347")], TODAY, clerk(), lambda key: [])
    assert [e["key"] for e in kept] == ["119-hr-2347"] and kept[0]["votes_checked"] is True
    assert info["checked"] and info["dropped"] == {
        "119-hr-3100": ["roll 329 on 2026-11-30: On Motion to Suspend the Rules and Pass, as Amended"]}


def test_a_roll_call_before_the_monday_does_not_count():
    # H R 4464's roll 327 was Nov 19; on the schedule for the week of Nov 30 it is still coming up
    kept, _ = votes.check([entry("119-hr-4464")], TODAY, clerk(), lambda key: [])
    assert [e["key"] for e in kept] == ["119-hr-4464"]


# Congress.gov's actions for four bills on the House schedule for the week of Nov 30, recorded Dec 1, 2026
ACTIONS = json.loads((FIX / "house_actions_2026-12-01.json").read_text(encoding="utf-8"))


def test_only_a_vote_outcome_on_congress_gov_drops_a_bill():
    """S. 3296 passed by voice vote and H.R. 3100 by roll call on Nov 30: dropped. S. 4631 and S. 4850 were debated
    and their votes postponed after an objection: still coming up (Abigail, Dec 1)."""
    entries = [entry(k) for k in ("119-s-4631", "119-s-4850", "119-s-3296", "119-hr-3100")]
    no_rolls = clerk(last=327)                                    # Congress.gov alone decides here
    kept, info = votes.check(entries, TODAY, no_rolls, lambda key: ACTIONS[key])
    assert [e["key"] for e in kept] == ["119-s-4631", "119-s-4850"]
    assert sorted(info["dropped"]) == ["119-hr-3100", "119-s-3296"]
    assert any("Agreed to by voice vote" in x for x in info["dropped"]["119-s-3296"])
    assert any("(Roll no. 329)" in x for x in info["dropped"]["119-hr-3100"])
    for key in ("119-s-4631", "119-s-4850"):                     # none of their floor actions is an outcome
        assert votes.house_floor_actions(ACTIONS[key], MON) == []


def test_outcome_texts():
    def drops(text):
        return bool(votes.house_floor_actions([{"actionDate": "2026-12-01", "sourceSystem": {"code": 2},
                                                "text": text}], MON))
    for t in ("On motion to suspend the rules and pass the bill Agreed to by voice vote.",
              "Motion to reconsider laid on the table Agreed to without objection.",
              "On motion that the House agree to the Senate amendment Agreed to by recorded vote: 216 - 212 (Roll no. 340).",
              "On passage Passed by recorded vote: 220 - 210 (Roll no. 341).",
              "On motion to suspend the rules and pass the bill Failed by the Yeas and Nays: (2/3 required): 200 - 220."):
        assert drops(t), t
    for t in ("Considered under suspension of the rules.", "Considered as unfinished business.",
              "DEBATE - The House proceeded with forty minutes of debate on S. 4631.",
              "Mr. Grothman moved to suspend the rules and pass the bill, as amended.",
              "At the conclusion of debate, the Yeas and Nays were demanded and ordered. Pursuant to the provisions of "
              "clause 8, rule XX, the Chair announced that further proceedings on the motion would be postponed.",
              "Rules Committee Resolution H. Res. 1600 Reported to House.",
              "On agreeing to the Smith amendment (A001) Agreed to by voice vote.",
              "On motion to recommit Failed by recorded vote: 200 - 215 (Roll no. 339)."):
        assert not drops(t), t
    # a Senate action, or a House outcome before the floor week's Monday: not counted
    assert not votes.house_floor_actions([{"actionDate": "2026-11-30", "sourceSystem": {"code": 0},
                                           "text": "Passed Senate with an amendment."}], MON)
    assert not votes.house_floor_actions([{"actionDate": "2026-11-19", "sourceSystem": {"code": 2},
                                           "text": "On passage Passed by voice vote."}], MON)


def test_clerk_unreadable_keeps_the_lines_but_marks_them_unchecked(capsys):
    def down(url, *a, **k):
        raise RuntimeError("GET failed: timeout")
    kept, info = votes.check([entry("119-hr-2347")], TODAY, down, lambda key: [])
    assert [e["key"] for e in kept] == ["119-hr-2347"] and kept[0]["votes_checked"] is False
    assert not info["checked"] and "timeout" in info["error"]
    assert "WARNING" in capsys.readouterr().err
    # an HTML error page instead of XML is unreadable too, not 'no rolls'
    kept, info = votes.check([entry("119-hr-2347")], TODAY, lambda u, *a, **k: "<html>busy", lambda key: [])
    assert not info["checked"] and kept[0]["votes_checked"] is False


def test_congress_gov_unreadable_marks_that_bill_unchecked():
    def boom(key):
        raise RuntimeError("HTTP 503")
    kept, info = votes.check([entry("119-hr-2347")], TODAY, clerk(), boom)
    assert kept[0]["votes_checked"] is False and info["actions_errors"]


def test_floor_entries_runs_the_check(monkeypatch):
    from congress_common import congress
    monkeypatch.setattr(congress, "house_floor_week", lambda monday, as_of_et, c: [
        {"key": "119-hr-3100", "floor_text": "CHILD Act", "category": "x", "week": str(monday)},
        {"key": "119-hr-2347", "floor_text": "BAAJA", "category": "x", "week": str(monday)}])
    info = {}
    out = upcoming.floor_entries(dt.datetime(2026, 12, 1, 15, tzinfo=dt.timezone.utc), 119, [], info,
                                 get=clerk(), actions_fn=lambda key: [])
    assert [x["key"] for x in out] == ["119-hr-2347"] and out[0]["votes_checked"]
    assert list(info["dropped"]) == ["119-hr-3100"]
