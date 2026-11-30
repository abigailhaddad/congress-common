"""Title cuts (markdown.truncate). Every example is a line a posted edition cut before its key word (scan of
2026-11-30); the expected value is the new line."""
import json

import pytest

from congress_common import markdown, upcoming
from congress_common.markdown import TITLE_MAX, truncate

LOSAPIO = ("Hearings to examine the nominations of Michael LoSapio, of New Jersey, to be Director of the Cybersecurity and "
           "Infrastructure Security Agency, Department of Homeland Security, Eric Matthew Ueland, of Virginia, to be "
           "Comptroller General of the United States, Michael Chamberlain, of Virginia, to be Director of the Office of "
           "Government Ethics, Robert Steffens, of Texas, to be a Governor of the United States Postal Service, and "
           "Bernard Michael Desrosiers, of the District of Columbia, to be an Associate Judge of the Superior Court of "
           "the District of Columbia.")


@pytest.mark.parametrize("title, expected", [
    # CRS IF12899: was "...Infrastructure for Artificial…"
    ("Data Centers and Cloud Computing: Information Technology Infrastructure for Artificial Intelligence",
     "Data Centers and Cloud Computing: Information Technology Infrastructure for Artificial Intelligence"),
    # CRS R48641: was "...Analysis of Introduced…"
    ("Proposals to Limit Member of Congress Financial Activities: Analysis of Introduced Legislation in the 119th Congress",
     "Proposals to Limit Member of Congress Financial Activities: Analysis of Introduced Legislation in the 119th Congress"),
    # CRS IF11028: was "...During a New Congress and…"
    ("Administration of the House of Representatives: Actions Taken During a New Congress and Following a Majority Change",
     "Administration of the House of Representatives: Actions Taken During a New Congress and Following a Majority Change"),
    # CBO 62908 (title line): was "...the Bipartisan American Affordability…"; now cut at the comma after the act's name
    ("Preliminary Estimate of the Budgetary Effects of the Bipartisan American Affordability and Jobs Act of 2026, an "
     "Amendment in the Nature of a Substitute to H.R. 2347, the Survivor Justice Tax Prevention Act",
     "Preliminary Estimate of the Budgetary Effects of the Bipartisan American Affordability and Jobs Act of 2026…"),
])
def test_posted_titles(title, expected):
    assert truncate(title) == expected


def test_posted_meeting_titles():
    # House hearing 119597: was "...Cybersecurity Challenges for Small…"
    m = {"title": "“Protecting Main Street, Securing America: Examining Cybersecurity Challenges for Small Business "
                  "Contractors.”", "chamber": "House", "type": "Hearing"}
    assert upcoming.meeting_desc(m) == ("Protecting Main Street, Securing America: Examining Cybersecurity Challenges "
                                        "for Small Business Contractors")
    # Senate 338833: was "...Director of the Cybersecurity and Infrastructure Security Agency…" (office cut at 70)
    s = {"title": LOSAPIO, "chamber": "Senate", "type": "Hearing"}
    assert upcoming.meeting_desc(s, None, lambda t: "Cybersecurity" in t) == (
        "Nomination hearing including Michael LoSapio to be Director of the Cybersecurity and Infrastructure Security "
        "Agency, Department of Homeland Security")


def test_short_titles_are_untouched():
    for t in ("Workers Act", "x" * TITLE_MAX):
        assert truncate(t) == t
    assert truncate("  Two   spaces ") == "Two spaces"


def test_prefers_a_natural_break_that_keeps_half_the_limit():
    main = "Artificial Intelligence in Federal Procurement and the Acquisition Workforce of the Department of Defense"
    t = main + ": A Review of Pilot Programs, Contract Vehicles, Training Requirements, and Lessons Learned Since 2023"
    assert truncate(t) == main + "…"
    assert truncate("Short: " + "word " * 60).startswith("Short: word")      # a break too early is not used
    aka = ("Stopping Threats on Pedestrians (STOP) Grant Program for State, Local and Tribal Transit Agencies and "
           "Their Contractors, also known as the Transit Worker and Pedestrian Safety Grant Program of 2026")
    assert truncate(aka) == ("Stopping Threats on Pedestrians (STOP) Grant Program for State, Local and Tribal Transit "
                             "Agencies and Their Contractors…")


@pytest.mark.parametrize("word", sorted(markdown.FUNCTION_WORDS))
def test_never_ends_on_a_function_word(word):
    t = ("Implementation " * 9 + "Review " + word + " the Remaining Programs").strip()
    t = t + " " + "Zzz " * 30
    cut = truncate(t, 120)
    assert cut.endswith("…") and len(cut) <= 120
    assert cut[:-1].split()[-1].lower() not in markdown.FUNCTION_WORDS
    assert not cut[:-1].endswith((" ", ",", ";", ":"))


def test_word_cut_drops_trailing_function_words():
    t = ("Oversight of the Implementation of Federal Information Technology Modernization Programs Across Agencies "
         "for Artificial Intelligence and Machine Learning Tools Used in Benefits Adjudication and Fraud Detection")
    assert truncate(t, 120) == ("Oversight of the Implementation of Federal Information Technology Modernization "
                                "Programs Across Agencies…")


def test_never_ends_inside_parentheses_or_quotes():
    t = ("Assistant Secretary of Veterans Affairs for Information and Technology and Chief Information Officer "
         "(Office of Information and Technology, Department of Veterans Affairs)")
    cut = truncate(t, 120)
    assert cut == ("Assistant Secretary of Veterans Affairs for Information and Technology and Chief Information "
                   "Officer…")
    q = 'Hearing entitled "Protecting Americans from Fraud, Scams, and Abuse Using Artificial Intelligence Tools and Deepfakes" and Related Matters'
    assert '"' not in truncate(q, 100)


def test_always_within_the_limit():
    for n in (40, 90, 120, 150):
        for t in (LOSAPIO, "a" * 400, "word " * 100, "Title: " + "x" * 300):
            assert len(truncate(t, n)) <= n


HSGAC_NOV19 = (  # Senate Homeland Security, Nov 19, 2026 (senate-event/338833), as Congress.gov lists it
    "Hearings to examine the nominations of Michael LoSapio, of New Jersey, to be Director of the Cybersecurity and "
    "Infrastructure Security Agency, Department of Homeland Security, Eric Matthew Ueland, of Virginia, to be "
    "Comptroller General of the United States, Michael Chamberlain, of Virginia, to be Director of the Office of "
    "Government Ethics, Robert Steffens, of Texas, to be a Governor of the United States Postal Service, Jeffrey Zisk, "
    "of Texas, to be a Commissioner of the Postal Regulatory Commission, Mark Priebe, of Virginia, to be Inspector "
    "General, Department of Education, Dennis Kirk, of Virginia, to be Inspector General, Department of the Interior, "
    "Maria D' Avanzo, of New York, to be Inspector General, General Services Administration, Robert Steinau, of "
    "Maryland, to be Inspector General, National Aeronautics and Space Administration, and Eric Sebastian Glover, "
    "Fernando Campoamor-Sanchez, Roman Marian Chaban, and Bernard Michael Desrosiers, all of the District of Columbia, "
    "each to be an Associate Judge of the Superior Court of the District of Columbia.")


def test_a_nominees_office_runs_to_the_next_nominee():
    # posted: "Maria D' Avanzo to be Inspector General and Robert Steinau to be Inspector General" (agency lost)
    got = {n.group(1): n.group(2) for n in upcoming.NOMINEE.finditer(upcoming.fix_names(HSGAC_NOV19))}
    assert got == {
        "Michael LoSapio": "Director of the Cybersecurity and Infrastructure Security Agency, Department of Homeland Security",
        "Eric Matthew Ueland": "Comptroller General of the United States",
        "Michael Chamberlain": "Director of the Office of Government Ethics",
        "Robert Steffens": "Governor of the United States Postal Service",
        "Jeffrey Zisk": "Commissioner of the Postal Regulatory Commission",
        "Mark Priebe": "Inspector General, Department of Education",
        "Dennis Kirk": "Inspector General, Department of the Interior",
        "Maria D'Avanzo": "Inspector General, General Services Administration",
        "Robert Steinau": "Inspector General, National Aeronautics and Space Administration"}
    d = upcoming.meeting_desc({"title": HSGAC_NOV19, "chamber": "Senate", "type": "Hearing"}, None,
                              lambda t: "Avanzo" in t or "Steinau" in t)
    assert d == ("Nomination hearing including Maria D'Avanzo to be Inspector General, General Services Administration "
                 "and Robert Steinau to be Inspector General, National Aeronautics and Space Administration")


def test_a_stray_space_after_a_surnames_apostrophe_is_dropped():
    assert upcoming.fix_names("Maria D' Avanzo and Pat O’ Brien") == "Maria D'Avanzo and Pat O’Brien"
    assert upcoming.fix_names("the 'A' Street") == "the 'A' Street"
