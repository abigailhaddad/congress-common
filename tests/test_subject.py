"""The subject line (subject.py): one test per rule, on top items from the Nov 16 and Nov 23, 2026 dry runs."""
import re

import pytest

from congress_common import subject as S
from congress_common.markdown import esc, link

# Top items as the emails showed them (congress-ai-weekly and tracker-weekly dry runs, weeks of Nov 16 and Nov 23)
AWARE = ("H.R. 9381, AWARE Act from Rep. Tim Walberg (R-MI), was reported by House Education and Workforce "
         "(H. Rept. 119-887) on Nov 18. Directs the Bureau of Labor Statistics to collect and report statistics on "
         "artificial intelligence use in the workplace and its labor effects.")
BAAJA = ("H.R. 2347, Bipartisan American Affordability and Jobs Act of 2026 from Rep. Lloyd Smucker (R-PA), passed "
         "the Senate with changes, 62–33 on Nov 19. Revises NEPA reviews, categorical exclusion sharing, judicial "
         "review, FAST-41 claim limits, Clean Water Act permitting and transmission permitting.")
FIRES = ("New this week: H.R. 11154, Fight Fires and Fight Cancer Act from Rep. Josh Gottheimer (D-NJ), introduced "
         "Nov 24. Bars involuntary separation through reductions in force of federal civil service employees in "
         "positions that support firefighters.")
BRIDGE = ("Rep. Vince Fong (R-CA) introduced H.R. 11055, the BRIDGE AI Act, on November 18. It would require the "
          "written agreement for each staff detail between the agency and a private company to require Privacy Act "
          "of 1974 compliance.")
MONEY = "S. 12 would authorize $1,229,179,038 for the program over five years."


def ok(text, top):
    return S.check(text, top) == []


# ---------------------------------------------------------------- what passes

@pytest.mark.parametrize("text,top", [
    ("House panel advances AWARE Act on AI workplace data", AWARE),          # Abigail's example; AI = artificial intelligence
    ("Senate passes H.R. 2347 with changes, 62–33", BAAJA),
    ("Senate passes permitting bill revising NEPA and FAST-41", BAAJA),
    ("New bill bars firing federal staff who support firefighters", FIRES),
    ("BRIDGE AI Act would require Privacy Act compliance", BRIDGE),
    ("S. 12 would authorize $1.2B over five years", MONEY),                  # a figure shortened, a number word
    ("S. 12 would authorize $1.23 billion", MONEY),
])
def test_passes(text, top):
    assert S.check(text, top) == []


# ---------------------------------------------------------------- one rule each

def test_length():
    long = "House panel advances AWARE Act on AI workplace data and labor effects statistics"
    assert len(long) > S.MAX_CHARS
    assert any(p.startswith("longer than 60 characters") for p in S.check(long, AWARE))


def test_number_not_in_top_item():
    assert "number '9382' not in the top item" in S.check("House panel reports H.R. 9382", AWARE)
    assert "number '63' not in the top item" in S.check("Senate passes H.R. 2347, 63–33", BAAJA)


def test_number_word_not_in_top_item():
    assert "number 'six' not in the top item" in S.check("S. 12 would authorize funds for six years", MONEY)


def test_dollar_figure_not_in_top_item_and_no_totals():
    assert any("dollar figure '$1.3B'" in p for p in S.check("S. 12 would authorize $1.3B", MONEY))
    assert any("dollar figure '$2B'" in p for p in S.check("Bill would add $2B", AWARE))


def test_names_must_be_in_top_item():
    p = S.check("House panel advances AWARE Act for OPM", AWARE)
    assert p == ["names not in the top item: ['OPM']"]
    assert ok("Walberg's AWARE Act reported by House panel", AWARE)
    assert "names not in the top item: ['Collins']" in S.check("Bill from Collins bars firing firefighter staff", FIRES)


def test_first_word_acronym_is_checked():
    assert "names not in the top item: ['NRC']" in S.check("NRC bill bars firing staff", FIRES)


def test_acronym_spelled_out_in_top_item_passes():
    assert ok("New AI workplace data bill reported", AWARE)                 # artificial intelligence


def test_done_words_need_the_top_item():
    assert "says 'law', which the top item does not" in S.check("AWARE Act on AI workplace data becomes law", AWARE)
    assert "says 'passes', which the top item does not" in S.check("House passes AWARE Act", AWARE)
    assert "says 'approves', which the top item does not" in S.check("House panel approves AWARE Act", AWARE)
    assert "says 'will', which the top item does not" in S.check("BLS will report AI use at work", AWARE)
    assert "says 'signed', which the top item does not" in S.check("H.R. 2347 signed", BAAJA)


def test_would_stays_would():
    assert S.check("BRIDGE AI Act requires Privacy Act compliance", BRIDGE) == [
        "says 'requires' where the top item says 'would require'"]
    assert ok("BRIDGE AI Act would require Privacy Act compliance", BRIDGE)
    assert S.check("S. 12 authorizes $1.2B", MONEY) == ["says 'authorizes' where the top item says 'would authorize'"]


def test_plans_to_stays():
    top = "The agency plans to extend the Sandia contract by 5 years."
    assert S.check("Agency extends Sandia contract by 5 years", top) == [
        "says 'extends' where the top item says 'plans to extend'"]
    assert ok("Agency plans to extend Sandia contract 5 years", top)


@pytest.mark.parametrize("text", ["AWARE Act reported Nov 18", "AWARE Act reported November 18, 2026",
                                  "AWARE Act reported Dec. 2"])
def test_no_date(text):
    assert any(p.startswith("has a date") for p in S.check(text, AWARE + " Dec. 2 November 18, 2026"))


@pytest.mark.parametrize("text", ["AWARE Act reported this week", "Week of AI news: AWARE Act",
                                  "AWARE Act reported Tuesday", "Landmark AWARE Act reported",
                                  "Is the AWARE Act next?", "AWARE Act reported!"])
def test_banned_wording(text):
    assert any(p.startswith("banned wording") for p in S.check(text, AWARE))


def test_emoji():
    assert "has an emoji" in S.check("AWARE Act reported \U0001F680", AWARE)


# ---------------------------------------------------------------- choose, fallback, compose, write

def test_choose_takes_first_that_passes_and_records_the_rest():
    chosen, down = S.choose(["House passes AWARE Act", "House panel advances AWARE Act on AI workplace data.",
                             "AWARE Act advances"], AWARE)
    assert chosen == "House panel advances AWARE Act on AI workplace data"      # ending period dropped
    assert down == [{"value": "House passes AWARE Act", "reason": "says 'passes', which the top item does not"}]


def test_choose_none():
    assert S.choose(["House passes AWARE Act", ""], AWARE) == (
        None, [{"value": "House passes AWARE Act", "reason": "says 'passes', which the top item does not"}])


# The fallback (2026-12-01): never an ellipsis, never the "X published a notice:" frame, at most 60 characters.
WORKERS = ("S. 3296, Improving Access to Workers' Compensation for Injured Federal Workers Act of 2025 from Sen. Susan "
           "Collins (R-ME), passed the Senate by unanimous consent on Nov 16. Adds physician assistants and nurse "
           "practitioners as eligible providers under the Federal Employees' Compensation Act for injured federal workers.")
EOP = ("The Executive Office of the President published a presidential document: Protecting the Executive's Privileges "
       "and Enhancing Efficiencies in Federal Contracting (2026-24114). Requires federal contractors to notify the White "
       "House and agencies before answering congressional requests about their work.")
FEC = ("Senate Rules held a nomination hearing on Nov 17: Hearing on nominations of Ashley Stow and Andrew Woodson to "
       "be Members of the Federal Election Commission (Senate nomination hearing).")
CLOUD = ("Rep. Michael Cloud (R-TX) introduced H.R. 10971 on November 10 to provide an exemption to certain floating dry "
         "docks in Ingleside, Texas, from the Jones Act.")

# tracker-weekly PRA opening, Nov 23 dry run (2026-12-01): the fallback was "The Senate Commerce, Science"
COLLUDE = ("The Senate Commerce, Science, and Transportation Committee approved S. 69, the COLLUDE Act, with changes on "
           "November 18. It would borrow the Paperwork Reduction Act's definition of agency for a provision on loss of "
           "protection in cases of governmental censorship.")


@pytest.mark.parametrize("top,want", [
    (WORKERS, "S. 3296 passed the Senate by unanimous consent"),         # the bill's number and what happened
    (BAAJA, "H.R. 2347 passed the Senate with changes, 62-33"),
    (AWARE, "H.R. 9381 was reported by House Education and Workforce"),
    (FIRES, "H.R. 11154, Fight Fires and Fight Cancer Act, introduced"),  # the whole first sentence fits
    (EOP, "Protecting the Executive's Privileges"),                       # the frame dropped; cut where a phrase ends
    (FEC, "Senate Rules held a nomination hearing"),                      # up to a clause break
    (BRIDGE, "Rep. Vince Fong introduced H.R. 11055, the BRIDGE AI Act"),  # "Rep." does not end the sentence
    (CLOUD, "Rep. Michael Cloud introduced H.R. 10971"),                  # not "... to provide"
    (COLLUDE, "The Senate Commerce, Science, and Transportation Committee"),   # a comma inside a name is no break
])
def test_fallback(top, want):
    assert S.fallback(top) == want


def test_fallback_never_has_an_ellipsis_a_date_a_frame_or_a_dangling_word():
    for top in (AWARE, BAAJA, FIRES, BRIDGE, WORKERS, EOP, FEC, CLOUD, COLLUDE, MONEY, NRC, NHTSA):
        for n in (25, 40, 60):
            f = S.fallback(top, n)
            assert f and len(f) <= n and "…" not in f and "..." not in f, (top, n, f)
            assert not S.DATE.search(f) and " published " not in f and f.count("(") == f.count(")")
            assert f.split()[-1].lower().strip(",;:") not in S._DANGLING and not f.endswith((",", ";", ":"))


def test_bill_number_alone_when_what_happened_does_not_fit():
    assert S.fallback(WORKERS, 33) == "S. 3296 passed the Senate"          # the top item's words, cut where a phrase ends
    assert S.fallback(WORKERS, 15) == "S. 3296"                            # one word of what happened is not enough


def test_compose():
    assert S.compose("AI news in Congress", "House panel advances AWARE Act") == (
        "AI news in Congress: House panel advances AWARE Act")
    assert S.compose("AI news in Congress", None) == "AI news in Congress"


def test_no_subject_has_a_date_or_week():
    for s in (S.compose("Jones Act", None), S.compose("Jones Act", S.fallback(BAAJA))):
        assert not re.search(r"week of|\b(?:Nov|Dec)\w* \d", s)


def test_write_uses_a_checked_option():
    calls = []

    def fake(name, top, max_chars):
        calls.append((name, top, max_chars))
        return ["House passes AWARE Act", "House panel advances AWARE Act on AI workplace data"], 0.0012

    subj, rec = S.write("AI news in Congress", AWARE, ask_fn=fake)
    assert subj == "AI news in Congress: House panel advances AWARE Act on AI workplace data"
    assert rec["how"] == "model option, checked" and rec["usd"] == 0.0012 and len(rec["turned_down"]) == 1
    assert calls == [("AI news in Congress", AWARE, 60)]


def test_write_falls_back_when_nothing_passes_or_the_call_fails():
    subj, rec = S.write("Permitting reform in Congress", BAAJA, ask_fn=lambda n, t, m: (["Senate enacts H.R. 2347"], 0))
    assert subj == "Permitting reform in Congress: " + S.fallback(BAAJA) and rec["how"].startswith("fallback")

    def boom(name, top, max_chars):
        raise RuntimeError("overloaded")
    subj, rec = S.write("Permitting reform in Congress", BAAJA, ask_fn=boom)
    assert subj.endswith(S.fallback(BAAJA)) and rec["error"] == "RuntimeError: overloaded"
    subj, rec = S.write("Permitting reform in Congress", BAAJA, use_model=False)
    assert subj.endswith(S.fallback(BAAJA)) and rec["error"] == "no model call"


def test_write_records_calls_in_the_runs_llmcheck(monkeypatch):
    """A failed call is recorded (it holds a send); options the checks turn down are not a failure; no call, no record."""
    from topic_mail import LLMCheck
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def boom(name, top, max_chars):
        raise RuntimeError("overloaded")
    llm = LLMCheck()
    subj, rec = S.write("Permitting reform in Congress", BAAJA, ask_fn=boom, llm=llm)
    assert subj.endswith(S.fallback(BAAJA))       # the draft still gets a subject
    assert llm.failures == ["subject: RuntimeError: overloaded"] and llm.problems

    llm = LLMCheck()
    S.write("Permitting reform in Congress", BAAJA, ask_fn=lambda n, t, m: (["Senate enacts H.R. 2347"], 0), llm=llm)
    assert llm.problems == [] and llm.calls == 2   # turned down, retried, turned down: fallback, no failure

    llm = LLMCheck()
    S.write("Permitting reform in Congress", BAAJA, use_model=False, llm=llm)
    assert llm.problems == [] and llm.calls == 0


def test_write_no_top_item_is_the_name_alone():
    def never(*a):
        raise AssertionError("no call without a top item")
    assert S.write("AI news in Congress", None, ask_fn=never)[0] == "AI news in Congress"
    assert S.write("AI news in Congress", "  ", ask_fn=never)[0] == "AI news in Congress"


def test_plain_reads_markdown_as_the_reader_sees_it():
    md = (link("H.R. 9381", "https://www.congress.gov/bill/119th-congress/house-bill/9381") + ", "
          + esc("AWARE Act from Rep. Tim Walberg (R-MI) & *others* [sic]"))
    assert S.plain(md) == "H.R. 9381, AWARE Act from Rep. Tim Walberg (R-MI) & *others* [sic]"
    assert S.plain("*found outside* the **usual** search") == "found outside the usual search"


def test_prompt_is_filled_in():
    p = S.prompt("AI news in Congress")
    assert '"AI news in Congress: "' in p and "At most 60 characters" in p and "<<" not in p
    assert p.rstrip().endswith("TOP ITEM")


def test_ask_parses_the_tool_call_and_strips_a_repeated_prefix():
    class Block:
        type, input = "tool_use", {"options": ["AI news in Congress: AWARE Act reported", "AWARE Act reported"]}

    class Usage:
        input_tokens, output_tokens = 1000, 100

    class Resp:
        content, usage = [Block()], Usage()

    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                assert kw["model"] == S.CONFIG["model"] and kw["tool_choice"] == {"type": "tool", "name": S.TOOL}
                assert kw["messages"][0]["content"].endswith("TOP ITEM\n" + S.norm(AWARE))
                return Resp()

    opts, usd = S.ask("AI news in Congress", AWARE, client=Client())
    assert opts == ["AWARE Act reported", "AWARE Act reported"]
    assert usd == pytest.approx((1000 * 0.10 + 100 * 0.50) / 1e6)


def test_haiku_price_is_pinned():
    """Claude Haiku 5.5 list price (claude-api pricing table, 2026-11-03): $0.10 / $0.50 per million tokens up to 100K
    prompt tokens, $0.50 / $2.50 above. The table priced every call at the long-prompt rate until 2026-12-01."""
    assert S.CONFIG["model"] == "claude-haiku-5-5"
    assert list(S.CONFIG["price_per_mtok"]) == [0.10, 0.50]
    assert list(S.CONFIG["long_price_per_mtok"]) == [0.50, 2.50] and S.CONFIG["long_prompt_tokens"] == 100_000
    U = type("U", (), {})
    short, long_ = U(), U()
    short.input_tokens, short.output_tokens = 100_000, 1_000
    long_.input_tokens, long_.output_tokens = 100_001, 1_000
    assert S.cost(short) == pytest.approx((100_000 * 0.10 + 1_000 * 0.50) / 1e6)
    assert S.cost(long_) == pytest.approx((100_001 * 0.50 + 1_000 * 2.50) / 1e6)


# ---------------------------------------------------------------- acronyms from the top item's own names (FR, Nov 16 and 23)

NRC = ("The Nuclear Regulatory Commission issued a direct final rule: 2026-23001 Licensing fees (2026-23001). Updates "
       "fee schedules. It takes effect Dec 17.")
NHTSA = ("Transportation's National Highway Traffic Safety Administration published a notice: 2026-22990 Crash survey "
         "(2026-22990). Proposes a new survey of drivers.")


def test_acronym_made_from_a_name_in_the_top_item_passes():
    assert ok("NRC direct final rule updates fee schedules", NRC)
    assert ok("NHTSA proposes a new survey of drivers", NHTSA)
    assert S.check("NHTSA and FAA propose a new survey of drivers", NHTSA) == ["names not in the top item: ['FAA']"]
    assert S.check("TSA proposes driver survey", NHTSA) == ["names not in the top item: ['TSA']"]   # part of a name
    assert S.initials(NHTSA) >= {"nhtsa"} and "tnhtsa" not in S.initials(NHTSA)
    assert S.check("XRC proposes driver survey", NHTSA) == ["names not in the top item: ['XRC']"]


def test_acronym_of_the_name_after_a_small_word():
    # congress-transparency, Nov 16: the hearing on nominees "to be Members of the Federal Election Commission"
    top = ("Senate Rules held a nomination hearing on Nov 17: Hearing on nominations of Ashley Stow and Andrew Woodson "
           "to be Members of the Federal Election Commission (Senate nomination hearing).")
    assert ok("Senate Rules hearing on FEC nominees", top)
    assert "fec" in S.initials(top) and "ec" not in S.initials(top)


def test_two_letter_acronyms_are_not_guessed_from_initials():
    assert S.check("Bill on HT safety", NHTSA) == ["names not in the top item: ['HT']"]


def test_abbreviation_of_a_word_in_the_top_item():
    top = "The Defense Department published a notice: 2026-1 Potential survey (2026-1). Proposes a survey."
    assert ok("Defense Dept proposes a survey", top)


def test_takes_effect_needs_the_top_item():
    assert ok("NRC fee rule takes effect", NRC)
    took = "The Office of Personnel Management issued a rule. Confirms the rule took effect October 13, 2026."
    assert S.check("OPM rule takes effect", took) == ["says 'takes effect', which the top item does not"]
    assert ok("OPM confirms rule took effect", took)
    assert S.check("NHTSA survey takes effect", NHTSA) == ["says 'takes effect', which the top item does not"]


# The RSI Safety Act top item (congress-ai, week of Nov 23, 2026): Haiku's "R&D" option was turned down because the
# top item spells it out.
RSI = ("New this week: H.R. 11157, RSI Safety Act of 2026 from Rep. Josh Gottheimer (D-NJ), introduced Nov 24. "
       "Creates a Commerce Department office and program requiring large AI developers to disclose how they automate "
       "frontier AI research and development.")


def test_ampersand_acronym_spelled_out_in_top_item_passes():
    assert ok("Bill would require AI developers to disclose automated R&D", RSI)
    assert ok("RSI Safety Act targets automated AI R&D", RSI)
    assert S.name_in_top("R&D", S.norm(RSI).casefold())


def test_ampersand_acronym_not_spelled_out_still_fails():
    probs = S.check("Bill would require AI developers to disclose S&T plans", RSI)
    assert any("S&T" in p for p in probs)
    probs = S.check("Bill would require AI developers to disclose R&D", FIRES)   # no "research and development" there
    assert any("R&D" in p for p in probs)
    # a name not in the top item still fails next to a spelled-out R&D
    probs = S.check("Bill would require OpenAI to disclose automated R&D", RSI)
    assert any("OpenAI" in p for p in probs)
    # initials alone are not enough: "rules and directives" is not R&D
    assert not S.name_in_top("R&D", "the agency issues rules and directives")


# A top item from the House floor schedule (congress-ai-weekly render.floor_lead; permitting, week of Nov 23, 2026)
FLOOR = ("Coming up: the House floor schedule for the week of Nov 30 lists a vote on the Senate's changes to H.R. 2347, "
         "Bipartisan American Affordability and Jobs Act of 2026 from Rep. Lloyd Smucker (R-PA). Overhauls federal "
         "permitting, covering programmatic environmental documents, shared categorical exclusions, judicial review, "
         "limits on claims for FAST-41 projects, Clean Water Act and transmission permitting.")


def test_fallback_for_a_floor_schedule_top_item_drops_the_lead_in_and_the_week():
    fb = S.fallback(FLOOR)
    assert fb == "The House floor schedule lists a vote"
    assert S.check(fb, FLOOR) == []
    assert "week" not in fb.lower() and "Nov" not in fb and not fb.startswith("Coming up")


def test_floor_schedule_top_item_subjects():
    assert ok("House to vote on Senate changes to permitting overhaul", FLOOR)
    assert ok("House to vote on Senate changes to H.R. 2347", FLOOR)
    assert any("passes" in p for p in S.check("House passes Senate changes to H.R. 2347", FLOOR))
    assert any("week of" in p for p in S.check("House vote week of Nov 30 on H.R. 2347", FLOOR))


OSHRC = ("The Occupational Safety and Health Review Commission proposed a rule: Regulations Implementing the Privacy Act "
         "(2026-23762). Proposes letting people email Privacy Act requests and requiring the same identity proof in "
         "person or by mail, plus a signed declaration. Comments are due Dec 23.")


def test_a_second_try_names_what_was_wrong_and_is_checked_against_the_top_item():
    # 2026-12-01 fr-privacy preview: all three options said "OSHA", which the top item never does
    calls = []

    def fake(name, top, max_chars):
        calls.append(top)
        if len(calls) == 1:
            return ["OSHA Review Commission proposes email Privacy Act requests"], 0.001
        return ["Review Commission proposes emailing Privacy Act requests"], 0.001
    subj, rec = S.write("Privacy Act in the Federal Register", OSHRC, ask_fn=fake)
    assert subj == "Privacy Act in the Federal Register: Review Commission proposes emailing Privacy Act requests"
    assert len(calls) == 2 and calls[0] == OSHRC and "OSHA" in calls[1] and "turned down" in calls[1]
    assert rec["usd"] == 0.002 and rec["how"] == "model option, checked"


def test_a_retry_that_repeats_a_name_not_in_the_top_item_still_falls_back():
    subj, rec = S.write("Privacy Act in the Federal Register", OSHRC,
                        ask_fn=lambda n, t, m: (["OSHA panel proposes email Privacy Act requests"], 0.001))
    assert rec["how"].startswith("fallback") and len(rec["turned_down"]) == 2


def test_failed_subject_call_holds_even_with_no_item_failures(monkeypatch):
    """topic-mail 0.6.0: an API failure holds no matter how many items were read fine; item failures alone don't."""
    from topic_mail import LLMCheck
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def boom(name, top, max_chars):
        raise RuntimeError("credit balance too low")
    llm = LLMCheck()
    llm.items(10)
    S.write("Permitting reform in Congress", BAAJA, ask_fn=boom, llm=llm)
    assert llm.problems and llm.failures
    llm = LLMCheck()
    llm.items(10)
    llm.item_failed("one document", "would not fetch")
    assert llm.problems == [] and llm.notes


def test_ask_builds_its_client_through_topic_mail_anthropic_client(monkeypatch):
    """With no client passed, ask() uses topic_mail.anthropic_client (long retry schedule), not anthropic.Anthropic."""
    import topic_mail
    built = []

    class Msgs:
        def create(self, **kw):
            from types import SimpleNamespace as N
            return N(content=[N(type="tool_use", input={"options": ["Option one"]})], usage=N(input_tokens=1, output_tokens=1))

    class Client:
        messages = Msgs()

    monkeypatch.setattr(topic_mail, "anthropic_client", lambda **kw: built.append(kw) or Client())
    opts, _ = S.ask("AI news in Congress", AWARE)
    assert built == [{}] and opts == ["Option one"]
