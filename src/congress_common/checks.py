"""House rules for the one-line descriptions and titles, shared by the Congress emails.

- check_summary: at most 25 words; every number and capitalised name in the source (EXPANSIONS for acronyms);
  no unnamed office ("the Secretary" without saying which: UNNAMED); a bill with a short title is not just
  that title restated.
- adds_to: a meeting's or floor bill's description is shown only if it adds something to the title.
- short_title: an official "A bill to ..." title is not shown (it would repeat the description).
- UNNAMED_THE: tracker-weekly's "the <Office>" rule for its opening and per-bill sentences.

Moved unchanged: check_summary, norm, quote_ok, SMALL, EXPANSIONS, UNNAMED from congress-ai-weekly's classify.py;
adds_to, OFFICIAL_TITLE and short_title from its render.py; UNNAMED_THE is tracker-weekly's opening.UNNAMED.
"""
from __future__ import annotations

import re

from .markdown import truncate

MIN_QUOTE = 25
MAX_WORDS = 25


SMALL = {"The", "A", "An", "Requires", "Lets", "Bars", "Allows", "Directs", "Creates", "Establishes", "Prohibits",
         "Sets", "Gives", "Makes", "Expands", "Extends", "Repeals", "Ends", "Adds", "Changes", "Funds", "Would", "It",
         "This", "Examines", "Discusses", "Calls", "Urges", "Asks", "Reviews", "Considers", "Approves", "Limits",
         "Exempts", "Authorizes", "Restricts", "Protects", "Moves", "Ensures", "Provides", "Increases", "Reduces",
         "Federal", "Senate", "House", "Congress", "United", "States", "U.S.", "American", "Americans"}


# An abbreviation in the description counts as in the text if its full name is there.
EXPANSIONS = {"va": ["veterans affairs"], "opm": ["office of personnel management"], "dhs": ["homeland security"],
              "cisa": ["cybersecurity and infrastructure security agency"], "dod": ["department of defense", "defense"],
              "nist": ["national institute of standards"], "bis": ["bureau of industry and security"],
              "omb": ["office of management and budget"], "mspb": ["merit systems protection board"],
              "fema": ["federal emergency management"], "nsf": ["national science foundation"],
              "gao": ["government accountability office", "comptroller general"], "ses": ["senior executive service"],
              "ai": ["artificial intelligence"], "it": ["information technology"], "fcc": ["federal communications commission"],
              "doe": ["department of energy"], "hhs": ["health and human services"], "sec": ["securities and exchange commission"],
              "chips": ["chips", "creating helpful incentives to produce semiconductors"],
              "ice": ["immigration and customs enforcement"], "fbi": ["federal bureau of investigation"],
              "nga": ["national geospatial"], "cdc": ["centers for disease control", "disease control"],
              "tsa": ["transportation security administration"], "ntia": ["national telecommunications and information"],
              "faa": ["federal aviation administration"], "ftc": ["federal trade commission"], "nsa": ["national security agency"],
              "nasa": ["national aeronautics"], "usda": ["department of agriculture"], "dot": ["department of transportation"],
              "doj": ["department of justice"], "irs": ["internal revenue"], "nih": ["national institutes of health"],
              "fda": ["food and drug"], "epa": ["environmental protection agency"], "ostp": ["office of science and technology policy"],
              "uscis": ["citizenship and immigration services"], "cbp": ["customs and border protection"],
              "nsf": ["national science foundation"], "noaa": ["national oceanic"], "ferc": ["federal energy regulatory"],
              "nerc": ["electric reliability"], "osti": ["scientific and technical information"], "gsa": ["general services administration"],
              "usps": ["postal service"], "ssa": ["social security administration"], "hud": ["housing and urban development"]}


UNNAMED = re.compile(r"(?:^|(?<=\s))(?:[Tt]he |with |by |and |for |to |from |under )?(Commission|Director|Secretary|"
                     r"Administrator|Board|Agency|Chairman|Chair|Department|Office|Council|Corporation|Institute|Center|"
                     r"Bureau)(?=[\s.,;:'’-]|$)")


def check_summary(sentence: str, source: str, title: str, kind: str = "bill") -> tuple[bool, str]:
    """The one-line description passes if it is at most 25 words, every number and every capitalized name or
    acronym in it appears in the source, and it does not just repeat the title. Returns (ok, reason)."""
    s = " ".join((sentence or "").split())
    if not s:
        return False, "empty"
    if len(s.split()) > 25:
        return False, f"{len(s.split())} words, max 25"
    src = norm(source).lower()
    nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", norm(source))}
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s):
        if n.replace(",", "").rstrip(".") not in nums:
            return False, f"the number {n} is not in the text; use only numbers from the text"
    words = re.findall(r"[A-Za-z][\w'.\-]*", s)
    for i, w in enumerate(words):
        w2 = re.sub(r"['’]s$", "", w.rstrip(".'")).split("-")[0]   # OPM's -> OPM; DOGE-driven -> DOGE
        name_like = w2.isupper() and len(w2) >= 2 or (w2[:1].isupper() and i > 0)
        if name_like and w2 not in SMALL and w2.lower() not in src and \
                not any(e in src for e in EXPANSIONS.get(w2.lower(), [])):
            return False, f"'{w2}' is not in the text; use only terms from the text"
    for m in UNNAMED.finditer(s):                     # "the Secretary" or "Commission waivers" without saying which
        office = m.group(1)
        before = s[:m.start(1)].split()
        prev = before[-1] if before else ""
        if prev and prev[:1].isupper() and prev not in ("The", "the"):
            continue                                  # "CISA Director", "Smithsonian Secretary": named
        if not re.search(rf"\b{office} of\b|\b[A-Z][\w.&'-]* {office}\b", s[:m.start(1)]) and \
                not re.match(r"\s+of\b", s[m.end():]):
            return False, f"'{office}' does not say which; name the agency or program (for example 'the Energy Secretary')"
    stop = {"the", "and", "for", "of", "to", "a", "an", "in", "on", "by", "bill", "act", "other", "purposes", "its", "with"}
    stems = lambda t: {w[:5] for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 2 and w not in stop}  # noqa: E731
    # Repeating the title only matters for a bill with a short title. A hearing title, or an official
    # "To amend ..." title, is not what a reader sees as the bill's name, and a plain restatement helps.
    official = re.match(r"(?i)^(?:to |a bill |an act |a resolution |a joint resolution |a concurrent resolution |making |providing |expressing )", norm(title))
    st, tt = stems(s), stems(norm(title))
    if kind == "bill" and not official and st and tt and len(st & tt) / len(st) > 0.7:
        return False, "it repeats the title; say what the bill does instead"
    return True, ""


def norm(s: str) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("``", '"').replace("''", '"')
    return re.sub(r"\s+", " ", s).strip()


def quote_ok(quote: str, source: str) -> bool:
    """The quote, trimmed of surrounding quote marks and ellipses, appears in source word for word
    (whitespace and curly/straight quote marks normalized; case kept)."""
    q = norm(quote).strip(" \"'…")
    return len(q) >= MIN_QUOTE and q in norm(source)


def adds_to(summary: str, title: str) -> bool:
    """False when a description only restates the title (most of its words are the title's)."""
    stem = lambda t: {w[:5] for w in re.findall(r"[a-z]+", (t or "").lower()) if len(w) > 3}  # noqa: E731
    ss, tt = stem(summary), stem(title)
    return bool(ss) and len(ss & tt) / len(ss) <= 0.6


# upper-case form -> how to write it
OFFICIAL_TITLE = re.compile(r"(?i)^(?:to |a bill |an act |a resolution |a joint resolution |a concurrent resolution |"
                            r"making |providing |expressing |recognizing |supporting |designating |authorizing |"
                            r"directing |requesting |condemning |calling )")


def short_title(b: dict) -> str:
    """The bill's short title, cut at TITLE_MAX (markdown.truncate); empty when it only has an official 'A bill to ...' title,
    which would just repeat the description (Abigail)."""
    t = " ".join(str(b.get("title") or "").split())
    return "" if OFFICIAL_TITLE.match(t) else truncate(t)


# tracker-weekly opening.UNNAMED (its opening paragraph and per-bill sentences)
UNNAMED_THE = re.compile(r"\bthe (Commission|Secretary|Director|Administrator|Board|Bureau|Council|Agency|Office|Department"
                     r"|Authority|Corporation|Committee|Service)\b(?! of\b)")
