"""The email subject line: the topic's readable name and a short version of the edition's top item, checked like a
headline (2026-12-01; no dates in any subject). Model, prompt, lengths and word lists: subject.yaml.

    subject, record = write("AI news in Congress", top_item_text)

- ask: one cheap call that sees the top item's text only, as the email shows it, and returns up to three
  options, longest first, without the "<name>: " prefix;
- check: the problems with one option (empty list = fine): longer than max_chars; a number, number word or dollar
  figure the top item does not state (a dollar figure may be shortened: "$1.2B" for "$1,229,179,038"); a name or
  acronym after the first word that is not in the top item (an acronym passes when checks.EXPANSIONS spells it out
  there, "AI" for "artificial intelligence", or checks.AMPERSAND does, "R&D" for "research and development", or
  when it is the initials of a whole name there, "NRC" for "Nuclear Regulatory Commission"); "passes", "takes effect", "law", "signed", "approves", "will" and the other
  needs_support words when the top item does not use them; "would require" (or "plans to", "proposes to", ...)
  turned into "requires"; a month and day, a weekday, "week of", hype, "?" or "!"; an emoji;
- choose: the first option with no problems, and the ones turned down with why;
- fallback: when no option passes or the call fails, the top item's own words: no date, no ellipsis, no agency frame
  (a call that fails is recorded in the run's topic_mail.LLMCheck when write() is given one, and that holds a send);
- compose: "<name>: <written>", or the name alone when the edition has no top item.

Ported from federal-ja-documents (src/federal_ja/digest: model.subject_options, verify.choose_subject,
verify.check_text, verify.names_in, render._shorten).
"""
from __future__ import annotations

import html
import re
from importlib.resources import files

import yaml

from .checks import AMPERSAND, EXPANSIONS

CONFIG: dict = yaml.safe_load(files(__package__).joinpath("subject.yaml").read_text(encoding="utf-8"))
MAX_CHARS: int = int(CONFIG["max_chars"])
NEEDS_SUPPORT = [re.compile(p, re.I) for p in CONFIG["needs_support"]]
KEEP_MODAL = re.compile(CONFIG["keep_modal"], re.I)
BANNED = re.compile(CONFIG["banned"], re.I)
ALLOWED_NAMES = frozenset(CONFIG["allowed_names"])
ABBREVIATIONS = {k.casefold(): v for k, v in CONFIG["abbreviations"].items()}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["options"],
          "properties": {"options": {"type": "array", "items": {"type": "string"}}}}
TOOL = "record_subject"

_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
          r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
# "Nov 18", "November 18, 2026", "Dec. 2": a date (a month alone, "the November report", is not)
DATE = re.compile(rf"\b{_MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?(?:, \d{{4}})?\b")
# the same with what introduces it in the top item's text, for the fallback: " on Nov 18", ", Nov 18", " for the week
# of Nov 30" (a top item from the House floor schedule, congress-ai-weekly render.floor_lead)
_DATE_PHRASE = re.compile(rf"(?:,?\s+on|\s+(?:for\s+)?the\s+week\s+of)?,?\s+{DATE.pattern}")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")

# --------------------------------------------------------------- numbers (federal-ja-documents verify.py)

_MULT = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mm": 1e6, "mil": 1e6,
         "billion": 1e9, "b": 1e9, "bn": 1e9, "trillion": 1e12, "t": 1e12}
# "$28.95 billion", "$29B", "$1,234,567", "20 billion", "$750M"
_AMOUNT = re.compile(
    r"\$\s?(?P<n1>\d[\d,]*(?:\.\d+)?)(?:\s*(?P<m1>thousand|million|billion|trillion|mil|bn|mm|k|m|b|t)\b)?"
    r"|\b(?P<n2>\d[\d,]*(?:\.\d+)?)\s*(?P<m2>thousand|million|billion|trillion)\b", re.I)
_ANY_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_ONES = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_ONES_TH = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
            "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth",
            "eighteenth", "nineteenth"]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_TENS_TH = ["twentieth", "thirtieth", "fortieth", "fiftieth", "sixtieth", "seventieth", "eightieth", "ninetieth"]
_WORD_VALUE = {**{w: i + 1 for i, w in enumerate(_ONES)}, **{w: i + 1 for i, w in enumerate(_ONES_TH)},
               **{w: 20 + 10 * i for i, w in enumerate(_TENS)}, **{w: 20 + 10 * i for i, w in enumerate(_TENS_TH)},
               "dozen": 12}
_UNITS = "|".join(sorted(_ONES[:9] + _ONES_TH[:9], key=len, reverse=True))
_NUMBER_WORD = re.compile(rf"\b(?:(?P<tens>{'|'.join(_TENS)})-(?P<unit>{_UNITS})|"
                          rf"(?P<word>{'|'.join(sorted(_WORD_VALUE, key=len, reverse=True))}))\b", re.I)


def norm(s: str) -> str:
    """Curly quotes straight, every dash a hyphen, whitespace single."""
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("‑", "-")
    return " ".join(s.split())


def plain(md: str) -> str:
    """The text a reader sees in a Markdown line: '[H.R. 9381](https://...)' -> 'H.R. 9381', escapes and emphasis
    marks dropped."""
    s = re.sub(r"!?\[((?:\\.|[^\]])*)\]\([^)]*\)", r"\1", md or "")
    s = re.sub(r"(?<!\\)[*_]", "", s)                   # emphasis (markdown.esc escapes a literal * or _)
    s = re.sub(r"\\(.)", r"\1", s)
    return " ".join(html.unescape(s).split())


def amounts(text: str) -> list[tuple[float, float, tuple[int, int]]]:
    """(value, unit of the last digit written, span) for each dollar figure: '$28.95 billion' -> (28.95e9, 0.01e9)."""
    out = []
    for m in _AMOUNT.finditer(text or ""):
        num = m.group("n1") or m.group("n2")
        mult_s = (m.group("m1") or m.group("m2") or "").lower()
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        decimals = len(num.split(".")[1]) if "." in num else 0
        mult = _MULT.get(mult_s, 1.0)
        unit = 10 ** (-decimals) * mult if mult_s else max(10 ** (-decimals), 1.0)
        out.append((v * mult, unit, m.span()))
    return out


def amount_supported(value: float, unit: float, sources: list[float]) -> bool:
    """A written figure matches a source amount when it is that amount rounded or truncated at the precision
    written ('$1.2B' and '$1.23B' for $1,229,179,038). Never a sum or a conversion."""
    return any(value - unit / 2 - 1e-6 <= s < value + unit for s in sources)


def _canon(tok: str) -> str:
    """'1,000' -> '1000', '05' -> '5'."""
    tok = tok.rstrip(".,").replace(",", "")
    whole, dot, frac = tok.partition(".")
    return (whole.lstrip("0") or "0") + (dot + frac if frac else "")


def _word_value(m: re.Match) -> int:
    if m.group("word"):
        return _WORD_VALUE[m.group("word").lower()]
    return _WORD_VALUE[m.group("tens").lower()] + _WORD_VALUE[m.group("unit").lower()]


def _numbers(text: str) -> set[str]:
    return ({_canon(n) for n in _ANY_NUMBER.findall(text)}
            | {str(_word_value(m)) for m in _NUMBER_WORD.finditer(text)})


def number_problems(text: str, top: str) -> list[str]:
    """Dollar figures, numbers and number words in ``text`` that ``top`` does not state."""
    problems = []
    found = amounts(text)
    sources = [v for v, _, _ in amounts(top)]
    for v, unit, (a, b) in found:
        if not amount_supported(v, unit, sources):
            problems.append(f"dollar figure {text[a:b]!r} not in the top item")
    spans = [s for *_, s in found]
    have = _numbers(top)
    for m in _ANY_NUMBER.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        if _canon(m.group()) not in have:
            problems.append(f"number {m.group().rstrip('.,')!r} not in the top item")
    for m in _NUMBER_WORD.finditer(text):
        if str(_word_value(m)) not in have:
            problems.append(f"number {m.group()!r} not in the top item")
    return problems


# --------------------------------------------------------------- names

def names_in(text: str) -> list[str]:
    """The names a subject asserts: capitalized words, acronyms and words with digits after the first word, and the
    first word too when it is an acronym or has a digit ('NRC', 'H.R.')."""
    words = re.findall(r"[A-Za-z0-9][\w.&'-]*", text)
    out = []
    for i, w in enumerate(words):
        w = w.rstrip(".'-").removesuffix("'s")
        if len(w) < 2 or re.fullmatch(r"[\d.,]+", w) or not (w[:1].isupper() or any(c.isdigit() for c in w)):
            continue
        if i == 0 and not (any(c.isdigit() for c in w) or sum(c.isupper() for c in w) >= 2):
            continue                                    # sentence case: the first word is capitalized anyway
        out.append(w)
    return out


def _word_in(word: str, hay: str) -> bool:
    return bool(re.search(rf"(?<![\w]){re.escape(word.casefold())}(?![\w])", hay))


_SMALL = {"of", "and", "for", "the", "on", "in", "to", "&"}


def initials(top: str) -> set[str]:
    """The initials of every whole name (a run of capitalized words) in the top item, with and without the small words
    inside it, and of the part after each small word: 'The Nuclear Regulatory Commission' -> NRC; 'Department of
    Defense' -> DD, DOD; 'Members of the Federal Election Commission' -> FEC. A possessive ends a name: "Transportation's National Highway Traffic Safety Administration" -> NHTSA, never TSA (casefolded)."""
    out = set()
    text = re.sub(r"(\w)'s\b", r"\1 ,", norm(top))          # "Transportation's National" -> two names
    for run in re.findall(r"[A-Z][\w&.-]*(?:\s+(?:(?:of|and|for|the|on|in|to|&)\s+)*[A-Z][\w&.-]*)*", text):
        words = run.split()
        # the whole run, and the part after each small word: "Members of the Federal Election Commission" -> FEC
        starts = [0] + [i + 1 for i, w in enumerate(words[:-1]) if w.casefold() in _SMALL]
        for st in starts:
            part = words[st:]
            while part and part[0].casefold() in _SMALL:
                part = part[1:]
            for keep_small in (False, True):
                letters = "".join(w[0] for w in part if keep_small or w.casefold() not in _SMALL).casefold()
                if len(letters) >= 3:
                    out.add(letters)
    return out


def name_in_top(name: str, hay: str, inits: frozenset[str] | set[str] = frozenset()) -> bool:
    """``hay``: the top item's text, norm()ed and casefolded; ``inits``: its initials(). 'FAST-41' passes when
    'FAST-41' is there; 'AI' when 'artificial intelligence' is (checks.EXPANSIONS); 'R&D' when 'research and
    development' is (checks.AMPERSAND); 'NRC' when 'Nuclear Regulatory Commission' is; 'Dept' when 'department' is (abbreviations)."""
    if name in ALLOWED_NAMES or _word_in(name, hay):
        return True
    if any(e in hay for e in EXPANSIONS.get(name.casefold(), ())):
        return True
    if any(e in hay for e in AMPERSAND.get(name.casefold(), ())):     # 'R&D' when 'research and development' is
        return True
    if name.casefold() in ABBREVIATIONS and _word_in(ABBREVIATIONS[name.casefold()], hay):
        return True
    if len(name) >= 3 and sum(c.isupper() for c in name) >= len(name) - 1 and name.casefold() in inits:
        return True
    parts = [p for p in re.split(r"[-/]", name) if p]
    return len(parts) > 1 and all(name_in_top(p, hay, inits) for p in parts)


# --------------------------------------------------------------- the checks

def _finite_forms(verb: str) -> list[str]:
    """'require' -> requires, required; 'bar' -> bars, barred; 'study' -> studies, studied."""
    v = verb.lower()
    forms = {v + "s", v + "es", v + "d", v + "ed", v + v[-1:] + "ed"}
    if v.endswith("y"):
        forms |= {v[:-1] + "ies", v[:-1] + "ied"}
    return sorted(forms)


def check(text: str, top: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Problems with one written subject (without the "<name>: " prefix) for the top item ``top`` (plain text, as
    the email shows it). Empty list = fine."""
    t, src = norm(text), norm(top)
    hay = src.casefold()
    problems = []
    if not t:
        return ["empty"]
    if len(t) > max_chars:
        problems.append(f"longer than {max_chars} characters ({len(t)})")
    problems += number_problems(t, src)
    no_amounts = t
    for _, _, (a, b) in reversed(amounts(t)):          # dollar figures were checked as numbers above
        no_amounts = no_amounts[:a] + " " + no_amounts[b:]
    inits = initials(src)
    missing = [w for w in names_in(no_amounts) if not name_in_top(w, hay, inits)]
    if missing:
        problems.append(f"names not in the top item: {missing}")
    for p in NEEDS_SUPPORT:
        m = p.search(t)
        if m and not p.search(src):
            problems.append(f"says {m.group(0)!r}, which the top item does not")
    for m in KEEP_MODAL.finditer(src):
        modal, verb = m.group(1).lower(), m.group(2).lower()
        if re.search(rf"\b{re.escape(modal)}\s+(?:not\s+)?{re.escape(verb)}\b", t, re.I):
            continue
        hit = next((f for f in _finite_forms(verb) if re.search(rf"\b{f}\b", t, re.I)), None)
        if hit:
            problems.append(f"says {hit!r} where the top item says {m.group(0)!r}")
    d = DATE.search(t)
    if d:
        problems.append(f"has a date: {d.group(0)!r}")
    b = BANNED.search(t)
    if b:
        problems.append(f"banned wording: {b.group(0)!r}")
    if _EMOJI.search(t):
        problems.append("has an emoji")
    return problems


def choose(options, top: str, max_chars: int = MAX_CHARS) -> tuple[str | None, list[dict]]:
    """(the first option that passes check, or None; the options turned down, with reasons). The model is asked for
    its options longest first."""
    turned_down = []
    for o in options or []:
        o = norm(str(o or "")).rstrip(".")
        if not o:
            continue
        problems = check(o, top, max_chars)
        if not problems:
            return o, turned_down
        turned_down.append({"value": o, "reason": "; ".join(problems)})
    return None, turned_down


# Words a cut subject should not end on ("... under unusual and" reads as broken).
_DANGLING = frozenset({"a", "an", "and", "or", "of", "the", "for", "on", "in", "to", "at", "by", "with", "under",
                       "after", "from", "as", "its", "their", "while", "amid", "up", "was", "were", "is", "be",
                       "would", "that", "which", "who", "&"})
FB = CONFIG["fallback"]
# "The Executive Office of the President published a presidential document: ", "Commerce's Bureau of Industry and
# Security issued an interim final rule: " (federal-register's lead): the frame before the document's title
_FRAME = re.compile(r"^[^:]{1,160}?\s(?:" + "|".join(FB["frame_verbs"]) + r")\b[^:]{0,80}:\s+")
_LEAD_IN = re.compile(r"^(?:" + "|".join(re.escape(x) for x in FB["lead_ins"]) + r")\s*")
_PARENS = re.compile(r"\s*\([^()]*\)")
# " from Rep. Tim Walberg," / " from Sen. Susan Collins," (the Congress lead's sponsor), up to the next comma
_SPONSOR = re.compile(r"\s+from (?:Rep|Sen|Del|Res\. Comm)\.\s[^,;]+?(?=,)")
_LABEL = re.compile(r"^((?:H\.R\.|S\.|H\.Res\.|S\.Res\.|H\.J\.Res\.|S\.J\.Res\.|H\.Con\.Res\.|S\.Con\.Res\.) \d+)\b")
_ABBR = frozenset(FB["abbreviations"])


def first_sentence(s: str) -> str:
    """s up to its first full stop that ends a sentence, not an abbreviation ('Rep.', 'H.R.', 'S.', 'U.S.')."""
    for m in re.finditer(r"\.(?=\s+[A-Z\"'])", s):
        tok = s[:m.start()].split()[-1] if s[:m.start()].split() else ""
        if tok + "." in _ABBR or "." in tok or re.fullmatch(r"[A-Z]", tok):
            continue
        return s[:m.start()]
    return s.rstrip(".")


def _clean_end(words: list[str]) -> list[str]:
    words = list(words)
    while words:
        if words[-1].lower().strip(",;:") in _DANGLING or not re.search(r"\w", words[-1]):
            words.pop()
        elif len(words) >= 2 and words[-2].lower() == "to":      # "... to provide": a verb left without its object
            del words[-2:]
        else:
            break
    if words:
        words[-1] = words[-1].rstrip(",;:")
    return words


def _phrase_ends(words: list[str], k: int) -> bool:
    """Whether a phrase ends after words[:k]: before a small word, or after a comma, semicolon or colon, but not inside
    a name ("Commerce, Science, and Transportation Committee")."""
    nxt = words[k]
    if words[k - 1].endswith(",") and (nxt[:1].isupper() or nxt.lower() in ("and", "or")):
        return False
    return nxt.lower() in _DANGLING or words[k - 1].endswith((",", ";", ":"))


def cut(s: str, n: int) -> str:
    """s cut at a word to at most n characters, ending cleanly: no ellipsis, no small word or punctuation left at the
    end, no open parenthesis. Prefers to end where a phrase ends (before a small word or after a comma): 'Protecting
    the Executive's Privileges and Enhancing ...' -> 'Protecting the Executive's Privileges'."""
    words = s.split()
    good = anyc = ""
    for k in range(1, len(words) + 1):
        c = " ".join(_clean_end(words[:k]))
        if len(" ".join(words[:k]).rstrip(",;:")) > n:
            break
        if not c or c.count("(") != c.count(")"):
            continue
        anyc = c
        if k == len(words) or _phrase_ends(words, k):
            good = c
    return good if len(good.split()) >= 2 else anyc


def fallback(top: str, max_chars: int = MAX_CHARS) -> str:
    """The top item's own words when no written option passes (2026-12-01: never an ellipsis, never the
    'X published a notice:' frame). Dates, the lead-in ('New this week:'), the agency frame, parentheses and the
    sponsor are taken out; then the first sentence if it fits; for a bill, its number and what happened, in the top
    item's words ('S. 3296 passed the Senate by unanimous consent'), or the number alone; otherwise the sentence up
    to a clause break, or cut at a word where a phrase ends."""
    s = _DATE_PHRASE.sub("", norm(top))
    s = _LEAD_IN.sub("", s)
    s = _FRAME.sub("", s, count=1)
    s = _PARENS.sub("", s)
    s = _SPONSOR.sub("", s)
    s = re.sub(r"\s+([.,;:])", r"\1", s)
    s = re.sub(r"[,;:](?=[.,;:])", "", s).strip()
    s = s[:1].upper() + s[1:]                          # after a lead-in: "Coming up: the House ..." -> "The House ..."
    sent = first_sentence(s).strip().rstrip(".,;: ")
    if len(sent) <= max_chars:
        return sent
    label = _LABEL.match(sent)
    if label:
        parts = [p.strip() for p in sent.split(", ")]
        at = next((i for i, p in enumerate(parts[1:], 1) if p[:1].islower()), None)
        if at is not None:
            action = ", ".join(parts[at:])
            room = max_chars - len(label.group(1)) - 1
            short = action if len(action) <= room else cut(action, room)
            if len(short.split()) >= 2:
                return f"{label.group(1)} {short}"
        return label.group(1)
    # a break inside a name ("The Senate Commerce, Science, and Transportation Committee") is not a clause break
    breaks = [m.start() for m in re.finditer(r"[;:](?=\s)|,(?=\s+(?!and\b|or\b)[a-z0-9\"'])", sent)
              if m.start() <= max_chars]
    for b in reversed(breaks):
        head = " ".join(_clean_end(sent[:b].split()))
        if len(head.split()) >= 3 and head.count("(") == head.count(")"):
            return head
    return cut(sent, max_chars)


def prefix(name: str) -> str:
    """The subject up to the written part: 'AI news in Congress: '."""
    return CONFIG["template"].format(name=name, top="")


def compose(name: str, written: str | None) -> str:
    """'<name>: <written>', or the name alone (no_top)."""
    if not written:
        return CONFIG["no_top"].format(name=name)
    return CONFIG["template"].format(name=name, top=written)


def prompt(name: str, max_chars: int = MAX_CHARS) -> str:
    return (CONFIG["prompt"].replace("<<NAME>>", name).replace("<<PREFIX>>", prefix(name))
            .replace("<<MAX>>", str(max_chars)))


def cost(usage) -> float:
    """USD for one call: subject.yaml price_per_mtok, or long_price_per_mtok when the prompt is over long_prompt_tokens."""
    tin = getattr(usage, "input_tokens", 0)
    key = "long_price_per_mtok" if tin > CONFIG["long_prompt_tokens"] else "price_per_mtok"
    pin, pout = CONFIG[key]
    return (tin * pin + getattr(usage, "output_tokens", 0) * pout) / 1e6


def ask(name: str, top: str, client=None, max_chars: int = MAX_CHARS) -> tuple[list[str], float]:
    """One call (subject.yaml model): (up to three options without the prefix, cost in USD)."""
    if client is None:
        from topic_mail import anthropic_client  # the repos that use this module install topic-mail; congress-common itself does not need it
        client = anthropic_client()
    r = client.messages.create(
        model=CONFIG["model"], max_tokens=int(CONFIG["max_tokens"]),
        tools=[{"name": TOOL, "description": "Record the subject options, longest first.", "input_schema": SCHEMA}],
        tool_choice={"type": "tool", "name": TOOL},
        messages=[{"role": "user", "content": prompt(name, max_chars) + "\n" + norm(top)}])
    raw = next((b.input for b in r.content if getattr(b, "type", "") == "tool_use"), None) or {}
    out, pre = [], prefix(name)
    for o in raw.get("options") or []:
        o = norm(str(o or ""))
        out.append(o[len(pre):].strip() if o.startswith(pre) else o)
    return out, cost(r.usage)


def retry_note(turned_down: list[dict]) -> str:
    """What the retry is told: each option turned down and why."""
    lines = [f"- {d['value']}: {d['reason']}" for d in turned_down]
    return ("Your earlier options were turned down by the checks:\n" + "\n".join(lines)
            + "\nWrite three new options that avoid those problems. Use names only as the text above writes them.")


def write(name: str, top: str | None, *, use_model: bool = True, ask_fn=None,
          max_chars: int = MAX_CHARS, llm=None) -> tuple[str, dict]:
    """(the subject, a record of how it was written for the run's JSON). ``top``: the top item's plain text as the
    email shows it, or None for an edition with no top item. ``ask_fn(name, top, max_chars)`` -> (options, usd)
    replaces the model call (tests); with use_model False no call is made and the fallback is used.
    ``llm``: the run's topic_mail.LLMCheck. A call that raises (after its retries) is an API failure, recorded there with llm.failed("subject", exc), which
    holds a send (as does any failed model call, subject or item); the subject still falls back to the top item's words, for drafts. Options the checks turn down are
    not a failure."""
    if not top or not top.strip():
        return compose(name, None), {"top": None, "how": "no top item: the name alone"}
    rec: dict = {"top": norm(top), "options": [], "turned_down": [], "usd": 0.0}
    written = None
    if use_model:
        try:
            call = ask_fn or (lambda n, t, m: ask(n, t, max_chars=m))
            opts, usd = call(name, top, max_chars)
            if llm is not None:
                llm.ok()
            rec["options"], rec["usd"] = opts, round(usd, 6)
            written, rec["turned_down"] = choose(opts, top, max_chars)
            if not written and rec["turned_down"]:
                # one retry that names what was wrong (2026-12-01: fr-privacy's three options all said "OSHA" for
                # the Occupational Safety and Health Review Commission and the subject fell back to the document's
                # title); the new options are checked against the top item itself, never against this note
                opts2, usd2 = call(name, top + "\n\n" + retry_note(rec["turned_down"]), max_chars)
                if llm is not None:
                    llm.ok()
                rec["retry_options"], rec["usd"] = opts2, round(usd + usd2, 6)
                written, more = choose(opts2, top, max_chars)
                rec["turned_down"] += more
        except Exception as exc:  # noqa: BLE001 - falls back to the top item's own words; llm records it (holds a send)
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            if llm is not None:
                llm.failed("subject", exc)
    else:
        rec["error"] = "no model call"
    if written:
        rec["how"] = "model option, checked"
    else:
        written = fallback(top, max_chars)
        rec["how"] = "fallback: the top item's own words"
    rec["written"] = written
    return compose(name, written), rec
