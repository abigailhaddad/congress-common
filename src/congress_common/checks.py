"""House rules for the one-line descriptions and titles, shared by the Congress emails.

- check_summary: at most 25 words; every number and capitalised name in the source (EXPANSIONS for acronyms,
  NAMED_LAWS for a law the source cites by its section); no unnamed office ("the Secretary", "the director" without
  saying which: UNNAMED, UNNAMED_LOWER); no bare section number ("under section 552": BARE_SECTION); no acronym a
  reader may not know, unless spelled out or in the title (KNOWN_ACRONYMS); a bill with a short title is not just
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
from .money import rounded_from

MIN_QUOTE = 25
MAX_WORDS = 25
# after a reason that asks for a name: a retry that added the name ran past the word limit (S. 3301 and Sen. Lee's
# Nov 19 speech, 27 and 26 words, in the test of these rules on the Nov 16 runs)
SHORT = f"; keep it to {MAX_WORDS} words, dropping a detail if the name makes it longer"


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
              "chips": ["chips", "creating helpful incentives to produce semiconductors",
                        "section 9901 of the william m. (mac) thornberry"],   # the CHIPS program's definitions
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
              "usps": ["postal service"], "ssa": ["social security administration"], "hud": ["housing and urban development"],
              "cbo": ["congressional budget office", "congressional budget act"],
              "foia": ["freedom of information", "section 552", "552(b)"],
              "nepa": ["national environmental policy", "4321"]}
EXPANSIONS["ferc"] = EXPANSIONS["ferc"] + ["federal power act"]   # FPA's "the Commission" is FERC
# Ampersand acronyms in a subject line (subject.name_in_top): each passes when the top item spells it out ("R&D" for
# "research and development": the RSI Safety Act's top item, AI, week of Nov 23, 2026). A table, not a rule from
# initials: "rules and directives" is not R&D. Kept apart from EXPANSIONS so check_summary's acronym rule is unchanged.
AMPERSAND = {"r&d": ["research and development", "research & development"],
             "s&t": ["science and technology", "science & technology"],
             "o&m": ["operation and maintenance", "operations and maintenance"],
             "m&a": ["mergers and acquisitions"],
             "p&l": ["profit and loss"]}

# A law the description may name when the source cites it only by its place in the Code: "the Freedom of Information
# Act" for "section 552 of title 5" (transparency, Nov 16, 2026: "disclosure under section 552(b)(4) of title 5").
# The name's words then count as in the source (check_summary).
NAMED_LAWS = {"Freedom of Information Act": ["freedom of information", "section 552", "552(b)"],
              "Privacy Act": ["552a"],
              "Federal Advisory Committee Act": ["federal advisory committee", "chapter 10 of title 5"],
              "Paperwork Reduction Act": ["paperwork reduction", "chapter 35 of title 44"],
              "Endangered Species Act": ["endangered species", "1536"],
              "National Environmental Policy Act": ["national environmental policy", "4321"],
              "Federal Energy Regulatory Commission": ["federal energy regulatory", "federal power act"],
              "Congressional Budget Office": ["congressional budget office", "congressional budget act"]}

# "under section 552", "section 2107", "title 5": a number where the law or what it does should be named. "section 7
# of the Endangered Species Act" names the law and passes.
BARE_SECTION = re.compile(r"\b(?:[Ss]ections?|[Tt]itle|[Cc]hapter|[Pp]aragraph|[Ss]ubsection) \d+[\w().-]*"
                          r"(?! of (?:the )?[A-Z][\w'’.-]*(?: [A-Za-z][\w'’.-]*)*? (?:Act|Code|Constitution)\b)")

# "Clean Water Act section 401 certification": a section named with its law, as permitting readers know it
AFTER_LAW = re.compile(r"\b[A-Z][\w'’.-]* (?:[A-Za-z][\w'’.-]* )*?Act(?:['’]s)? $")

# "the director", "the program", "the commission" in lower case: which one? Passes when the sentence named it just
# before ("a CISA pilot program ... the program") or says "of" what ("the director of the Bureau").
UNNAMED_LOWER = re.compile(r"\bthe (director|program|commission|secretary|administrator|agency|board|council|bureau|"
                           r"authority|chairman|chair)\b(?! of\b)")

# Acronyms a reader of these emails knows without the full name. Any other (BAAJA, IIJA) is spelled out, unless it is
# in the item's title or part of a bill's name ("the NO FAKES Act").
KNOWN_ACRONYMS = {"AI", "U.S.", "US", "USA", "IT", "FY", "CEO", "CIA", "FBI", "NSA", "DHS", "CISA", "NIST", "NASA", "DOD",
                  "DOE", "DOJ", "EPA", "FEMA", "FDA", "CDC", "NIH", "HHS", "IRS", "GAO", "CBO", "CRS", "OMB", "OPM", "SES",
                  "VA", "TSA", "ICE", "CBP", "FCC", "FTC", "SEC", "FAA", "FERC", "NOAA", "USDA", "GSA", "USPS", "SSA",
                  "HUD", "NSF", "FOIA", "NEPA", "CHIPS", "DOGE", "NATO", "UN", "GPS", "LGBTQ", "LGBTQI", "PRC", "CCP",
                  "NDAA", "MSPB", "OSTP", "NTIA", "BIS", "UAS", "R&D", "STEM", "K-12", "COVID", "COVID-19", "SNAP", "TV",
                  "ID", "IDs", "NDAs", "NDA", "LLC", "II", "III", "IV", "GOP", "DC", "D.C.", "PhD", "OSC", "IG", "IGs",
                  "CFPB", "FISA", "GPO", "FEC", "USAID", "DNI", "ODNI", "NRC", "TVA", "NEA", "NLRB", "EEOC", "OSHA",
                  "HR", "PTO", "USPTO", "OGE", "CIGIE", "LEED", "ESA", "OIRA", "FAST-41"}
ACRONYM = re.compile(r"(?<![\w&])([A-Z][A-Z0-9&]{2,}(?:-[A-Z0-9]+)?)(?:['’]s)?(?![\w&])")


UNNAMED = re.compile(r"(?:^|(?<=\s))(?:[Tt]he |with |by |and |for |to |from |under )?(Commission|Director|Secretary|"
                     r"Administrator|Board|Agency|Chairman|Chair|Department|Office|Council|Corporation|Institute|Center|"
                     r"Bureau)(?=[\s.,;:'’-]|$)")


def check_summary(sentence: str, source: str, title: str, kind: str = "bill") -> tuple[bool, str]:
    """The one-line description passes if it is at most 25 words, every number (or a dollar amount from the source
    rounded by the newsletter rule: money.py) and every capitalized name or acronym in it appears in the source, and it does not just repeat the title. Returns (ok, reason)."""
    s = " ".join((sentence or "").split())
    if not s:
        return False, "empty"
    if len(s.split()) > 25:
        return False, f"{len(s.split())} words, max 25"
    src = norm(source).lower()
    nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", norm(source))}
    m = next((m for m in BARE_SECTION.finditer(s) if not AFTER_LAW.search(s[:m.start()])), None)
    if m:
        return False, (f"'{m.group(0)}' is a number, not a name; name the law it points to (for example 'the Freedom of "
                       f"Information Act', not 'section 552 of title 5'; 'Clean Water Act section 401', not 'section "
                       f"401'); for a section of the item itself, write 'a "
                       f"provision' or say what it does" + SHORT)
    named = s                                         # the sentence, less the laws the source cites by section
    for law, cites in NAMED_LAWS.items():
        if law in named and any(c in src for c in cites):
            named = named.replace(law, " ")
    checked = s   # a dollar figure rounded by the newsletter rule (money.py) from one in the source counts as the source's
    for w in rounded_from(s, norm(source)):
        checked = checked.replace(w, " ")
    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", checked):
        if n.replace(",", "").rstrip(".") not in nums:
            return False, f"the number {n} is not in the text; use only numbers from the text"
    words = re.findall(r"[A-Za-z][\w'.\-]*", named)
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
    for m in UNNAMED_LOWER.finditer(s):               # "the director" without saying whose
        if not re.search(rf"\b[A-Z][\w.&'’-]*(?: [\w&'’-]+){{0,3}} {m.group(1)}\b", s[:m.start()]):
            return False, (f"'{m.group(0)}' does not say which; name it (for example 'CBO's director', not 'the director'; "
                           f"'FERC', not 'the commission')" + SHORT)
    for m in ACRONYM.finditer(s):                     # BAAJA, IIJA: spelled out the first time
        a = m.group(1)
        rest = s[m.end():].split()
        if a in KNOWN_ACRONYMS or a.split("-")[0] in KNOWN_ACRONYMS or a.lower() in EXPANSIONS:
            continue
        if a in (title or "") or s[:m.start()].rstrip().endswith("(") or any(w.strip(".,;:") == "Act" for w in rest[:3]):
            continue                                  # in the title, after its full name, or in a bill's name
        return False, f"'{a}' is an acronym readers may not know; spell it out (for example the bill's full name)" + SHORT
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
