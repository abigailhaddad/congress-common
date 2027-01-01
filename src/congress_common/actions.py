"""Congress.gov's action lines in plain English, plain code, no model. One translator for every Congress email.

plain(action, bill_type) gives (significance, line) or None:
- a short line with no closing period: "Passed the House by voice vote", "Approved by Senate Commerce, with changes",
  "Introduced and sent to House Transportation and Infrastructure" (lines() merges introduction and referral),
  "Reported by House Education and Workforce (H. Rept. 119-887)". Committees are named by their short names
  (committees.py), with the chamber.
- significance: 9 law, 8 the President, 7 sent to the President, 6 passage, 5 committee approval, 4 introduction or
  referral, 3 report or receipt, 2 hearing; 0 for steps that are procedure but say something (a cloture vote, a
  bill placed on the calendar, Senate debate), which lists of a bill's actions leave out but a lead may use;
- None for pure procedure (debate time, motions to reconsider, amendments filed, consideration notices: DROP) and
  for actions no rule covers; raw_line() gives an action as Congress.gov wrote it, minus Record cites, vote and
  calendar numbers, for a caller that shows such actions; dropped() says which never to show even that way (QUIET).

lines() picks at most MAX_LINES per bill (the most significant, shown in date order) and collapses duplicates:
Congress.gov lists one House passage up to three times. rank() is the ranking congress-ai-weekly uses to pick a
bill's action of the week.

Merged from tracker-weekly's actions.py (its rules and line style) and congress-ai-weekly's sentence translator
(its extra cases: bills passed with changes, resolutions agreed to, cloture, H. Rept. numbers).
"""
from __future__ import annotations

import re

from . import committees
from .text import TEXT, head

T = TEXT["actions"]           # every phrase below is in text.yaml (actions)
MAX_LINES = 2

CR_CITE = re.compile(r"\s*\((?:[^()]*\bCR\s+[HSDE]\d[^()]*)\)")      # "(consideration: CR H6270-6273)"

# Procedure: dropped (checked after the rules that need these words, before the rest).
DROP = re.compile(
    r"motion to reconsider|^DEBATE\b|placed on (?:the )?.*calendar|calendar no\.|considered under suspension"
    r"|moved to suspend the rules|^on motion to suspend the rules|^considered as unfinished business"
    r"|^the house proceeded|^rule (?:h\. ?res|provides)|^rules committee resolution|^pursuant to the provisions"
    r"|^mr\. \w+ (?:moved|asked)|^ms\. \w+ (?:moved|asked)|^the speaker|^the chair|^measure laid before senate"
    r"|^cloture|^motion to proceed|^unanimous consent agreement|^star print|^held at the desk|^message on (?:senate|house) action"
    r"|^amendment|^s\.?amdt|^h\.?amdt|\bamendment (?:sa|no\.)\s*\d|^committee consideration and mark-?up session held"
    r"|^subcommittee consideration|^forwarded by subcommittee|^referred to the subcommittee|^sponsor introductory remarks"
    r"|^submitted in the (?:house|senate)"
    r"|^motion by senator .* fell|^motion by senator .* to reconsider|^motion to (?:table|commit) .*(?:fell|withdrawn)|^subcommittee on .* discharged"
    r"|^(?:mr|ms|mrs)\.\s", re.I)

# Never shown at all, not even as Congress.gov wrote it (dropped()): bookkeeping that follows a real action
QUIET = re.compile(r"^(?:Message on (?:Senate|House) action sent|Held at the desk|Motion to reconsider laid on the table|"
                   r"Motion by Senator .* fell|Motion by Senator .* to reconsider|Motion to (?:table|commit) .*(?:fell|withdrawn)|"
                   r"Subcommittee on .* Discharged|Mr\.|Ms\.|Mrs\.|DEBATE -|Considered under suspension|Committee Consideration "
                   r"and Mark-up Session Held|Measure laid before Senate|POSTPONED PROCEEDINGS -|At the conclusion of debate,.*\bpostponed\b)", re.I)

# (rank, pattern): which of a bill's actions is its action of the week (congress-ai-weekly)
RANKS = [
    (100, re.compile(r"Became Public Law", re.I)),
    (95, re.compile(r"Signed by President", re.I)),
    # a bill voted down: below passage, above everything before the vote. With no rank of its own, H.R. 11244's Dec 16,
    # 2026 defeat (205-216) was left out of three emails that said only that its floor debate had been set
    (89, re.compile(r"^Failed of passage/not agreed to in ", re.I)),
    (92, re.compile(r"Presented to President|Cleared for White House", re.I)),
    (90, re.compile(r"^(?:Passed|On passage Passed)|Passed (?:the )?(?:House|Senate)|Passed/agreed to in|"
                    r"Resolution agreed to in|On motion to suspend the rules and pass the bill.*Agreed to", re.I)),
    # one chamber accepting the other's changes clears the bill (H.R. 2347, Dec 1, 2026: "On motion that the House
    # agree to the Senate amendment Agreed to by the Yeas and Nays: 249 - 176"); ranked like passage, not as nothing
    (90, re.compile(r"\bagree to the (?:Senate|House) amendment(?! with)[^.]*\bAgreed to|"
                    r"\bconcurred in the (?:House|Senate) amendment(?! with an amendment)", re.I)),
    # the same, without a roll call: "Senate agreed to the House amendments to Senate amendments 1 and 3 to H.R. 2290 by
    # Voice Vote" (Dec 20, 2026) cleared the bill, so it outranks the passage it follows (H.R. 6703, Dec 15-17, 2026); "House agreed to Senate amendments with amendments" sends it back
    (91, re.compile(r"\b(?:House|Senate) agreed to (?:the )?(?:House|Senate) amendments?\b(?! with\b)", re.I)),
    (85, re.compile(r"\b(?:House|Senate) agreed to (?:the )?(?:House|Senate) amendments? with\b", re.I)),
    (72, re.compile(r"Reported (?:by|with|without|to|\(Amended\))|Ordered to be Reported|ordered to be reported", re.I)),
    (68, re.compile(r"Mark-?up Session Held", re.I)),
    (58, re.compile(r"^Cloture .*invoked|^Motion to proceed .*agreed to", re.I)),
    (50, re.compile(r"Considered by Senate|Considered under suspension|DEBATE|Motion to proceed", re.I)),
    (40, re.compile(r"Placed on (?:the )?(?:Union|House|Senate Legislative) Calendar", re.I)),
    (20, re.compile(r"Received in the|Referred to|Introduced in", re.I)),
]


def rank(text: str) -> int:
    return next((r for r, p in RANKS if p.search(text or "")), 10)


def _chamber(a: dict, bill_type: str) -> str:
    t = a.get("text") or ""
    code = (a.get("committee_code") or "")[:1]
    if code in ("h", "s") and re.search(r"ordered to be reported|reported|referred|hearings? held", t, re.I):
        return {"h": "House", "s": "Senate"}[code]
    if re.search(r"\bHouse Committee\b|\bin House\b|\bthe House\b|H\. Rept\.", t):
        return "House"
    if re.search(r"\bSenate\b|Read twice", t) or re.match(r"Committee on ", t):
        return "Senate"
    src = str(a.get("source") or "")
    if src in ("House", "Senate"):
        return src
    return "Senate" if str(bill_type).lower().startswith("s") else "House"


def _committee(a: dict, chamber: str) -> str:
    """'Senate Commerce' from the action's committees (or committee) field or its text; '' if none named."""
    cs = list(a.get("committees") or ([a["committee"]] if a.get("committee") else []))
    more = len(cs) > 1
    if cs:
        name = cs[0]
    else:
        m = re.search(r"Committee on ([^.;]+?)(?:[.;]|, and in addition|$)", a.get("text") or "")
        name = m.group(1).strip() if m else ""
    name = re.sub(r"\s+Committee$", "", str(name or "")).strip()
    if not name:
        return ""
    full = name if re.match(r"(House|Senate|Joint) ", name) else f"{chamber} {name}"
    return committees.short(full)[0] + (T["other_committees"] if more else "")


def _vote(t: str) -> str:
    if re.search(r"voice vote", t, re.I):
        return T["voice_vote"]
    if re.search(r"unanimous consent|without objection", t, re.I):
        return T["unanimous_consent"]
    m = re.search(r"(?:Yeas and Nays|Yea-Nay Vote|recorded vote)[^0-9]*(?:\(2/3 required\):?\s*)?(\d+)\s*-\s*(\d+)", t, re.I)
    if m:
        return T["roll_call"].format(yeas=m.group(1), nays=m.group(2))
    return ""


def _clean(t: str) -> str:
    return CR_CITE.sub("", " ".join(str(t or "").split())).strip()


def plain(a: dict, bill_type: str = "") -> tuple[int, str] | None:
    """(significance, plain line) for one raw action, or None when it is procedure or no rule covers it."""
    t = _clean(a.get("text"))
    if not t:
        return None
    if m := re.match(r"Rules Committee Resolution (H\. ?Res\. ?\d+) Reported to House", t, re.I):
        return 4, T["rule_reported"].format(resolution=m.group(1))
    if m := re.match(r"Became (Public|Private) Law No:\s*([\d\-]+)", t, re.I):
        return 9, T["became_law"].format(kind=m.group(1).title(), number=m.group(2))
    prefixed = re.match(r"Passed/agreed to in (House|Senate):\s*", t, re.I)
    body = t[prefixed.end():] if prefixed else t
    if m := re.match(r"(?:Resolution|Concurrent resolution|Joint resolution|Simple resolution) agreed to in (House|Senate)",
                     body, re.I):
        return 6, T["agreed_to"].format(chamber=m.group(1).title(), vote=_vote(body))
    if re.match(r"On passage Passed", body, re.I) or (
            re.match(r"On motion to suspend the rules and pass the (?:bill|resolution)", body, re.I)
            and re.search(r"Agreed to", body)):
        return 6, T["passed_house"].format(vote=_vote(body))
    if m := re.match(r"Passed (House|Senate)\b", body, re.I):
        changes = T["with_changes"] if re.search(r"\bwith (?:an )?amendments?\b", body, re.I) else ""
        return 6, T["passed"].format(chamber=m.group(1).title(), changes=changes, vote=_vote(body))
    if prefixed:
        return 6, T["passed"].format(chamber=prefixed.group(1).title(), changes="", vote=_vote(body))
    # procedure that still says something: kept apart (significance 0)
    # "not invoked" first: the invoked rule's [^.]* also matches "... not invoked", and H.R. 2913's failed 45-50 vote
    # (Dec 9, 2026) read "Senate voted 45-50 to end debate" in the nuclear email
    if re.match(r"Cloture on the (?:measure|bill|motion to proceed\S*)[^.]* not invoked in Senate", t, re.I):
        v = re.search(r"(\d+)\s*-\s*(\d+)", t)
        return 0, T["cloture_failed_vote"].format(yeas=v.group(1), nays=v.group(2)) if v else T["cloture_failed"]
    if m := re.match(r"Cloture on the (?:measure|bill|motion to proceed\S*)[^.]* invoked in Senate", t, re.I):
        v = re.search(r"(\d+)\s*-\s*(\d+)", t)
        return 0, T["cloture_vote"].format(yeas=v.group(1), nays=v.group(2)) if v else T["cloture"]
    if re.match(r"Placed on (?:the )?(?:Union|House|Senate Legislative) Calendar", t, re.I):
        return 0, T["calendar"]
    if re.match(r"Considered by Senate", t):
        return 0, T["debated"]
    if re.match(r"Motion to proceed to consideration of measure made in Senate", t):
        return 0, T["motion_to_proceed"]
    # "Message on Senate action sent to the House": the formal notice of the other chamber's vote, often the week after
    # it. As the week's only action it was dropped, and H.R. 2347 sat under "Bills that moved" with no line (Nov 24,
    # 2026). Significance 0: lists of a bill's actions leave it out when anything else happened.
    if m := re.match(r"Message on (Senate|House) action sent to the (House|Senate)", t, re.I):
        return 0, T["message_sent"].format(chamber=m.group(1).title(), other=m.group(2).title())
    if DROP.search(t):
        return None
    if re.match(r"Signed by President", t, re.I):
        return 8, T["signed"]
    if re.match(r"Vetoed by President", t, re.I):
        return 8, T["vetoed"]
    if re.match(r"Presented to President", t, re.I):
        return 7, T["presented"]
    if m := re.match(r"Failed of passage/not agreed to in (House|Senate)", t, re.I):
        return 6, T["failed"].format(chamber=m.group(1).title(), vote=_vote(t))
    if re.search(r"conference report agreed to", t, re.I) or re.search(r"agreed to conference report", t, re.I):
        return 6, T["conference"].format(chamber=_chamber(a, bill_type))
    if re.search(r"\bagree to the Senate amendment", t, re.I) and not re.search(r"disagree", t, re.I) and re.search(r"agreed to", t[t.lower().rfind("amendment"):], re.I):
        return 6, T["house_concurs"] + _vote(t)
    if re.search(r"concurred in the House amendment", t, re.I) and not re.search(r"with an amendment", t, re.I):
        return 6, T["senate_concurs"] + _vote(t)
    # one chamber taking up the other's changes: "Resolving differences -- House actions: House agreed to Senate amendments
    # with amendments pursuant to H. Res. 1697" went out as Congress.gov wrote it (workforce, Dec 14 week, 2026)
    if m := re.match(r"(?:Resolving differences -- (?:House|Senate) actions: )?(House|Senate) agreed to (?:the )?"
                     r"(House|Senate) amendments?\b( with\b)?", t, re.I):
        line = T["concurs_changes"] if m.group(3) else T["concurs"]
        return 6, line.format(chamber=m.group(1).title(), other=m.group(2).title()) + _vote(t)
    ch = _chamber(a, bill_type)
    if re.search(r"ordered to be reported", t, re.I):
        changes = T["approved_changes"] if re.search(r"\bwith (?:an )?amendments?\b", t, re.I) else ""   # not "without amendment"
        c = _committee(a, ch)
        return 5, T["approved_by"].format(committee=c, changes=changes) if c else T["approved"].format(changes=changes)
    if re.search(r"^Reported (?:by|to|with|without|favorably|\(Amended\))|\bReported by (?:Senator|Mr\.|Ms\.)", t, re.I) \
            or re.search(r"\. Reported by\b|Reported (?:\(Amended\) )?by the Committee on", t):
        rep = re.search(r"H\. Rept\. ([\d-]+)", t)
        c = _committee(a, ch)
        report = T["report_number"].format(number=rep.group(1)) if rep else ""
        return 3, T["reported_by"].format(committee=c, report=report) if c else T["reported"].format(chamber=ch, report=report)
    if re.match(r"Introduced in (House|Senate)", t, re.I):
        return 4, T["introduced"].format(chamber=ch)
    if re.search(r"\b(?:re)?referred to (?:the )?(?:House |Senate )?Committees? on|Read twice and referred", t, re.I):
        c = _committee(a, ch)
        return 4, T["sent_to"].format(committee=c) if c else T["sent"].format(chamber=ch)
    if m := re.match(r"Received in the (House|Senate)", t, re.I):
        return 3, T["received"].format(chamber=m.group(1).title())
    if re.search(r"hearings? held", t, re.I):
        c = _committee(a, ch)
        return 2, T["hearing_in"].format(committee=c) if c else T["hearing"]
    return None


def dropped(a: dict) -> bool:
    """Bookkeeping never shown, not even through raw_line (QUIET)."""
    t = " ".join(str(a.get("text") or "").split())
    t = re.sub(r"^Passed/agreed to in (House|Senate): ", "", t)
    return not t or bool(QUIET.search(t))


def raw_line(a: dict) -> str:
    """An action no rule covers, as Congress.gov wrote it, minus Record cites, vote and calendar numbers."""
    t = " ".join(str(a.get("text") or "").split())
    t = re.sub(r"\s*\((?:consideration|text|text of measure as reported)[^)]*\)", "", t)
    t = CR_CITE.sub("", t)
    t = re.sub(r"\s*Record Vote Number: \d+\.?", "", t)
    t = re.sub(r"\s*Calendar No\. \d+\.?", "", t)
    t = re.sub(r" with an amendment in the nature of a substitute", T["with_changes"], t)
    t = re.sub(r" in the nature of a substitute", "", t)
    return t.strip().rstrip(".")


def lines(actions: list[dict], bill_type: str = "") -> list[tuple[str, str]]:
    """[(date, plain line)] for one bill's actions, deduplicated, at most MAX_LINES, in date order. A bill whose
    actions are all procedure gets one line: its latest action. When every one of them is bookkeeping (QUIET) there is
    nothing to say, and no line: S. 4784's only action in the week of Dec 14, 2026 was a motion to reconsider a failed
    vote, and it went out word for word."""
    seen, out = set(), []                     # (significance, date, line)
    for a in sorted(actions, key=lambda a: (a.get("date") or "", a.get("text") or "")):
        p = plain(a, bill_type)
        if p is None or p[0] < 1:
            continue
        d = str(a.get("date") or "")[:10]
        if (d, p[1]) not in seen:
            seen.add((d, p[1]))
            out.append((p[0], d, p[1]))
    # Introduced and sent to committee on the same day: one line. Lines are told apart by the words they start with.
    introduced, sent = head(T["introduced"]), head(T["sent_to"])
    intro = {d: x for s, d, x in out if x.startswith(introduced)}
    merged = []
    for s, d, x in out:
        if x.startswith(introduced) and any(y.startswith(sent) and dd == d for _, dd, y in out):
            continue
        if x.startswith(sent) and d in intro:
            x = T["introduced_and_sent"].format(rest=x[len(sent):])
        merged.append((s, d, x))
    # Committee approval and its report: the approval is the news.
    approved = (head(T["approved_by"]), head(T["approved"]))
    if any(x.startswith(approved) for _, _, x in merged):
        merged = [m for m in merged if not m[2].startswith((head(T["reported_by"]), head(T["reported"])))]
    if not merged:
        if not actions:
            return []
        # the latest action that is not bookkeeping (QUIET): H.R. 2913's motion to reconsider (Dec 9, 2026) sorted after
        # the failed cloture vote it follows and was shown as Congress.gov wrote it
        shown = [a for a in actions if not dropped(a)] or [a for a in actions if plain(a, bill_type)]
        if not shown:
            return []
        last = max(shown, key=lambda a: (a.get("date") or "", a.get("text") or ""))
        p = plain(last, bill_type)
        t = p[1] if p else raw_line(last)
        return [(str(last.get("date") or "")[:10], t)] if t else []
    top = sorted(merged, key=lambda m: (m[0], m[1]), reverse=True)[:MAX_LINES]
    return [(d, x) for _, d, x in sorted(top, key=lambda m: (m[1], -m[0]))]
