"""Has the House already voted on a bill the floor schedule lists? (2026-12-01)

The House floor schedule lists a week's bills before the week starts and keeps them listed after the House acts, and
Congress.gov's actions run about a day behind. A Coming up line ("Week of Nov 30 · House floor · Vote on the Senate's
changes to H.R. 2347") or a top item built on it would be stale if the vote happened between the schedule and the
send. Two checks, both from the floor week's Monday on:

- the House Clerk's roll calls (clerk.house.gov/evs/<year>/rollNNN.xml): any roll call whose legis-num is the bill
  ("H R 2347"). Past the last real roll the Clerk still answers 200, with a short body that has no <action-date>
  ('<xml>Error sanitizing file "roll350.xml". Please try again.</xml>', Dec 1, 2026), so the newest real roll is
  found by probing for <action-date>, and the scan runs back from it until a roll's action-date is before the Monday;
- Congress.gov's actions for the bill (not cached): an action from the House floor (sourceSystem code 2) dated on
  or after the Monday that records a vote's outcome on the bill (OUTCOME): passed, agreed to, failed, by voice or
  recorded vote. Debate, consideration, or a vote postponed is not one (2026-12-01, Abigail): the bill stays.

A bill that either check finds is dropped from Coming up. If the Clerk feed can't be read, nothing is dropped on its
account, the failure is printed to stderr and returned (``checked`` False), and a pipeline must not build a top item
on a floor entry that day (congress-ai-weekly render.floor_lead).
"""
from __future__ import annotations

import datetime as dt
import re
import sys
import xml.etree.ElementTree as ET

from . import http

ROLL_URL = "https://clerk.house.gov/evs/{year}/roll{n:03d}.xml"
API = "https://api.congress.gov/v3"
_TYPE = {"HR": "hr", "S": "s", "HRES": "hres", "SRES": "sres", "HJRES": "hjres", "SJRES": "sjres",
         "HCONRES": "hconres", "SCONRES": "sconres"}
MAX_ROLL = 2000          # a session has never had this many roll calls
CONFIRM_EMPTY = 3        # the newest real roll is followed by this many rolls without an action-date


def legis_key(legis_num: str, congress: int) -> str | None:
    """'H R 2347' -> '119-hr-2347'; 'H RES 1530' -> '119-hres-1530'; 'QUORUM' or '' -> None."""
    m = re.fullmatch(r"\s*([A-Z][A-Z ]*?)\s*(\d+)\s*", legis_num or "")
    if not m:
        return None
    t = _TYPE.get(m.group(1).replace(" ", ""))
    return f"{int(congress)}-{t}-{int(m.group(2))}" if t else None


def parse_roll(raw) -> dict | None:
    """{roll, date, legis_num, congress, question} for a real roll call, or None for the Clerk's past-the-end body
    (anything without an action-date). A body that is not XML at all raises, so a broken feed is not read as
    'no more rolls'."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    root = ET.fromstring(text.strip())
    meta = root.find("vote-metadata")
    if meta is None or not (meta.findtext("action-date") or "").strip():
        return None
    return {"roll": int(meta.findtext("rollcall-num") or 0),
            "date": dt.datetime.strptime(meta.findtext("action-date").strip(), "%d-%b-%Y").date(),
            "legis_num": " ".join((meta.findtext("legis-num") or "").split()),
            "congress": int(meta.findtext("congress") or 0),
            "question": " ".join((meta.findtext("vote-question") or "").split())}


def _roll(year: int, n: int, get) -> dict | None:
    return parse_roll(get(ROLL_URL.format(year=year, n=n), timeout=30))


def newest_roll(year: int, get=None) -> int:
    """The number of the newest real roll call of the year (0 if none): gallop up from roll 1 to a roll without an
    action-date, binary-search the gap, then make sure the next CONFIRM_EMPTY rolls are empty too (a real roll past
    an empty one moves the search on)."""
    get = get or http.get
    if _roll(year, 1, get) is None:
        return 0
    lo, hi = 1, 2
    while hi <= MAX_ROLL and _roll(year, hi, get) is not None:
        lo, hi = hi, hi * 2
    hi = min(hi, MAX_ROLL + 1)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _roll(year, mid, get) is not None:
            lo = mid
        else:
            hi = mid
    for k in range(1, CONFIRM_EMPTY + 1):
        if _roll(year, lo + k, get) is not None:
            return newest_roll_from(year, lo + k, get)
    return lo


def newest_roll_from(year: int, start: int, get) -> int:
    n, empty = start, 0
    last = start
    while empty < CONFIRM_EMPTY and n < MAX_ROLL:
        n += 1
        if _roll(year, n, get) is not None:
            last, empty = n, 0
        else:
            empty += 1
    return last


def rolls_since(monday: dt.date, today: dt.date, get=None) -> list[dict]:
    """Every real roll call dated on or after monday, through today (the years in between each scanned back from
    their newest roll until a roll is dated before monday). Raises when the Clerk can't be read."""
    get = get or http.get
    out = []
    for year in range(monday.year, today.year + 1):
        n = newest_roll(year, get)
        while n >= 1:
            r = _roll(year, n, get)
            n -= 1
            if r is None:
                continue                                # a gap inside the year: keep going back
            if r["date"] < monday:
                break
            out.append(r)
    return out


# A House floor action that records a vote's outcome on the bill ("On motion to suspend the rules and pass the bill
# Agreed to by voice vote.", "... Agreed to by the Yeas and Nays: ... (Roll no. 329).", "Passed", "Failed", and the
# "Motion to reconsider laid on the table Agreed to without objection." that follows a passage). Debate, consideration,
# a motion made, a vote demanded or postponed ("Mr. Grothman objected to the vote ... Further proceedings on the motion
# were postponed.", S. 4631, Nov 30, 2026) records no outcome: the vote is still to come.
OUTCOME = re.compile(r"\b(?:Agreed to|Not agreed to|Failed|Passed|Rejected)\b")
# outcomes that are not the bill's own: an amendment offered to it, a motion to recommit, the previous question
NOT_THE_BILL = re.compile(r"^On agreeing to the .*amendment|\brecommit|\bprevious question|^Rules Committee Resolution",
                          re.I)


def house_floor_actions(actions: list[dict], monday: dt.date) -> list[dict]:
    """Congress.gov actions from the House floor dated on or after monday that record a vote's outcome on the bill
    (OUTCOME, less NOT_THE_BILL)."""
    out = []
    for a in actions or []:
        if (a.get("sourceSystem") or {}).get("code") != 2:          # 2: the House floor
            continue
        try:
            d = dt.date.fromisoformat(str(a.get("actionDate"))[:10])
        except ValueError:
            continue
        text = " ".join(str(a.get("text") or "").split())
        if d < monday or not OUTCOME.search(text) or NOT_THE_BILL.search(text):
            continue
        out.append(a)
    return out


def bill_actions_fresh(key: str, get=None) -> list[dict]:
    """Congress.gov's actions for the bill, not cached."""
    get = get or http.get
    c, t, n = key.split("-")
    d = get(f"{API}/bill/{c}/{t}/{n}/actions", {"format": "json", "limit": 250}, key="congress")
    return d.get("actions") or []


def check(entries: list[dict], today: dt.date, get=None, actions_fn=None) -> tuple[list[dict], dict]:
    """(the floor entries not yet acted on, what was found). entries: congress.house_floor_week's, each with key and
    week (its Monday). Each kept entry gets votes_checked: True when the Clerk's roll calls were read, else False."""
    get = get or http.get
    actions_fn = actions_fn or (lambda key: bill_actions_fresh(key, get))
    info = {"checked": True, "error": None, "dropped": {}, "rolls_scanned": 0, "actions_errors": []}
    mondays = sorted({dt.date.fromisoformat(e["week"]) for e in entries})
    by_monday = {}
    if mondays:
        try:
            rolls = rolls_since(mondays[0], today, get)
            info["rolls_scanned"] = len(rolls)
            for m in mondays:
                by_monday[m] = [r for r in rolls if r["date"] >= m]
        except Exception as exc:  # noqa: BLE001 - be safe: no top item from the floor schedule this run
            info["checked"] = False
            info["error"] = f"House Clerk roll calls: {type(exc).__name__}: {exc}"
            print(f"WARNING: could not read the House Clerk's roll calls; floor bills can't be checked for votes "
                  f"already taken, so no top item comes from the floor schedule this run. {info['error']}",
                  file=sys.stderr)
    kept = []
    for e in entries:
        monday = dt.date.fromisoformat(e["week"])
        hits = [f"roll {r['roll']} on {r['date']}: {r['question']}" for r in by_monday.get(monday, [])
                if legis_key(r["legis_num"], r["congress"]) == e["key"]]
        try:
            hits += [f"Congress.gov {a.get('actionDate')}: {a.get('text')}"
                     for a in house_floor_actions(actions_fn(e["key"]), monday)]
        except Exception as exc:  # noqa: BLE001 - the Clerk check still stands; noted
            info["actions_errors"].append(f"{e['key']}: {type(exc).__name__}: {exc}")
            print(f"WARNING: Congress.gov actions for {e['key']} could not be read: {exc}", file=sys.stderr)
        if hits:
            info["dropped"][e["key"]] = hits
            continue
        kept.append({**e, "votes_checked": info["checked"] and not any(
            x.startswith(e["key"] + ":") for x in info["actions_errors"])})
    return kept, info
