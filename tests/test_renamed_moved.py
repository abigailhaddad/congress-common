"""A bill renamed since its stored text (upcoming.renamed_since_text, upcoming.title_for_text): the protection for
bills that moved, the counterpart of renamed_on_floor for Coming up. Real bills, from Congress.gov's data as GovInfo's
BILLSTATUS files had it on Dec 1, 2026 (fixtures/renamed-bills-2026-12-01.json, in the shape of api.congress.gov's
/titles and /text answers). "Held" is the text version a pipeline describes the bill from (its newest text on
Congress.gov when it ran); the window between a new version's titles reaching Congress.gov and its text reaching
GovInfo is played by leaving the newer text versions out."""
import json
from pathlib import Path

from congress_common import congress, upcoming

FX = Path(__file__).parent / "fixtures"
BILLS = json.loads((FX / "renamed-bills-2026-12-01.json").read_text(encoding="utf-8"))


def rows(key):
    return [{"title": x["title"], "type": x.get("titleType") or "", "version": x.get("billTextVersionCode") or None}
            for x in BILLS[key]["titles"]["titles"]]


def versions(key, upto=None):
    """The bill's text versions, only up to and including `upto` (a version code) when given."""
    vs = congress.text_versions(BILLS[key]["text"])
    if upto:
        vs = {c: d for c, d in vs.items() if d and d <= vs[upto]}
    return vs


def pkg(key, code):
    c, t, n = key.split("-")
    return f"BILLS-{c}{t}{n}{code.lower()}"


def test_version_codes_and_text_versions_from_congress_gov():
    assert congress.version_code("BILLS-119hr185ih") == "IH"
    assert congress.version_code("https://www.govinfo.gov/content/pkg/BILLS-119hr2347eas/xml/BILLS-119hr2347eas.xml") == "EAS"
    assert congress.version_code("https://www.govinfo.gov/app/details/BILLS-119s1383eah") == "EAH"
    assert congress.version_code("BILLS-119hconres12eh") == "EH"
    assert congress.version_code("https://www.govinfo.gov/content/pkg/PLAW-119publ111/xml/PLAW-119publ111.xml") is None
    assert congress.version_code(None) is None
    assert versions("119-hr-2347") == {"EAS": "2026-11-19", "PCS": "2026-07-14", "EH": "2026-04-27", "RH": "2026-04-09",
                                       "IH": "2025-03-25"}
    # H.R. 5334's enrolled bill has no date; its public law has no BILLS package
    assert versions("119-hr-5334")["ENR"] == "" and "PLAW" not in versions("119-hr-5334")


# ---------------------------------------------------------------- renamed: no description from the stored text

def test_hr_2347_passed_the_senate_as_a_new_bill():
    # Passed the Senate with an amendment Nov 19, 2026; Congress.gov's EAS title is dated Nov 21. Until the EAS text
    # is listed, the newest text is the Senate calendar print (PCS) of the Survivor Justice Tax Prevention Act.
    k = "119-hr-2347"
    assert (upcoming.renamed_since_text(rows(k), versions(k, "PCS"), pkg(k, "PCS"))
            == "Bipartisan American Affordability and Jobs Act of 2026")
    # with the EAS text: the stored text is the bill as it stands
    assert upcoming.renamed_since_text(rows(k), versions(k), pkg(k, "EAS")) is None
    assert upcoming.title_for_text(BILLS[k]["display"], rows(k), pkg(k, "EAS")) == BILLS[k]["display"]


def test_s_1318_and_s_1383_house_texts_in_place_of_senate_bills():
    # S. 1318 passed the House Apr 29, 2026 as the Foreign Intelligence Accountability Act; S. 1383 came back from the
    # House (EAH, Feb 11, 2026) as the SAVE America Act. The Senate's own texts (ES) are the old bills.
    k = "119-s-1318"
    assert upcoming.renamed_since_text(rows(k), versions(k, "ES"), pkg(k, "ES")) == "Foreign Intelligence Accountability Act"
    k = "119-s-1383"
    head = (FX / "BILLS-119s1383es-head.txt").read_text(encoding="utf-8")
    assert upcoming.renamed_since_text(rows(k), versions(k, "ES"), pkg(k, "ES"), head) == "SAVE America Act"
    # half the words of "SAVE America Act" are in the old text ("United States of America" in the enacting clause):
    # the word test text_lacks_floor_title would have passed it; the phrase test does not
    assert not upcoming.text_lacks_floor_title("SAVE America Act", head)
    assert not upcoming.text_names("SAVE America Act", head)
    assert upcoming.text_names("Veterans Accessibility Advisory Committee Act of 2025", head)


def test_hr_5334_passed_the_senate_as_the_russia_iran_sanctions_act():
    k = "119-hr-5334"
    assert (upcoming.renamed_since_text(rows(k), versions(k, "PCS"), pkg(k, "PCS"))
            == "Lindsey O. Graham Sanctioning Russia and Iran Act of 2026")


def test_hr_185_once_congress_gov_lists_its_floor_title():
    # Dec 1, 2026: not yet voted on; Congress.gov lists only the 2025 titles, so nothing is renamed (Coming up's
    # renamed_on_floor covers the floor week). Once the House passes it, Congress.gov adds the passed title (the row
    # below is that title as Congress.gov would list it; H.R. 2347's took two days) while the newest text is still
    # the 2025 introduced text.
    k = "119-hr-185"
    assert upcoming.renamed_since_text(rows(k), versions(k), pkg(k, "IH")) is None
    passed = [{"title": "Epstein Files Transparency Act II", "type": "Short Title(s) as Passed House", "version": "EH"}] + rows(k)
    head = (FX / "BILLS-119hr185ih-head.txt").read_text(encoding="utf-8")
    assert upcoming.renamed_since_text(passed, versions(k), pkg(k, "IH"), head) == "Epstein Files Transparency Act II"


# ---------------------------------------------------------------- not renamed: unchanged

def test_a_bill_passed_with_more_titles_added_is_not_renamed():
    # H.R. 3838 passed the House (EH) under its own short title with four others "for portions of this bill" added
    k = "119-hr-3838"
    assert upcoming.renamed_since_text(rows(k), versions(k, "RH"), pkg(k, "RH")) is None
    assert upcoming.renamed_since_text(rows(k), versions(k, "IH"), pkg(k, "IH")) is None


def test_every_fixture_bill_held_at_its_newest_text_is_not_renamed():
    for k in BILLS:
        if k.startswith("_"):
            continue
        vs = versions(k)
        newest = max((d, c) for c, d in vs.items() if d)[1]
        assert upcoming.renamed_since_text(rows(k), vs, pkg(k, newest)) is None, k


def test_text_that_already_names_the_new_title_is_not_renamed():
    k = "119-hr-2347"
    text = "SECTION 1. SHORT TITLE. This Act may be cited as the ``Bipartisan American Affordability and Jobs Act of 2026''."
    assert upcoming.renamed_since_text(rows(k), versions(k, "PCS"), pkg(k, "PCS"), text) is None


def test_no_stored_text_or_no_titles_is_not_renamed():
    k = "119-hr-2347"
    assert upcoming.renamed_since_text(rows(k), versions(k), None) is None
    assert upcoming.renamed_since_text([], versions(k), pkg(k, "PCS")) is None


# ---------------------------------------------------------------- the title shown for the stored text

def test_a_stale_display_title_gives_way_to_the_texts_own():
    # S. 1383's display title is still the Senate bill's (Dec 1, 2026) though its newest text is the House's
    k = "119-s-1383"
    assert BILLS[k]["display"] == "Veterans Accessibility Advisory Committee Act of 2025"
    assert upcoming.title_for_text(BILLS[k]["display"], rows(k), pkg(k, "EAH")) == "SAVE America Act"
    k = "119-s-1318"
    assert upcoming.title_for_text(BILLS[k]["display"], rows(k), pkg(k, "EAH")) == "Foreign Intelligence Accountability Act"
    # H.R. 5334's display title stayed the SEED Act's from the Senate's Aug 7 vote to Sep 19
    k = "119-hr-5334"
    assert (upcoming.title_for_text("Supporting Early-childhood Educators’ Deductions Act", rows(k), pkg(k, "EAS"))
            == "Lindsey O. Graham Sanctioning Russia and Iran Act of 2026")


def test_a_display_title_that_matches_its_text_or_is_official_is_kept():
    for k in ("119-hr-2347", "119-hr-3838", "119-hr-185"):
        vs = versions(k)
        newest = max((d, c) for c, d in vs.items() if d)[1]
        assert upcoming.title_for_text(BILLS[k]["display"], rows(k), pkg(k, newest)) == BILLS[k]["display"], k
    # H.R. 1's display title is its official title; its Senate text lists only a part's short title
    k = "119-hr-1"
    assert BILLS[k]["display"].startswith("An act to provide for reconciliation")
    assert upcoming.title_for_text(BILLS[k]["display"], rows(k), pkg(k, "EAS")) == BILLS[k]["display"]
    # the text's version has no titles of its own (a Senate referral print): the display title stays
    assert upcoming.title_for_text("SHARE Act", [{"title": "SHARE Act", "type": "Display Title", "version": None}],
                                   "BILLS-119hr5rfs") == "SHARE Act"
