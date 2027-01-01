"""Coming up: committee meetings scheduled in the next days and bills on the House floor schedule, fetched live,
re-checked right before a send, and rendered as one line each.

Which items are relevant (a topic screen, a tracker's bill list) and their one-line descriptions stay with each
pipeline; this module fetches, re-checks and renders. Moved from congress-ai-weekly (week.py, render.py) with no
change in behaviour: meeting_desc takes the pipeline's screen as `in_scope`, coming_up_block takes the description
as `summary`, and collect_upcoming is split into upcoming_meetings and floor_entries.
"""
from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

from . import congress, committees
from .checks import OFFICIAL_TITLE, adds_to, short_title
from .markdown import esc, link, truncate
from .text import TEXT

T = TEXT["upcoming"]          # every word below is in text.yaml (upcoming)
HEADING = T["heading"]        # "Coming up": each pipeline's email and full list use it as the section heading
EASTERN = ZoneInfo("America/New_York")


UPCOMING_DAYS = 10   # "Coming up": committee meetings scheduled after the send, up to this many days ahead


def meeting_item(m: dict, when: dt.datetime) -> dict:
    """A committee meeting as an item for screening (shared by the week's meetings and Coming up)."""
    related = [congress.bill_key(x.get("congress"), x.get("type"), x.get("number"))
               for x in ((m.get("relatedItems") or {}).get("bills") or []) if x.get("type")]
    wit = [" ".join(x for x in (w.get("name"), w.get("position"), w.get("organization")) if x)
           for w in m.get("witnesses") or []]
    docs = [d.get("description") or d.get("name") or "" for d in m.get("meetingDocuments") or []]
    return {"id": f"meeting-{str(m.get('chamber')).lower()}-{m.get('eventId')}", "kind": "meeting",
            "title": m.get("title") or "", "source": "\n".join([m.get("title") or ""] + wit + docs),
            "date": when.date().isoformat(), "type": m.get("type"), "status": m.get("meetingStatus"),
            "chamber": m.get("chamber"), "committees": [c.get("name") for c in m.get("committees") or []],
            "related_bills": related, "url": congress.meeting_url(m), "congress": m.get("congress"),
            "eventId": m.get("eventId")}



BILL_REF = re.compile(r"\b(H\.\s?R\.|S\.|H\.\s?Res\.|S\.\s?Res\.|H\.\s?J\.\s?Res\.|S\.\s?J\.\s?Res\.)\s?(\d+)")


NAME = r"[A-Z][A-Za-z.'’\-]+(?: [A-Z][A-Za-z.'’\-]+){1,3}"
# "Maria D' Avanzo, of New York, to be Inspector General, General Services Administration, Robert Steinau, of ...": a
# nominee's office runs to the next nominee ("<Name>, of", ", and <Name>,"), a "vice", a semicolon or the end. It
# used to stop at any ", Capitalized Capitalized", which cut "Inspector General, General Services Administration" to
# "Inspector General" (Senate Homeland Security, Nov 19, 2026).
NOMINEE = re.compile(rf"({NAME}), of (?:the )?[A-Z][A-Za-z ]+?, to be (?:an? |the )?(.+?)"
                     rf"(?=, (?:and )?{NAME}, of |, and {NAME}, |, (?:and )?(?:the )?nominations? |, vice |; |\.$|$)")
# "..., Michael Tierney, of Pennsylvania, to be an Assistant Secretary (Office of Accountability and Whistleblower
# Protection), and Maria Lopez, of Florida, to be Chairman of the Board of Veterans' Appeals, all of the Department of
# Veterans Affairs": the last office in a run of nominees ends with the department the run shares (group_offices)
# (anything after the department, like ", and a promotion list in the Coast Guard", is not an office: dropped)
GROUP_TAIL = re.compile(r", (?:and )?(both|all|each) of (?:the )?([^,;]+)(?:[,;].*)?$")
# what may stand between two nominees of one run: a comma, or a comma and "and"
NOMINEE_GAP = re.compile(r",? (?:and )?")
# "D' Avanzo" in Congress.gov's listing: a stray space after a surname's apostrophe
NAME_SPACE = re.compile(r"(?<![\w'’])([A-Z]['’]) (?=[A-Z][a-z])")


def fix_names(text: str) -> str:
    """'Maria D' Avanzo' -> 'Maria D'Avanzo'."""
    return NAME_SPACE.sub(r"\1", text or "")


def group_offices(title: str) -> list[tuple[re.Match, str]]:
    """Each NOMINEE match in title with its office, the department a run of nominees shares given to each of them.
    Congress.gov names it once, after the run's last office ("..., all of the Department of Veterans Affairs";
    "both" covers the last two). Shown alone, an office in the run lost its department ("Michael Tierney to be
    Assistant Secretary (Office of Accountability and Whistleblower Protection)", Senate Veterans' Affairs markup,
    Nov 18, 2026); now it is 'Assistant Secretary (Office of ...) at the Department of Veterans Affairs'. A run is
    nominees listed one after another with only a comma or "and" between them; an office that already names a
    department (outside its parentheses) is left as it is."""
    ms = list(NOMINEE.finditer(title))
    out = [[m, m.group(2)] for m in ms]
    for j, m in enumerate(ms):
        g = GROUP_TAIL.search(m.group(2))
        if not g:
            continue
        dept = g.group(2)
        first = j
        while first > 0 and NOMINEE_GAP.fullmatch(title[ms[first - 1].end():ms[first].start()]):
            first -= 1
        if g.group(1) == "both":
            first = max(first, j - 1)
        if first == j:
            continue                                    # a run of one: the title's own words are kept
        out[j][1] = m.group(2)[:g.start()]
        for k in range(first, j + 1):
            if not re.search(r"\bDepartment\b", re.sub(r"\([^)]*\)", "", out[k][1])):
                out[k][1] = T["office_department"].format(office=out[k][1], department=dept)
    return [(m, o) for m, o in out]


def meeting_kind(m: dict) -> str:
    t = str(m.get("type") or "").lower()
    title = (m.get("title") or "").lower()
    if "markup" in t or "business meeting" in t or title.startswith("business meeting") or "markup" in title:
        return T["kind_markup"]
    if "nomination" in title:
        return T["kind_nomination"]
    return T["kind_hearing"] if "hearing" in t else T["kind_meeting"]


NOMINATION = re.compile(r"(?i)\bnominations?\b")
# "Ashley Stow, of Texas," in a nomination title: where the nominee lives, which says nothing about the meeting
RESIDENCE = re.compile(r", of (?:the )?[A-Z][A-Za-z.' ]+?(?=,| and |$)")
# One nominee's office, e.g. "Assistant Secretary (Office of Accountability and Whistleblower Protection)". 120, not
# 90: "Director of the Cybersecurity and Infrastructure Security Agency, Department of Homeland Security" (2026-11-30).
OFFICE_MAX = 120
# A meeting title longer than this becomes the in-scope bills or nominees it lists (meeting_desc). It stays at 90 when
# TITLE_MAX went to 150 (2026-11-30): a long business meeting title is still a list of bills, and the rewrite is
# what keeps it readable.
REWRITE_OVER = 90


def without_residences(title: str) -> str:
    """'nominations of Ashley Stow, of Texas, and Andrew Woodson, of Virginia, both to be a Member of the Federal
    Election Commission' -> 'nominations of Ashley Stow and Andrew Woodson to be Members of the Federal Election
    Commission'. Cutting the long form at 90 characters lost the office ('... of Virginia, both…', 2026-11-30)."""
    t = RESIDENCE.sub("", title)
    t = re.sub(r", and ", " and ", t)
    t = re.sub(r", (?:both|each) to be (?:an? )?Member ", " to be Members ", t)
    t = re.sub(r", (?:both|each|all) to be ", " to be ", t)
    return t


def meeting_desc(m: dict, bills_by_label: dict | None = None, in_scope=None) -> str:
    """A short description. Titles up to REWRITE_OVER are kept. Longer ones (Senate business meetings and
    nomination hearings list every bill and nominee) become the in-scope bills or nominees they list:
    those whose own words match the pipeline's screen (in_scope(text) is truthy)."""
    title = fix_names(" ".join((m.get("title") or "").split()))
    title = title.strip(" “”\"").rstrip(".").strip(" “”\"")                           # titles quoted in the listing
    title = re.sub(r"(?i)^(oversight )?hearings? to examine (?:the )?",
                   lambda m: (T["oversight_hearing_on"] if m.group(1) else T["hearing_on"]), title)   # Senate listing style
    title = re.sub(r"(?i)^business meeting to consider ", T["markup_of"], title)
    if len(title) <= REWRITE_OVER:
        return title
    in_scope = in_scope or (lambda text: False)
    refs = list(BILL_REF.finditer(title))
    hits, screen_hits = [], []
    for i, r in enumerate(refs):
        seg = title[r.end(): refs[i + 1].start() if i + 1 < len(refs) else len(title)]
        if in_scope(seg):
            label = f"{re.sub(r'\s+', '', r.group(1))} {r.group(2)}"     # the form sources.bill_label writes
            screen_hits.append(label)
            if label in (bills_by_label or {}):          # a bill Claude kept this week; the description says what it is
                hits.append(label)
    if not hits:
        hits = screen_hits                               # none kept: the bills whose own words match the screen
    noms = [T["nominee"].format(name=n.group(1), office=truncate(office, OFFICE_MAX))
            for n, office in group_offices(title) if in_scope(n.group(0))]
    kind = meeting_kind(m)
    if hits or noms:
        what = hits + noms
        joined = what[0] if len(what) == 1 else ", ".join(what[:-1]) + T["and"] + what[-1]
        head = ("markup_including" if kind == T["kind_markup"] else "nomination_hearing_including" if noms and not hits
                else "including")
        return T[head].format(what=joined)
    if NOMINATION.search(title):
        return truncate(without_residences(title))
    return truncate(title)                               # whole up to TITLE_MAX, else cut at a break (markdown.truncate)


def meeting_link_text(m: dict) -> str:
    ch = m.get("chamber") or ""
    return f"{ch} {meeting_kind(m)}".strip()


def _meeting_key(title) -> str:
    """A hearing title for comparison: case, quote marks (Congress.gov gives the same title with straight quotes on
    one event and curly on its twin), punctuation and spacing don't count."""
    t = " ".join(str(title or "").split()).lower()
    return " ".join(re.sub(r"[^a-z0-9 ]+", "", t.replace("’", "").replace("‘", "").replace("'", "")).split())


_OFF = {"canceled", "cancelled", "postponed"}


def dedupe_joint(items: list[dict]) -> list[dict]:
    """A joint hearing is listed once per committee; keep one, naming it a joint hearing. Congress.gov also lists one
    hearing under two event ids, one of them canceled: the canceled twin is left out when a live one is there."""
    live = {(x.get("date"), _meeting_key(x.get("title"))) for x in items
            if x["kind"] == "meeting" and str(x.get("status") or "").lower() not in _OFF}
    seen, out = {}, []
    for x in items:
        if x["kind"] != "meeting":
            out.append(x)
            continue
        k = (x.get("date"), _meeting_key(x.get("title")))
        if str(x.get("status") or "").lower() in _OFF and k in live:
            continue
        if k in seen:
            seen[k]["joint"] = True
            continue
        seen[k] = x
        out.append(x)
    return out


def committee_short(name: str) -> tuple[str, bool]:
    """'House Oversight and Government Reform Subcommittee on X' -> ('House Oversight', True). Unknown names come
    back in full."""
    return committees.short(name)


# ---------------------------------------------------------------- a bill renamed on the floor

def title_key(t: str) -> str:
    """A title reduced for comparison: case, quote marks, punctuation, ", as amended", a leading "Senate amendment
    to", a trailing year ("of 2026") and a trailing "and for other purposes" don't count."""
    t = " ".join(str(t or "").split()).lower().replace("’", "'").replace("‘", "'")
    t = congress.AS_AMENDED.sub("", t)
    t = re.sub(r"^(?:senate|house)\s+amendments?\s+to\s+", "", t)
    t = re.sub(r"[,;]?\s*and for other purposes\.?$", "", t)
    t = re.sub(r"[^a-z0-9 ]+", "", t.replace("'", "")).strip()
    t = re.sub(r"\s+of\s+(?:19|20)\d\d$", "", t)
    return " ".join(t.split())


# words that say nothing about which bill it is
TITLE_STOP = {"a", "an", "the", "of", "to", "for", "and", "or", "in", "on", "at", "by", "with", "from", "as", "act", "acts",
              "bill", "resolution", "joint", "concurrent", "other", "purposes", "certain", "united", "states", "code",
              "amend", "amended", "amendment", "amendments", "senate", "house"}


def _stem(w: str) -> str:
    """'families' -> 'family', 'services' -> 'service', 'reauthorize'/'reauthorization' -> 'reauthoriz'."""
    for suf, rep in (("ization", "iz"), ("ies", "y"), ("ing", ""), ("ize", "iz"), ("es", "e"), ("s", "")):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)] + rep
    return w


def title_words(t: str) -> set[str]:
    """The distinctive words of a title, stemmed; years and roman numerals ("Act II", "TITLE II" in a bill's text) left out."""
    return {_stem(w) for w in title_key(t).split()
            if w not in TITLE_STOP and not re.fullmatch(r"(?:19|20)\d\d|[ivx]+", w)}


def renamed_on_floor(floor_title: str, titles: list[str]) -> bool:
    """True when the floor schedule names the bill by a title that matches none Congress.gov lists for it. The House
    sometimes uses an old bill as a vehicle for new text: the week of Nov 30, 2026 it scheduled "H.R. 185 Epstein
    Files Transparency Act II, as amended", a new text in place of McGovern's 2025 "Responsible Legislating Act",
    which is still the bill's only short title on Congress.gov. Its stored text is not what the House votes on, so it
    must not be described from it (or screened on it): the floor title is shown instead, with no description.

    A title matches when, after title_key, it is the same, or when half or more of the distinctive words of one are
    in the other (either way round). The schedule often words a title its own way: "Securing Community Upgrades for
    a Resilient Grid (SECURE Grid) Act" for the "SECURE Grid Act", "NEXUS for Families Act" for a bill Congress.gov
    lists only by its official title ("To require the Commissioner ... to link together applications of family
    members throughout the NEXUS application process"), "USCIRF Reauthorization Act of 2025" for "United States
    Commission on International Religious Freedom Reauthorization Act of 2026". Comparing title_key alone flagged 18 of
    the 334 bill entries on the 13 House schedules from May 11 to Nov 30, 2026; this flags two, H.R. 185 and H. Res. 1299
    ("21st Century ROAD to Housing Act", a rule whose Congress.gov title is "Providing for the concurrence by the
    House in the Senate amendment to H.R. 6644, with amendment"; shown by its floor title with no description)."""
    k = title_key(floor_title)
    if not k:
        return False
    fw = title_words(floor_title)
    for t in titles:
        if not t:
            continue
        if title_key(t) == k:
            return False
        tw = title_words(t)
        if fw and tw and (len(fw & tw) / len(fw) >= 0.5 or len(fw & tw) / len(tw) >= 0.5):
            return False
    return True


TEXT_HEAD = 8000   # characters of a bill's text where its titles are (official title, "may be cited as")


def text_lacks_floor_title(floor_title: str, text: str) -> bool:
    """True when fewer than half of the floor title's distinctive words (title_words) are in the opening of the bill's
    stored text. A second guard behind renamed_on_floor: once the House passes a renamed bill, Congress.gov adds the
    new title within a day, but the passed text can take days to reach GovInfo, so the newest stored text is still
    the old bill. H.R. 185's stored text (BILLS-119hr185ih, the Responsible Legislating Act) has one of the three
    ("files"). H.R. 5267's short title, "American Franchise Act", starts at character 4,121 of its reported text.
    Of the 334 bill entries on the House schedules from May 11 to Nov 30, 2026, checked against each bill's newest
    text as of Nov 30, only H.R. 185 is under half (H.R. 1744, "USCIRF Reauthorization Act", is at half). Empty text: False
    (nothing to compare; the item is screened on its floor text alone anyway)."""
    fw = title_words(floor_title)
    if not fw or not (text or "").strip():
        return False
    return len(fw & title_words(text[:TEXT_HEAD])) / len(fw) < 0.5


# ---------------------------------------------------------------- a bill renamed since its stored text

def _is_short(r: dict) -> bool:
    return "short" in r["type"].lower()


def _short_first(rows: list[dict]) -> str:
    """The bill's own short title among rows (Congress.gov lists the newest first), not one "for portions of this
    bill" (H.R. 1's Senate text lists only "FEHB Protection Act of 2025", one part's), else a part's, else the first
    title; "" if none."""
    for ok in (lambda r: _is_short(r) and "portions" not in r["type"].lower(), _is_short, lambda r: True):
        for r in rows:
            if ok(r):
                return r["title"]
    return ""


def renamed_since_text(rows: list[dict], versions: dict[str, str], package_id: str | None,
                       text: str | None = None) -> str | None:
    """The bill's current title when the stored text (package_id; text, its plain text, when at hand) is no longer the
    bill as Congress.gov now names it, else None. For a bill that moved, the counterpart of renamed_on_floor: the
    email must not describe it from that text.

    rows: congress.bill_title_rows; versions: congress.text_versions (version code -> date). Titles of a version
    Congress.gov lists after the stored one (a later date, no date, or no text yet: titles come a day or two after
    the action, text can take longer) are the new ones; titles of the stored version and of every version dated on or
    before it are the old ones. Renamed when none of the new titles matches an old one (renamed_on_floor's match:
    same title_key, or half the distinctive words) and, with text, the opening of the text names none of the new
    titles (text_names). Real cases, 2026: S. 1318 (Fallen Servicemembers Religious
    Heritage Restoration Act, ES) passed the House on Apr 29 as the "Foreign Intelligence Accountability Act" (EAH);
    S. 1383 (Veterans Accessibility Advisory Committee Act, ES) became the SAVE America Act (EAH, Feb 11); H.R. 5334
    (SEED Act) passed the Senate on Aug 7 as the "Lindsey O. Graham Sanctioning Russia and Iran Act of 2026" (EAS);
    H.R. 2347 (Survivor Justice Tax Prevention Act) on Nov 19 as the "Bipartisan American Affordability and Jobs
    Act of 2026" (EAS). A bill passed under its own title with more added for parts of it is not renamed: one new
    title matches (H.R. 3838, the House's 2026 defense authorization, passed with four more, among them the Coast
    Guard Authorization Act of 2025). With each 2026 text version held while only the next version's titles are
    listed (1,680 such steps in GovInfo's BILLSTATUS, Dec 1, 2026), this flags 12: the four above, H.R. 6719 (COP Act
    -> Stop Sextortion Act), H.R. 5631 (a geothermal ombudsman bill passed as the Geothermal Energy Advancement Act),
    and six whose introduced text had only an official title or another name for the same subject and got a short
    title when reported (H.R. 839, 1319, 1320, 5213, 6472, 9436): those lose their description only until the
    reported text is listed."""
    held = congress.version_code(package_id)
    if not held:
        return None
    held_date = versions.get(held, "")
    old = {held} | {c for c, d in versions.items() if d and held_date and d <= held_date}
    new = [r for r in rows if r["version"] and r["version"] not in old]
    base = [r["title"] for r in rows if r["version"] in old]
    if not new or not base:
        return None
    if not all(renamed_on_floor(r["title"], base) for r in new):
        return None
    if text is not None and any(text_names(r["title"], text) for r in new):
        return None
    return _short_first(new)


def text_names(title: str, text: str) -> bool:
    """True when the opening of the text (TEXT_HEAD characters) has the title as a phrase, compared by title_key
    ("may be cited as the ``Northeast Lobsterman Protection Act of 2026''"). A phrase, not text_lacks_floor_title's
    half of the words: S. 1383's Senate text (the Veterans Accessibility Advisory Committee Act) has "America" in
    its enacting clause, half of "SAVE America Act"."""
    k = title_key(title)
    return bool(k) and f" {k} " in f" {title_key(text[:TEXT_HEAD])} "


def _names_bill(r: dict) -> bool:
    return _is_short(r) and "portions" not in r["type"].lower()


def title_for_text(display: str, rows: list[dict], package_id: str | None) -> str:
    """The title to show for a bill described from package_id's text: the display title when it is one of that
    version's titles (renamed_on_floor's match), else that version's first short title. Congress.gov's display title
    can stay the old bill's long after a new text replaced it: S. 1383's is still "Veterans Accessibility Advisory
    Committee Act of 2025" (Dec 1, 2026), though its newest text (EAH, Feb 11, 2026) is the SAVE America Act; H.R.
    5334's stayed the SEED Act from the Senate's Aug 7 vote until Sep 19, after it became law. The display title is
    kept when the version lists no short title of its own, and when it is one of the bill's official titles ("An act
    to provide for reconciliation ...", H.R. 1, whose Senate text lists only a part's short title): it names no other
    bill. (Not checks.OFFICIAL_TITLE: "Supporting Early-childhood Educators' Deductions Act" starts like a
    resolution.) Of the 19,044 bills of the 119th Congress with dated text (GovInfo's BILLSTATUS, Dec 1, 2026), held
    at their newest text, this changes two titles: S. 1318 and S. 1383.
    A version that names only parts of the bill ("for portions of this bill") does not rename it: the display title stays,
    with the added Act named after it (with_carried). S. 4668, the Protect College Sports Act, went out as the "IGNITE HBCU
    Excellence Act", and H.R. 2290 under two names in two emails (Dec 23 and 30, 2026)."""
    held = congress.version_code(package_id)
    mine = [r for r in rows if held and r["version"] == held]
    if not display:
        return _short_first(mine)
    official = {title_key(r["title"]) for r in rows if "official" in r["type"].lower()}
    if title_key(display) in official or not any(_is_short(r) for r in mine):
        return display                                  # an official title ("An act to ...") describes the whole text
    if not any(_names_bill(r) for r in mine) or not renamed_on_floor(display, [r["title"] for r in mine]):
        return with_carried(display, rows, package_id)
    return _short_first(mine)


def carried_title(title: str, rows: list[dict], package_id: str | None) -> str | None:
    """An Act one chamber added to a bill that kept its own name, or None. H.R. 2290 is still the World War II Women's
    Memorial Location Act, and a House amendment (EAH) added the Pandemic and All-Hazards Preparedness and Response Act of
    2026. Found when an engrossed amendment (EAH, EAS) names only parts of the bill and none is ``title``; its first is
    given when the text the bill is described from (package_id) has it too."""
    held = congress.version_code(package_id)
    mine = {title_key(r["title"]) for r in rows if held and r["version"] == held}
    for v in ("EAH", "EAS"):
        added = [r for r in rows if r["version"] == v and _is_short(r)]
        if title and added and not any(_names_bill(r) for r in added) and title_key(added[0]["title"]) in mine \
                and renamed_on_floor(title, [r["title"] for r in added]):
            return added[0]["title"]
    return None


def with_carried(title: str, rows: list[dict], package_id: str | None) -> str:
    c = carried_title(title, rows, package_id)
    return T["carries"].format(title=title, act=c) if c else title


def carries(title: str | None) -> bool:
    """Whether a title is one with_carried wrote: the bill holds more than its name says."""
    return T["carries"].split("{title}")[1].split("{act}")[0] in str(title or "")


def floor_line_title(display: str, floor_title: str) -> str:
    """The title a floor bill's Coming up line shows when it was not renamed on the floor: the floor schedule's own
    title when it differs from Congress.gov's display title (title_key), else the display title. Congress.gov's
    display title can lag the bill: H.R. 5334's stayed "SEED Act" from the Senate's Aug 7 vote to Sep 19, though its
    text had changed. The schedule is the House's word for what it takes up that week. An official-style floor
    title ("To amend the Public Health Service Act ...", checks.OFFICIAL_TITLE) does not replace a display title: it
    is the long title, not a newer name. On the Nov 30, 2026 schedule (23 bills) every floor title matched its
    display title by title_key (GovInfo BILLSTATUS, Dec 1, 2026), so this changes no line there."""
    display = " ".join(str(display or "").split())
    floor_title = " ".join(str(floor_title or "").split())
    if not floor_title:
        return display
    if not display:
        return floor_title
    if title_key(floor_title) == title_key(display) or OFFICIAL_TITLE.match(floor_title):
        return display
    return floor_title


def coming_up_block(x: dict, summary: str, in_scope=None) -> list[str]:
    """One Coming up item; summary is its one-line description, dropped when it only restates the title."""
    if x["kind"] == "meeting":
        d = dt.date.fromisoformat(x["date"])
        com, sub = committee_short(x["committees"][0] if x.get("committees") else (x.get("chamber") or ""))
        note = ("joint_subcommittee" if x.get("joint") and sub else "joint" if x.get("joint")
                else "subcommittee" if sub else "")
        note = T[note].format(kind=meeting_kind(x)) if note else ""     # "joint hearing", "subcommittee markup"
        kind = meeting_kind(x).capitalize()
        desc = meeting_desc(x, None, in_scope)
        says_kind = desc.lower().startswith(("markup", "nomination", "hearing", "oversight hearing", "including"))
        what = desc if (says_kind or note) else f"{kind}: {desc}"
        line = (f"- {d:%a} {d:%b} {d.day} · {esc(com)}" + (f" ({note})" if note else "")
                + f" · {esc(what)} ({link(meeting_link_text(x), x['url'])})")
        if not adds_to(summary, desc):
            return [line]                               # the description only restated the title
    else:
        w = dt.date.fromisoformat(x["floor_week"])
        st = short_title(x)
        line = (f"- {T['floor_week'].format(date=f'{w:%b} {w.day}')} · {T['house_floor']} · "
                + (T["senate_changes"].format(bill=link(x['label'], x['url'])) if x.get("senate_changes")
                   else link(x['label'], x['url']))
                + (f" {esc(st)}" if st else ""))
        if x.get("shown_above") or x.get("renamed_on_floor"):
            return [line]                               # described higher in the email (due); or renamed on the floor
                                                        # (renamed_on_floor): its stored text is not what is voted on
        if st and not adds_to(summary, st):
            return [line]
    if not summary:
        return [line]                                   # no description: the line alone
    return [f"{line}  \n  {esc(summary)}"]



# ---------------------------------------------------------------- fetching and re-checking

def upcoming_meetings(ms: list[dict], as_of: dt.datetime, excluded: dict, days: int = UPCOMING_DAYS) -> list[dict]:
    """Committee meetings dated after as_of's day and within `days`, with status Scheduled, as meeting items
    (meeting_item), in the order given. Meetings in the window that are not Scheduled are counted in `excluded`."""
    out = []
    today = as_of.astimezone(EASTERN).date()
    for m in ms:
        try:
            when = dt.datetime.fromisoformat(str(m.get("date")).replace("Z", "+00:00")).astimezone(EASTERN)
        except ValueError:
            continue
        if not (today < when.date() <= today + dt.timedelta(days=days)):
            continue
        if str(m.get("meetingStatus") or "").lower() != "scheduled":
            excluded[T["excluded_not_scheduled"]] = excluded.get(T["excluded_not_scheduled"], 0) + 1
            continue
        out.append(meeting_item(m, when))
    return out


def floor_entries(as_of: dt.datetime, congress_no: int, errors: list, votes: dict | None = None,
                  get=None, actions_fn=None) -> list[dict]:
    """Bills on the House floor schedule for as_of's week and the next, as the schedule stood at as_of, each once:
    {key, floor_text, category, week, votes_checked}. A week that can't be read is noted in `errors` and skipped.
    The Senate has no machine-readable floor schedule. A bill the House already voted on or took up on the floor
    since its week's Monday (votes.check: the Clerk's roll calls and Congress.gov's actions) is left out, and what
    was found goes in `votes`; when the Clerk can't be read, the entries stay with votes_checked False (a failure
    printed to stderr, not put in `errors`, so it does not hold a send)."""
    today = as_of.astimezone(EASTERN).date()
    as_of_et = as_of.astimezone(EASTERN).replace(tzinfo=None)
    monday = today - dt.timedelta(days=today.weekday())
    seen, out = set(), []
    for wk_monday in (monday, monday + dt.timedelta(days=7)):
        try:
            floor = congress.house_floor_week(wk_monday, as_of_et, congress_no)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"house floor {wk_monday}: {exc}")
            continue
        for f in floor:
            if f["key"] in seen:
                continue
            seen.add(f["key"])
            out.append(f)
    from . import votes as _votes
    out, info = _votes.check(out, today, get, actions_fn)
    if votes is not None:
        votes.update(info)
    return out


def refresh(items: list[dict]) -> tuple[list[str], str]:
    """Right before a send: re-check each Coming up meeting's status on Congress.gov (no cache) and mark any that
    is no longer Scheduled, so it is dropped. Returns (what changed, when it was checked)."""
    changed = []
    stamp = dt.datetime.now(EASTERN).strftime("%Y-%m-%d %H:%M %Z")
    for x in items:
        if x["kind"] != "meeting":
            continue
        try:
            now = congress.meeting_detail_fresh(x)
        except Exception as exc:  # noqa: BLE001
            x["status"] = "unknown"
            changed.append(f"{x['id']}: could not re-check ({type(exc).__name__}); dropped")
            continue
        st = now.get("meetingStatus")
        if st != x.get("status"):
            changed.append(f"{x['id']}: {x.get('status')} -> {st}")
            x["status"] = st
    return changed, stamp


def due(items: list[dict], as_of: dt.datetime | None, shown: set | None = None) -> list[dict]:
    """Of items a pipeline already judged relevant: meetings still Scheduled and dated after as_of's day, and floor
    bills, sorted by date, a joint hearing once. A floor bill already shown higher in the email (shown: bill keys)
    stays, as a copy marked shown_above: its Coming up line gives the floor week without repeating the description.
    It used to be dropped, so nothing in the email said the bill was coming to the floor (S. 3296, the Nov 16
    workforce email's top item, was on the House schedule for the week of Nov 30)."""
    today = as_of.astimezone(EASTERN).date() if as_of else None
    out = []
    for x in items:
        if x["kind"] == "meeting":
            if str(x.get("status") or "").lower() != "scheduled":
                continue
            if today and dt.date.fromisoformat(x["date"]) <= today:
                continue
        elif shown and x.get("bill_key") in shown:
            x = {**x, "shown_above": True}
        out.append(x)
    return dedupe_joint(sorted(out, key=lambda x: (x.get("date") or x.get("floor_week") or "", x["id"])))


# ---------------------------------------------------------------- the record in the full list

def record_header(as_of: dt.datetime | None, rechecked: str | None) -> list[str]:
    stamp = as_of.astimezone(EASTERN).strftime("%Y-%m-%d %H:%M %Z") if as_of else T["record_unknown_time"]
    return ["", f"## {HEADING}", "",
            T["record_source"].format(stamp=stamp, rechecked=T["record_rechecked"].format(stamp=rechecked) if rechecked else ""),
            ""]


def record_line(x: dict, in_email: bool, tail: str = "", in_scope=None) -> str:
    """One Coming up item in the full list: date, link, status, whether the email showed it, then `tail`
    (the pipeline's own notes, already escaped)."""
    when = x.get("date") or T["record_week_of"].format(week=x.get("floor_week"))
    what = x.get("label") or meeting_desc(x, None, in_scope)
    if x.get("label") and x.get("senate_changes"):
        what = T["senate_changes"].format(bill=what)
    status = x.get("status") or T["record_floor_status"]
    shown = T["record_in_email"] if in_email else T["record_not_in_email"]
    return f"- {when} · {link(what, x['url'])} · {T['record_status'].format(status=esc(status))} · {shown} · " + tail
