"""Congress.gov action text as plain-English sentences ("Passed the Senate by unanimous consent.", "Approved by the
Commerce, Science, and Transportation Committee."), and the ranking that picks a bill's action of the week.
congress-ai-weekly's style, moved unchanged from its render.py; tracker-weekly's short-line style is in actions.py.
"""
from __future__ import annotations

import re


# (rank, pattern) for one action's text; the highest-ranked action is the bill's action of the week
ACTION_RANKS = [
    (100, re.compile(r"Became Public Law", re.I)),
    (95, re.compile(r"Signed by President", re.I)),
    (92, re.compile(r"Presented to President|Cleared for White House", re.I)),
    (90, re.compile(r"^(?:Passed|On passage Passed)|Passed (?:the )?(?:House|Senate)|Passed/agreed to in|"
                    r"Resolution agreed to in|On motion to suspend the rules and pass the bill.*Agreed to", re.I)),
    (72, re.compile(r"Reported (?:by|with|without|to|\(Amended\))|Ordered to be Reported|ordered to be reported", re.I)),
    (68, re.compile(r"Mark-?up Session Held", re.I)),
    (58, re.compile(r"^Cloture .*invoked|^Motion to proceed .*agreed to", re.I)),
    (50, re.compile(r"Considered by Senate|Considered under suspension|DEBATE|Motion to proceed", re.I)),
    (40, re.compile(r"Placed on (?:the )?(?:Union|House|Senate Legislative) Calendar", re.I)),
    (20, re.compile(r"Received in the|Referred to|Introduced in", re.I)),
]
# actions never shown: bookkeeping that follows a real action
SILENT = re.compile(r"^(?:Message on (?:Senate|House) action sent|Held at the desk|Motion to reconsider laid on the table|"
                    r"Motion by Senator .* fell|Motion to (?:table|commit) .*(?:fell|withdrawn)|"
                    r"Subcommittee on .* Discharged|Mr\.|Ms\.|Mrs\.|DEBATE -|Considered under suspension|Committee Consideration "
                    r"and Mark-up Session Held|Measure laid before Senate)", re.I)


def action_rank(text: str) -> int:
    return next((r for r, p in ACTION_RANKS if p.search(text or "")), 10)


def _committee(a: dict, chamber_hint: str | None = None) -> str | None:
    name = a.get("committee")
    if not name:
        m = re.search(r"Committee on ([^.]+)", a.get("text") or "")
        name = m.group(1).strip() if m else None
    if not name:
        return None
    name = re.sub(r"\s+Committee$", "", name).strip()
    code = (a.get("committee_code") or "")[:1]
    ch = {"h": "House", "s": "Senate"}.get(code) or chamber_hint
    return f"{ch} {name}" if ch and not name.startswith(ch) else name


def _votes(t: str) -> str | None:
    m = re.search(r"(\d+)\s*-\s*(\d+)", t)
    return f"{m.group(1)}–{m.group(2)}" if m else None


def plain_action(a: dict) -> str | None:
    """Congress.gov action text in plain English; None for bookkeeping that should not be shown.
    Unknown actions keep their text, minus Record cites, vote numbers and calendar numbers."""
    t = " ".join(str(a.get("text") or "").split())
    t = re.sub(r"^Passed/agreed to in (House|Senate): ", "", t)
    if SILENT.search(t):
        return None
    sen_ch = "Senate" if re.search(r"\bSenat|^Committee on ", t) else None   # Senate committee actions start "Committee on"
    v = _votes(t)
    if re.match(r"Became Public Law No: ([\d-]+)", t):
        return f"Became Public Law {re.match(r'Became Public Law No: ([\d-]+)', t).group(1)}."
    if re.match(r"Signed by President", t):
        return "Signed by the President."
    if re.match(r"Presented to President", t):
        return "Sent to the President."
    m = re.match(r"Passed (Senate|House)( with(?:out)? (?:an )?amendments?)?", t, re.I)
    if m:
        how = " by unanimous consent" if re.search(r"Unanimous Consent", t, re.I) else \
              " by voice vote" if re.search(r"voice vote", t, re.I) else (f", {v}" if v else "")
        amended = " with changes" if m.group(2) and "without" not in m.group(2) else ""
        return f"Passed the {m.group(1).capitalize()}{amended}{how}."
    if re.match(r"On passage Passed", t, re.I):
        return f"Passed the House{', ' + v if v else ''}."
    if re.match(r"On motion to suspend the rules and pass the (?:bill|resolution)", t, re.I) and re.search(r"Agreed to", t):
        how = " by voice vote" if re.search(r"voice vote", t, re.I) else (f", {v}" if v else "")
        return f"Passed the House{how}."
    if re.match(r"(?:Resolution|Concurrent resolution) agreed to in (House|Senate)", t, re.I):
        ch = re.match(r"\w+(?: \w+)? agreed to in (House|Senate)", t, re.I).group(1)
        return f"Agreed to in the {ch}{' by unanimous consent' if re.search('Unanimous Consent', t, re.I) else ''}."
    if re.match(r"Cloture on the (?:measure|bill|motion to proceed\S*)[^.]* invoked in Senate", t, re.I):
        return f"Senate voted {v} to end debate." if v else "Senate voted to end debate."
    if re.search(r"ordered to be reported", t, re.I):
        c = _committee(a, sen_ch)
        return f"Approved by the {c} Committee." if c else "Approved in committee."
    if re.search(r"Reported (?:\(Amended\) )?by the Committee on|Reported by Senator", t):
        c = _committee(a, sen_ch or ("House" if "H. Rept" in t else None))
        rep = re.search(r"H\. Rept\. ([\d-]+)", t)
        return f"Reported by the {c} Committee" + (f" (H. Rept. {rep.group(1)})" if rep else "") + "." if c else "Reported by committee."
    if re.match(r"Placed on (?:the )?(?:Union|House|Senate Legislative) Calendar", t, re.I):
        return "Placed on the calendar."
    if re.match(r"Received in the (House|Senate)", t):
        return f"Received in the {re.match(r'Received in the (House|Senate)', t).group(1)}."
    if re.match(r"Considered by Senate", t):
        return "Debated in the Senate."
    if re.match(r"Motion to proceed to consideration of measure made in Senate", t):
        return "Senate moved to take up the bill."
    if re.match(r"Introduced in (House|Senate)", t):
        return "Introduced."
    m = re.search(r"[Rr]eferred to the (?:House |Senate )?Committee on ([^.,]+)", t)
    if m:
        return f"Referred to the {m.group(1).strip()} Committee."
    # fallback: raw text without procedural noise
    t = re.sub(r"\s*\((?:consideration|text|text of measure as reported)[^)]*\)", "", t)
    t = re.sub(r"\s*Record Vote Number: \d+\.?", "", t)
    t = re.sub(r"\s*Calendar No\. \d+\.?", "", t)
    t = re.sub(r" with an amendment in the nature of a substitute", " with changes", t)
    t = re.sub(r" in the nature of a substitute", "", t)
    return t.strip() or None
