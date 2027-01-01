"""Congress.gov committee meetings, the House floor schedule, and bill keys/labels/links.

Moved unchanged from congress-ai-weekly's sources.py.
"""
from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET

from . import http

API = "https://api.congress.gov/v3"


TYPE_URL = {"hr": "house-bill", "s": "senate-bill", "hjres": "house-joint-resolution",
            "sjres": "senate-joint-resolution", "hconres": "house-concurrent-resolution",
            "sconres": "senate-concurrent-resolution", "hres": "house-resolution", "sres": "senate-resolution"}


TYPE_LABEL = {"hr": "H.R.", "s": "S.", "hjres": "H.J.Res.", "sjres": "S.J.Res.", "hconres": "H.Con.Res.",
              "sconres": "S.Con.Res.", "hres": "H.Res.", "sres": "S.Res."}


def congress_for(d: dt.date) -> int:
    c = (d.year - 1789) // 2 + 1
    if d.year % 2 == 1 and d < dt.date(d.year, 1, 3):
        c -= 1
    return c


def congresses_for(start: dt.date, end: dt.date) -> list[int]:
    """The Congresses whose bills can have news from start through end, oldest first: both in the week a new one begins,
    and the one that just ended for the four weeks after, while its last bills are signed (48 of the 118th's laws have a
    latest action of Jan 4, 2025, the 119th's second day). Asking only for the Congress sitting on the week's last day
    would have left every signing of Dec 28, 2026 - Jan 2, 2027 out of the Jan 6 emails."""
    return list(range(congress_for(start - dt.timedelta(days=28)), congress_for(end) + 1))


def bill_key(congress, btype, number) -> str:
    return f"{int(congress)}-{str(btype).lower()}-{int(number)}"


def bill_url(key: str) -> str:
    c, t, n = key.split("-")
    return f"https://www.congress.gov/bill/{c}th-congress/{TYPE_URL[t]}/{n}"


def bill_label(key: str) -> str:
    c, t, n = key.split("-")
    return f"{TYPE_LABEL[t]} {n}"


def _paged(url: str, params: dict, field: str) -> list[dict]:
    out, offset = [], 0
    while True:
        d = http.get(url, {**params, "limit": 250, "offset": offset, "format": "json"}, key="congress")
        rows = d.get(field) or []
        out += rows
        if not rows or not (d.get("pagination") or {}).get("next"):
            count = (d.get("pagination") or {}).get("count")
            if isinstance(count, int) and len(out) < count:   # a short read would look like fewer actions or meetings
                raise RuntimeError(f"{url}: received {len(out)} {field}, the API reports {count}")
            return out
        offset += len(rows)


def meetings(congress: int, since: dt.datetime, until: dt.datetime) -> list[dict]:
    f = "%Y-%m-%dT%H:%M:%SZ"
    rows = _paged(f"{API}/committee-meeting/{congress}",
                  {"fromDateTime": since.strftime(f), "toDateTime": until.strftime(f)}, "committeeMeetings")
    seen, out = set(), []
    for r in rows:
        k = (r.get("chamber"), r.get("eventId"))
        if k in seen:
            continue
        seen.add(k)
        d = http.get(f"{API}/committee-meeting/{congress}/{str(r['chamber']).lower()}/{r['eventId']}",
                     {"format": "json"}, key="congress", cache=True).get("committeeMeeting") or {}
        out.append(d)
    return out


def meeting_url(m: dict) -> str:
    return f"https://www.congress.gov/event/{m.get('congress')}th-congress/{str(m.get('chamber')).lower()}-event/{m.get('eventId')}"


def meeting_detail_fresh(m: dict) -> dict:
    """The meeting as Congress.gov has it right now (no cache): used to re-check status before a send."""
    return http.get(f"{API}/committee-meeting/{m.get('congress')}/{str(m.get('chamber')).lower()}/{m.get('eventId')}",
                    {"format": "json"}, key="congress").get("committeeMeeting") or {}


FLOOR_URL = "https://docs.house.gov/floor/Download.aspx?file=/billsthisweek/{d:%Y%m%d}/{d:%Y%m%d}.xml"


# A bill number: group 1 its type, group 2 its number. The floor schedule's <legis-num> is searched, not matched at
# the start: most entries are just the number ("H.R. 7934", "H.R.1520"), but a vote on the Senate's changes to a House
# bill is listed as "Senate amendment to H.R. 2347" (also "Senate Amendment to H.R.1520", "Senate amendments to H.R.
# 7148", "S. Amdt. to H.R. 452"; SENATE_CHANGES). Matched at the start, these were skipped and never reached Coming up
# (week of Nov 30, 2026: H.R. 2347, H.R. 4624, H.R. 1520).
LEGIS = re.compile(r"(?<![A-Za-z.])(H\.\s?R\.|S\.|H\.\s?Res\.|S\.\s?Res\.|H\.\s?J\.\s?Res\.|S\.\s?J\.\s?Res\.|H\.\s?Con\.\s?Res\.|S\.\s?Con\.\s?Res\.)\s*(\d+)")
SENATE_CHANGES = re.compile(r"(?i)^(?:Senate\s+amendments?|S\.\s?Amdt\.)\s+to\b")


LEGIS_TYPE = {"H.R.": "hr", "S.": "s", "H.Res.": "hres", "S.Res.": "sres", "H.J.Res.": "hjres", "S.J.Res.": "sjres",
              "H.Con.Res.": "hconres", "S.Con.Res.": "sconres"}


def house_floor_week(monday: dt.date, as_of_eastern: dt.datetime, congress: int) -> list[dict]:
    """Bills on the Majority Leader's weekly schedule for the week starting monday, as the schedule stood at
    as_of_eastern (naive Eastern time): items added by then and not removed by then. [] if not published.
    senate_changes: the item is a House vote on the Senate's changes to the bill ("Senate amendment to H.R. 2347").
    floor_title: the floor text minus ", as amended" (floor_title); files: the schedule's links to the text it lists."""
    try:
        raw = http.get(FLOOR_URL.format(d=monday))
    except http.NotFound:
        return []
    if not isinstance(raw, str) or "<floorschedule" not in raw:
        return []
    root = ET.fromstring(raw)
    out = []
    for cat in root.iter("category"):
        for it in cat.iter("floor-item"):
            add = it.get("add-date") or ""
            rem = it.get("remove-date") or ""
            if add and dt.datetime.fromisoformat(add[:19]) > as_of_eastern:
                continue
            if rem and dt.datetime.fromisoformat(rem[:19]) <= as_of_eastern:
                continue
            num = (it.findtext("legis-num") or "").strip()
            m = LEGIS.search(num)
            if not m:
                continue
            t = LEGIS_TYPE.get(re.sub(r"\s+", "", m.group(1)))
            if not t:
                continue
            floor_text = " ".join((it.findtext("floor-text") or "").split())
            out.append({"key": bill_key(congress, t, m.group(2)), "floor_text": floor_text,
                        "floor_title": floor_title(floor_text),
                        "files": [f.get("doc-url") for f in it.iter("file") if f.get("doc-url")],
                        "category": cat.get("type"), "week": str(monday), "senate_changes": bool(SENATE_CHANGES.match(num))})
    return out


# ", as amended" after a floor title: the House will vote on the bill with changes (a suspension's amendment)
AS_AMENDED = re.compile(r"(?i),?\s*as amended\s*$")


def floor_title(floor_text: str) -> str:
    """The bill's name as the floor schedule gives it: 'Epstein Files Transparency Act II, as amended' ->
    'Epstein Files Transparency Act II'."""
    return AS_AMENDED.sub("", " ".join((floor_text or "").split())).strip()


def bill_titles(key: str) -> list[str]:
    """Every title Congress.gov lists for the bill (display, short and official titles, each version's), not cached:
    a bill renamed on the floor gets a new one."""
    return [r["title"] for r in bill_title_rows(key)]


def bill_title_rows(key: str) -> list[dict]:
    """Every title Congress.gov lists for the bill, in its order, as {title, type, version}: version is the code of the
    text version the title comes from ("IH", "EH", "EAS"), None for the display and popular titles. Not cached: a new
    version's titles reach Congress.gov a day or two after the action that makes it (H.R. 2347 passed the Senate with
    an amendment on Nov 19, 2026; its EAS title is dated Nov 21)."""
    c, t, n = key.split("-")
    d = http.get(f"{API}/bill/{c}/{t}/{n}/titles", {"format": "json", "limit": 250}, key="congress")
    return [{"title": x["title"], "type": x.get("titleType") or "", "version": (x.get("billTextVersionCode") or None)}
            for x in d.get("titles") or [] if x.get("title")]


PACKAGE = re.compile(r"(BILLS-\d+[a-z]+?\d+([a-z]+))(?:\.(?:htm|xml|pdf))?$")


def version_code(package_id: str | None) -> str | None:
    """'BILLS-119hr185ih' (or a link ending in it) -> 'IH': the version code Congress.gov's titles carry."""
    m = PACKAGE.search(str(package_id or ""))
    return m.group(2).upper() if m else None


def text_versions(text_json: dict) -> dict[str, str]:
    """{version code: date} for the text versions in Congress.gov's /bill/.../text answer ("" when it gives no date,
    as for some enrolled bills). Versions with no GovInfo bill package (a public law) are left out."""
    out = {}
    for v in text_json.get("textVersions") or []:
        for f in v.get("formats") or []:
            code = version_code(f.get("url"))
            if code:
                out[code] = max(out.get(code, ""), str(v.get("date") or "")[:10])
    return out
