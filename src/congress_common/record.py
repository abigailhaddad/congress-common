"""The Congressional Record from GovInfo: which days have a Record, every section (granule) of a day with its text and
the members GovInfo lists, which sections are boilerplate, who is speaking at a point in a section, and keyword hits
that survive the Record's line breaks.

Copied from congress-ai-weekly's sources.py (record_days, record_day, speaker_at, fill_member) and week.py (the
boilerplate titles), so tracker-weekly can read the Record the same way. speaker_at is now the one copy, used by
congress-ai-weekly too (it keeps its own record_days/record_day). Additions: the day listing pages through GovInfo's results and keeps each issue's
number, so a missing Record day shows as a gap in the numbers (missing_issues).

Needs an api.data.gov key (CONGRESS_API_KEY, or GOVINFO_API_KEY): see http.py.
"""
from __future__ import annotations

import datetime as dt
import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from urllib.parse import unquote

from . import http
from .congress import API

GOVINFO = "https://api.govinfo.gov"
NS = {"m": "http://www.loc.gov/mods/v3"}
ISSUE = re.compile(r"\bIssue (\d+)\b")

# Sections that only list bills or cosponsors (the bills themselves come from Congress.gov), or are page front
# matter, and the Daily Digest (it summarizes the day). As congress-ai-weekly's week.py.
SKIP_TITLES = {"PUBLIC BILLS AND RESOLUTIONS", "ADDITIONAL COSPONSORS", "ADDITIONAL SPONSORS",
               "HOUSE OF REPRESENTATIVES", "SENATE", "DAILY DIGEST", "CONGRESSIONAL RECORD"}
SKIP_CLASSES = {"DIGEST"}


def strip_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return html.unescape(s)


def issues(start: dt.date, end: dt.date) -> list[dict]:
    """Daily Record packages GovInfo lists as issued start..end (inclusive), oldest first:
    {"date", "issue" (the Record's issue number, or None), "package_id", "last_modified"}.

    GovInfo's /published/{start}/{end} leaves out packages issued on the end date (2026-12-01: /published/2026-11-27/
    2026-11-27 lists nothing, 2026-11-27/2026-11-28 lists CREC-2026-11-27), so the request runs to the day after end
    and dateIssued is checked here. Raises if the packages received fall short of the count GovInfo reports (a
    truncated listing would otherwise look like days with no Record)."""
    out, mark, count, received = [], "*", None, 0
    while mark:
        d = http.get(f"{GOVINFO}/published/{start}/{end + dt.timedelta(days=1)}",
                     {"collection": "CREC", "pageSize": 100, "offsetMark": mark}, key="govinfo")
        if count is None:
            count = d.get("count")
        received += len(d.get("packages") or [])
        for p in d.get("packages") or []:
            if re.fullmatch(r"CREC-\d{4}-\d{2}-\d{2}", p.get("packageId") or "") \
                    and start <= dt.date.fromisoformat(p["dateIssued"][:10]) <= end:
                m = ISSUE.search(p.get("title") or "")
                out.append({"date": dt.date.fromisoformat(p["dateIssued"][:10]),
                            "issue": int(m.group(1)) if m else None,
                            "package_id": p["packageId"], "last_modified": p.get("lastModified")})
        nxt = d.get("nextPage")
        m = re.search(r"offsetMark=([^&]+)", nxt or "")
        mark = unquote(m.group(1)) if m else None
    if not isinstance(count, int) or received < count:
        raise RuntimeError(f"GovInfo CREC published {start}..{end}: received {received} packages, "
                           f"GovInfo reports {count}")
    return sorted(out, key=lambda x: x["date"])


def days(start: dt.date, end: dt.date) -> list[dt.date]:
    """Dates between start and end that have a daily Congressional Record package on GovInfo."""
    return sorted({x["date"] for x in issues(start, end)})


def missing_issues(listed: list[dict]) -> list[int]:
    """Issue numbers missing between the lowest and highest listed: Record days not (yet) on GovInfo. Issue numbers
    run on without a break through a session, one per day either chamber meets (checked Aug-Nov 2026)."""
    nums = sorted({x["issue"] for x in listed if x.get("issue") is not None})
    return [n for n in range(nums[0], nums[-1] + 1) if n not in set(nums)] if nums else []


def day(d: dt.date) -> list[dict]:
    """Every section of the day's Record: {granule_id, date, title, members, granule_class, cite, text, url}.
    members are those GovInfo's MODS lists ({bioguide, party, state, chamber, role, parsed, name}). [] when the day
    has no Record. The package zip never changes once issued, so it is cached (http.CACHE)."""
    pkg = f"CREC-{d}"
    try:
        raw = http.get(f"{GOVINFO}/packages/{pkg}/zip", key="govinfo", cache=True, binary=True, timeout=600)
    except http.NotFound:
        return []
    return parse_zip(raw, d)


def parse_zip(raw: bytes, d: dt.date) -> list[dict]:
    pkg = f"CREC-{d}"
    z = zipfile.ZipFile(io.BytesIO(raw))
    mods = ET.fromstring(z.read(f"{pkg}/mods.xml"))
    meta = {}
    for ri in mods.iter("{http://www.loc.gov/mods/v3}relatedItem"):
        gid = (ri.get("ID") or "").removeprefix("id-")
        if not gid.startswith(pkg):
            continue
        ext = ri.find("m:extension", NS)
        members = []
        if ext is not None:
            for cm in ext.findall("m:congMember", NS):
                names = {n.get("type"): (n.text or "").strip() for n in cm.findall("m:name", NS)}
                members.append({"bioguide": cm.get("bioGuideId"), "party": cm.get("party"), "state": cm.get("state"),
                                "chamber": cm.get("chamber"), "role": cm.get("role"),
                                "parsed": names.get("parsed"), "name": names.get("authority-fnf")})
        title = ri.find("m:titleInfo/m:title", NS)
        gclass = ext.find("m:granuleClass", NS) if ext is not None else None
        cite = ri.find("m:identifier[@type='congressional record citation']", NS)
        meta[gid] = {"title": title.text if title is not None else "", "members": members,
                     "granule_class": gclass.text if gclass is not None else "",
                     "cite": cite.text if cite is not None else ""}
    out = []
    for name in sorted(z.namelist()):
        m = re.match(rf"{pkg}/html/({pkg}-.+)\.htm$", name)
        if not m:
            continue
        gid = m.group(1)
        out.append({"granule_id": gid, "date": str(d),
                    **meta.get(gid, {"title": "", "members": [], "granule_class": "", "cite": ""}),
                    "text": strip_html(z.read(name).decode("utf-8", errors="replace")),
                    "url": f"https://www.govinfo.gov/app/details/{pkg}/{gid}"})
    return out


def skip_reason(g: dict) -> str | None:
    """Why a section is boilerplate (bill and cosponsor lists, front matter, the Daily Digest), or None."""
    t = (g.get("title") or "").strip().upper()
    if "-PgD" in g["granule_id"] or t.startswith("DAILY DIGEST") or g.get("granule_class") in SKIP_CLASSES:
        return "Daily Digest"
    if "FrontMatter" in g["granule_id"]:
        return "front matter"
    if t in SKIP_TITLES:
        return t.lower()
    return None


def loosen(pattern: str) -> str:
    """A pattern written with single spaces, made to match across the Record's line breaks and double spaces."""
    def sub(m: re.Match) -> str:
        return {"?": r"\s*", "*": r"\s*", "+": r"\s+"}.get(m.group(1), r"\s+" + m.group(1))
    return re.sub(r"(?<!\\) ([?*+]?)", sub, pattern)


def hits(text: str, patterns: list[re.Pattern]) -> list[tuple[int, int, str]]:
    """(start, end, matched text) for every match of any pattern, in order."""
    out = [(m.start(), m.end(), m.group(0)) for p in patterns for m in p.finditer(text)]
    return sorted(out)


# Surnames are in capitals, but a short mixed-case prefix stays: McCLAIN DELANEY, DeLAURO, LaHOOD, DesJARLAIS
_SURNAME = r"(?:[A-Z][a-z]{0,2})?[A-Z][A-Z'\-]*"
SPEAKER = re.compile(rf"(?m)^  (Mr|Ms|Mrs|Miss)\. ({_SURNAME}(?: {_SURNAME})*)(?: of ([A-Z][a-zA-Z ]+?))?\. ")
# a member named anywhere in the text ("By Mr. RISCH"), not only at the start of remarks
MEMBER_NAME = re.compile(rf"\b(?:Mr|Ms|Mrs|Miss)\. ({_SURNAME}(?: {_SURNAME})*(?: of [A-Z][a-zA-Z ]+?)?)(?=[.,:;)\s])")
BREAK = re.compile(r"(?m)^\s*_{5,}\s*$|^\s*SA \d+\. ")
# The chair speaking ends a member's remarks: "  The PRESIDING OFFICER. The clerk will report the bill by title."
CHAIR = re.compile(r"(?m)^  The (?:PRESIDING|SPEAKER|ACTING|Acting|CHAIR)")


def speaker_at(granule: dict, pos: int) -> tuple[dict | None, bool]:
    """The member whose remarks contain position pos, and whether the text there is indented as
    material printed in the Record (letters, articles, bill text) rather than spoken.

    The one copy, with every guard (2026-12-05: congress-ai-weekly's copy lacked the chair check, this module's lacked
    the other two):
    - Only the nearest speaker marker before pos counts, and only if no section break and no line of the chair
      ("The PRESIDING OFFICER.", "The SPEAKER pro tempore.") lies between, and exactly one member GovInfo lists for
      the granule has that parsed name. Otherwise (None, ...). Without the chair check, "The bill (S. 3923), as
      amended, was ordered to be engrossed" after the chair's "The clerk will report the bill" counted as the
      senator's remarks (Record of November 10, 2026).
    - With no marker before pos (a section continued from an earlier one): the section's one listed speaking member,
      if no break or chair line comes first and the text names no other member (Nov 18, 2026: "Executive Reports of
      Committees" lists Sen. Cruz as its only speaker but holds reports "By Mr. RISCH", "By Mr. CASSIDY").
    - Several speaking members listed and the text before the first marker goes on from the section before, whose
      speaker is listed here too: granule["previous_speaker"] (set by the caller's link_continuations), for that
      text only."""
    text = granule["text"]
    marks = [m for m in SPEAKER.finditer(text, 0, pos)]
    if not marks:
        speaking = {m["bioguide"]: m for m in granule.get("members") or [] if m.get("role") == "SPEAKING"}
        if BREAK.search(text, 0, pos) or CHAIR.search(text, 0, pos):
            return None, False
        prev = (granule.get("previous_speaker") or {}).get("bioguide")
        if len(speaking) != 1 and prev in speaking and not MEMBER_NAME.search(text, 0, pos):
            return speaking[prev], _indented(text, pos)
        if len(speaking) != 1:
            return None, False
        found = list(speaking.values())
        own = (found[0].get("parsed") or "").split(". ", 1)[-1]
        if any(n != own for n in MEMBER_NAME.findall(text)):
            return None, False
    else:
        mk = marks[-1]
        if BREAK.search(text, mk.end(), pos) or CHAIR.search(text, mk.end(), pos):
            return None, False
        parsed = f"{mk.group(1)}. {mk.group(2)}" + (f" of {mk.group(3)}" if mk.group(3) else "")
        found = [m for m in granule.get("members") or [] if (m.get("parsed") or "") == parsed]
        if len({m["bioguide"] for m in found}) != 1:
            return None, False
    return found[0], _indented(text, pos)


def _indented(text: str, pos: int) -> bool:
    """The line holding pos is indented as material printed in the Record (letters, articles, bill text)."""
    line_start = text.rfind("\n", 0, pos) + 1
    line_end = text.find("\n", pos)
    line = text[line_start:line_end if line_end >= 0 else len(text)]
    return len(line) - len(line.lstrip(" ")) >= 5


STATE_CODES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
               "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
               "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
               "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
               "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
               "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
               "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
               "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
               "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
               "Wisconsin": "WI", "Wyoming": "WY", "District of Columbia": "DC", "Puerto Rico": "PR", "Guam": "GU",
               "American Samoa": "AS", "Virgin Islands": "VI", "Northern Mariana Islands": "MP"}
_current_members: list[dict] | None = None


def current_members() -> list[dict]:
    """Every current member on Congress.gov: {surname, name, party, state, chamber ('H'/'S'), bioguide}."""
    global _current_members
    if _current_members is None:
        out, offset = [], 0
        while True:
            d = http.get(f"{API}/member", {"currentMember": "true", "limit": 250, "offset": offset, "format": "json"},
                         key="congress", cache=True)
            ms = d.get("members") or []
            for m in ms:
                terms = (m.get("terms") or {}).get("item") or []
                ch = str((terms[-1] if terms else {}).get("chamber") or "")
                surname, _, first = str(m.get("name") or "").partition(",")
                party = str(m.get("partyName") or "")
                out.append({"surname": surname.strip(), "name": f"{first.strip()} {surname.strip()}".strip(),
                            "party": {"Democratic": "D", "Republican": "R", "Independent": "I"}.get(party, party[:1]),
                            "state": STATE_CODES.get(m.get("state"), m.get("state")),
                            "chamber": "S" if ch == "Senate" else "H", "bioguide": m.get("bioguideId")})
            if len(ms) < 250:
                break
            offset += 250
        _current_members = out
    return _current_members


def fill_member(m: dict, members: list[dict] | None = None) -> dict:
    """GovInfo sometimes lists a speaking member with only the parsed name ("Mrs. McCLAIN DELANEY", no bioguide,
    party or state). Fill those from Congress.gov's current members: the one member of that chamber with that
    surname (and that state, for "Mr. SMITH of Texas"). Unchanged if it isn't exactly one."""
    if m.get("name") and m.get("party") and m.get("state"):
        return m
    p = re.match(r"(?:Mr|Ms|Mrs|Miss)\. (.+?)(?: of ([A-Z][a-zA-Z ]+))?$", m.get("parsed") or "")
    if not p:
        return m
    surname, state = p.group(1).upper(), STATE_CODES.get(p.group(2) or "", None)
    hits_ = [x for x in (members if members is not None else current_members())
             if x["surname"].upper() == surname and x["chamber"] == (m.get("chamber") or x["chamber"])
             and (state is None or x["state"] == state)]
    if len(hits_) != 1:
        return m
    return {**m, **{k: hits_[0][k] for k in ("name", "party", "state", "bioguide")}}
