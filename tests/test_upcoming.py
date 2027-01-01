import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

from congress_common import congress, upcoming

ET = ZoneInfo("America/New_York")
AS_OF = dt.datetime(2026, 11, 28, 12, 0, tzinfo=ET)


def meeting(i, date, status="Scheduled", title="Hearings to examine CHIPS Act implementation",
            committees=("Senate Commerce, Science, and Transportation",), chamber="Senate"):
    return {"id": f"meeting-{chamber.lower()}-{i}", "kind": "meeting", "title": title, "date": date, "type": "Hearing",
            "status": status, "chamber": chamber, "committees": list(committees), "url": "https://www.congress.gov/event/x",
            "congress": 119, "eventId": i}


def floor(n, week="2026-11-30", title="Workers Act"):
    return {"id": f"floor-119-s-{n}", "kind": "bill", "bill_key": f"119-s-{n}", "label": f"S. {n}", "title": title,
            "url": f"https://www.congress.gov/bill/119th-congress/senate-bill/{n}", "floor_week": week}


def test_meeting_line_short_committee_joint_subcommittee_and_restated_description_dropped():
    m = meeting(1, "2026-12-02", title="Defend, Detect, Disclose: Responding to AI-Enabled Cyber Incidents", chamber="House",
                committees=["House Oversight and Government Reform Subcommittee on Cybersecurity, Information Technology, "
                            "and Government Innovation"])
    m["joint"] = True
    out = upcoming.coming_up_block(m, "Examines how to defend against, detect and disclose cyber incidents enabled by AI.")
    assert out == ["- Wed Dec 2 · House Oversight (joint subcommittee hearing) · Defend, Detect, Disclose: Responding to "
                   "AI-Enabled Cyber Incidents ([House hearing](https://www.congress.gov/event/x))"]
    c = meeting(2, "2026-12-03", title="Oversight hearings to examine United States export controls.",
                committees=["Senate Banking, Housing, and Urban Affairs"])
    assert upcoming.coming_up_block(c, "Holds oversight hearings on United States export controls.") == [
        "- Thu Dec 3 · Senate Banking · Oversight hearing on United States export controls ([Senate hearing](https://www.congress.gov/event/x))"]
    d = meeting(3, "2026-12-02")
    assert upcoming.coming_up_block(d, "Examines how Commerce is spending CHIPS Act manufacturing funds.") == [
        "- Wed Dec 2 · Senate Commerce · Hearing on CHIPS Act implementation ([Senate hearing](https://www.congress.gov/event/x))  \n"
        "  Examines how Commerce is spending CHIPS Act manufacturing funds."]


def test_floor_line():
    out = upcoming.coming_up_block(floor(3296), "Lets physician assistants certify federal workers' injury claims.")
    assert out == ["- Week of Nov 30 · House floor · [S. 3296](https://www.congress.gov/bill/119th-congress/senate-bill/3296) "
                   "Workers Act  \n  Lets physician assistants certify federal workers' injury claims."]
    official = floor(5, title="A bill to amend title 5")
    assert upcoming.coming_up_block(official, "Amends title 5.")[0].endswith("senate-bill/5)  \n  Amends title 5.")


def test_long_markup_title_names_in_scope_bills_only():
    title = ("Business meeting to consider S. 3301, to prohibit purchases of semiconductor equipment, S. 4000, to rename "
             "a post office, and S. 5508, to require telecommunications cybersecurity practices, and other purposes")
    m = meeting(4, "2026-12-02", title=title)
    m["type"] = "Markup"
    in_scope = lambda t: "semiconductor" in t or "cybersecurity" in t  # noqa: E731
    assert upcoming.meeting_desc(m, None, in_scope) == "Markup including S. 3301 and S. 5508"
    assert upcoming.meeting_desc(m).endswith("…")                     # no screen: the title, cut


def test_upcoming_meetings_window_and_status():
    raw = [{"date": "2026-11-28T15:00:00Z", "meetingStatus": "Scheduled", "chamber": "Senate", "eventId": 1},   # today
           {"date": "2026-12-02T15:00:00Z", "meetingStatus": "Scheduled", "chamber": "Senate", "eventId": 2, "title": "A",
            "committees": [{"name": "Senate Finance"}], "congress": 119},
           {"date": "2026-12-02T15:00:00Z", "meetingStatus": "Canceled", "chamber": "Senate", "eventId": 3},
           {"date": "2026-12-20T15:00:00Z", "meetingStatus": "Scheduled", "chamber": "Senate", "eventId": 4}]  # >10 days
    excluded = {}
    out = upcoming.upcoming_meetings(raw, AS_OF, excluded)
    assert [x["eventId"] for x in out] == [2] and excluded == {"Coming up: meeting not Scheduled": 1}
    assert out[0]["committees"] == ["Senate Finance"] and out[0]["date"] == "2026-12-02"
    assert out[0]["url"] == "https://www.congress.gov/event/119th-congress/senate-event/2"


def test_floor_entries_this_week_and_next_each_once(monkeypatch):
    weeks = []
    def fake(monday, as_of_et, c):
        weeks.append(monday)
        if monday == dt.date(2026, 11, 30):
            raise RuntimeError("down")
        return [{"key": "119-s-1", "floor_text": "S. 1", "category": "x", "week": str(monday)}] * 2
    monkeypatch.setattr(congress, "house_floor_week", fake)
    errors = []
    out = upcoming.floor_entries(AS_OF, 119, errors)
    assert weeks == [dt.date(2026, 11, 23), dt.date(2026, 11, 30)]
    assert [x["key"] for x in out] == ["119-s-1"] and errors == ["house floor 2026-11-30: down"]


def test_house_floor_week_respects_add_and_remove_dates(monkeypatch):
    xml = """<floorschedule><category type="suspension">
      <floor-item add-date="2026-11-27T10:00:00" remove-date=""><legis-num>S. 3296</legis-num><floor-text>Workers</floor-text></floor-item>
      <floor-item add-date="2026-11-29T10:00:00"><legis-num>H.R. 1</legis-num><floor-text>Later</floor-text></floor-item>
      <floor-item add-date="2026-11-20T10:00:00" remove-date="2026-11-27T09:00:00"><legis-num>H.R. 2</legis-num><floor-text>Gone</floor-text></floor-item>
    </category></floorschedule>"""
    monkeypatch.setattr(congress.http, "get", lambda u, *a, **k: xml)
    out = congress.house_floor_week(dt.date(2026, 11, 30), dt.datetime(2026, 11, 28, 12), 119)
    assert [x["key"] for x in out] == ["119-s-3296"] and out[0]["week"] == "2026-11-30"


def test_refresh_marks_canceled_and_unreachable(monkeypatch):
    a, b, c = meeting(1, "2026-12-02"), meeting(2, "2026-12-02"), floor(9)
    def fresh(m):
        if m["eventId"] == 2:
            raise RuntimeError("x")
        return {"meetingStatus": "Canceled"}
    monkeypatch.setattr(congress, "meeting_detail_fresh", fresh)
    changed, stamp = upcoming.refresh([a, b, c])
    assert a["status"] == "Canceled" and b["status"] == "unknown" and len(changed) == 2 and stamp


def test_due_drops_past_unscheduled_and_joint_duplicates_and_marks_bills_shown_above():
    items = [meeting(1, "2026-11-28"), meeting(2, "2026-12-02", status="Canceled"), meeting(3, "2026-12-03"),
             meeting(4, "2026-12-03"), floor(1), floor(2)]
    out = upcoming.due(items, AS_OF, {"119-s-1"})
    assert [x["id"] for x in out] == ["floor-119-s-1", "floor-119-s-2", "meeting-senate-3"] and out[2].get("joint")
    assert out[0]["shown_above"] and not out[1].get("shown_above") and "shown_above" not in items[4]   # a copy


def test_a_bill_shown_above_keeps_its_floor_line_without_the_description():
    # Nov 16 workforce email: S. 3296 was the top item and on the House schedule for the week of Nov 30; Coming up
    # dropped it, so nothing said it was coming to the floor
    x = upcoming.due([floor(3296)], AS_OF, {"119-s-3296"})[0]
    assert upcoming.coming_up_block(x, "Lets physician assistants certify federal workers' injury claims.") == [
        "- Week of Nov 30 · House floor · [S. 3296](https://www.congress.gov/bill/119th-congress/senate-bill/3296) Workers Act"]


def test_senate_amendment_entries_on_the_house_schedule_are_read():
    # the real schedule for the week of Nov 30, 2026: three entries are a House vote on the Senate's changes
    xml = (Path(__file__).parent / "fixtures" / "house-floor-2026-11-30.xml").read_text(encoding="utf-8")
    import congress_common.http as h
    orig = h.get
    h.get = lambda u, *a, **k: xml
    try:
        out = congress.house_floor_week(dt.date(2026, 11, 30), dt.datetime(2026, 11, 30, 12), 119)
    finally:
        h.get = orig
    by = {x["key"]: x for x in out}
    assert {k for k, x in by.items() if x["senate_changes"]} == {"119-hr-2347", "119-hr-4624", "119-hr-1520"}
    assert by["119-hr-2347"]["floor_text"] == "Bipartisan American Affordability and Jobs Act of 2026"
    assert not by["119-s-3296"]["senate_changes"]
    assert len(out) == 23          # every entry has a bill number (the start-anchored pattern read 20)


def test_senate_amendment_forms():
    for text, want in [("Senate amendment to H.R. 2347", ("H.R.", "2347")), ("Senate Amendment to H.R.1520 ", ("H.R.", "1520")),
                       ("Senate amendments to H.R. 7148", ("H.R.", "7148")), ("S. Amdt. to H.R. 452", ("H.R.", "452")),
                       ("Senate Amendment to H. Con. Res. 14", ("H. Con. Res.", "14"))]:
        m = congress.LEGIS.search(text.strip())
        assert m and congress.SENATE_CHANGES.match(text) and m.group(1, 2) == want, text
    for text in ("H.R. 7254", "S.5", "H. Res. 1665"):
        assert congress.LEGIS.match(text) and not congress.SENATE_CHANGES.match(text)
    assert congress.LEGIS.search("H. Res. ___ (H. Rept. 119-5)") is None and congress.LEGIS.search("Senate Amendment") is None


def test_senate_changes_line():
    x = {**floor(2347, title="Bipartisan American Affordability and Jobs Act of 2026"), "senate_changes": True,
         "label": "H.R. 2347", "url": "https://www.congress.gov/bill/119th-congress/house-bill/2347"}
    assert upcoming.coming_up_block(x, "") == [
        "- Week of Nov 30 · House floor · Vote on the Senate's changes to [H.R. 2347](https://www.congress.gov/bill/"
        "119th-congress/house-bill/2347) Bipartisan American Affordability and Jobs Act of 2026"]
    assert "[Vote on the Senate's changes to H.R. 2347]" in upcoming.record_line(x, True)


def test_record_lines():
    head = upcoming.record_header(AS_OF, "2026-11-28 12:30 EST")
    assert head[3] == ("Queried live from Congress.gov committee meetings and the House floor schedule as of "
                       "2026-11-28 12:00 EST; meeting status re-checked 2026-11-28 12:30 EST.")
    assert upcoming.record_line(floor(3296), False, "*main subject*") == (
        "- week of 2026-11-30 · [S. 3296](https://www.congress.gov/bill/119th-congress/senate-bill/3296) · status: on the "
        "House floor schedule · not in the email · *main subject*")


def test_no_description_gives_the_line_alone():
    assert upcoming.coming_up_block(floor(5, title="A bill to amend title 5"), "") == [
        "- Week of Nov 30 · House floor · [S. 5](https://www.congress.gov/bill/119th-congress/senate-bill/5)"]
    assert upcoming.coming_up_block(meeting(1, "2026-12-02"), "") == [
        "- Wed Dec 2 · Senate Commerce · Hearing on CHIPS Act implementation ([Senate hearing](https://www.congress.gov/event/x))"]


def test_a_long_nomination_title_keeps_the_office_not_the_residences():
    # 2026-11-30: "Hearing on nominations of Ashley Stow, of Texas, and Andrew Woodson, of Virginia, both…" lost the FEC
    m = {"title": "Hearings to examine the nominations of Ashley Stow, of Texas, and Andrew Woodson, of Virginia, both "
                  "to be a Member of the Federal Election Commission.", "chamber": "Senate", "type": "Hearing"}
    assert upcoming.meeting_desc(m) == ("Hearing on nominations of Ashley Stow and Andrew Woodson to be Members of the "
                                        "Federal Election Commission")
    mk = {"title": "Business meeting to consider the nominations of Ashley Stow, of Texas, and Andrew Woodson, of "
                   "Virginia, both to be a Member of the Federal Election Commission.", "chamber": "Senate"}
    assert upcoming.meeting_desc(mk).endswith("to be Members of the Federal Election Commission")
    assert "…" not in upcoming.meeting_desc(mk)


def test_a_nominees_office_is_not_cut_inside_its_parentheses():
    t = ("Business meeting to consider the nominations of Gary Shatswell, of Washington, to be an Assistant Secretary "
         "(Information and Technology), Michael Tierney, of Pennsylvania, to be an Assistant Secretary (Office of "
         "Accountability and Whistleblower Protection), and Maria Lopez, of Florida, to be Chairman of the Board of "
         "Veterans' Appeals, all of the Department of Veterans Affairs.")
    d = upcoming.meeting_desc({"title": t, "chamber": "Senate"}, in_scope=lambda x: "Whistleblower" in x)
    assert d == ("Markup including Michael Tierney to be Assistant Secretary (Office of Accountability and Whistleblower "
                 "Protection) at the Department of Veterans Affairs")


def test_a_run_of_nominees_shares_the_department_named_after_it():
    # Senate Veterans' Affairs, Nov 18, 2026 (Congress.gov's title, cut after the VA run): "all of" covers the run
    t = ("Business meeting to consider the nominations of Gary Shatswell, of Washington, to be an Assistant Secretary "
         "(Information and Technology), Michael Tierney, of Pennsylvania, to be an Assistant Secretary (Office of "
         "Accountability and Whistleblower Protection), and Maria Lopez, of Florida, to be Chairman of the Board of "
         "Veterans' Appeals, all of the Department of Veterans Affairs, and Robert R. Fleck, of Pennsylvania, David M. "
         "Jones, of Virginia, each to be a Judge of the United States Court of Appeals for Veterans Claims.")
    assert [o for _, o in upcoming.group_offices(t)] == [
        "Assistant Secretary (Information and Technology) at the Department of Veterans Affairs",
        "Assistant Secretary (Office of Accountability and Whistleblower Protection) at the Department of Veterans Affairs",
        "Chairman of the Board of Veterans' Appeals at the Department of Veterans Affairs"]
    # "both" is the last two; an office that already names its department, and the nominee before the run, keep theirs
    h = ("Hearings to examine the nominations of Elliott Hulse, of California, to be Chief Executive Officer, Millennium "
         "Challenge Corporation, and Austin Holmes, of Florida, to be Ambassador to the Republic of Haiti, and Asa Pitt, "
         "of the District of Columbia, to be United States Representative to the Organization for the Prohibition of "
         "Chemical Weapons, both of the Department of State.")
    assert [o for _, o in upcoming.group_offices(h)] == [
        "Chief Executive Officer, Millennium Challenge Corporation",
        "Ambassador to the Republic of Haiti at the Department of State",
        "United States Representative to the Organization for the Prohibition of Chemical Weapons at the Department of State"]
    # what follows the department is not an office
    n = ("Business meeting to consider S. 5663, the nominations of Joshua Shoemaker, of Virginia, to be Chief Financial "
         "Officer, and Robert Steinau, of Kansas, to be Inspector General, both of the National Aeronautics and Space "
         "Administration, and a promotion list in the Coast Guard.")
    assert [o for _, o in upcoming.group_offices(n)] == [
        "Chief Financial Officer at the National Aeronautics and Space Administration",
        "Inspector General at the National Aeronautics and Space Administration"]
    # the form already naming the department is unchanged (Senate Veterans' Affairs nomination hearing)
    one = ("Hearings to examine the nominations of Michael Tierney, of Pennsylvania, to be an Assistant Secretary of "
           "Veterans Affairs (Office of Accountability and Whistleblower Protection).")
    assert upcoming.meeting_desc({"title": one, "chamber": "Senate"}, in_scope=lambda x: True) == (
        "Nomination hearing including Michael Tierney to be Assistant Secretary of Veterans Affairs (Office of "
        "Accountability and Whistleblower Protection)")


def _schedule(name):
    xml = (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")
    import congress_common.http as h
    orig = h.get
    h.get = lambda u, *a, **k: xml
    try:
        return congress.house_floor_week(dt.date(2026, 11, 30), dt.datetime(2026, 11, 30, 22), 119)
    finally:
        h.get = orig


def test_a_bill_renamed_on_the_floor_is_shown_by_its_floor_title_with_no_description():
    # The schedule for the week of Nov 30, 2026 as updated Nov 30 at 21:30: "H.R. 185 Epstein Files Transparency Act
    # II, as amended", added at 17:54. H.R. 185 is McGovern's 2025 "Responsible Legislating Act"; the House is using
    # the number for new text, and Congress.gov lists none of the floor title. The emails called it the Responsible
    # Legislating Act and described the 2025 text (SelectUSA semiconductor reports in the AI email; whistleblower
    # identities in the transparency email).
    by = {x["key"]: x for x in _schedule("house-floor-2026-11-30-2130.xml")}
    f = by["119-hr-185"]
    assert f["floor_text"] == "Epstein Files Transparency Act II, as amended"
    assert f["floor_title"] == "Epstein Files Transparency Act II"
    assert f["files"] == ["http://docs.house.gov/billsthisweek/20261130/H185_SUS_xml (1).pdf"]
    congress_gov = ["Responsible Legislating Act", "To advance responsible policies."]   # its titles on Congress.gov, Nov 30
    assert upcoming.renamed_on_floor(f["floor_title"], congress_gov)
    x = {**floor(185, title=f["floor_title"]), "renamed_on_floor": True, "label": "H.R. 185",
         "url": "https://www.congress.gov/bill/119th-congress/house-bill/185"}
    assert upcoming.coming_up_block(x, "Amends the House Code of Official Conduct to bar members and staff from "
                                       "publicly disclosing the identity of whistleblowers.") == [
        "- Week of Nov 30 · House floor · [H.R. 185](https://www.congress.gov/bill/119th-congress/house-bill/185) "
        "Epstein Files Transparency Act II"]


def test_same_title_with_case_punctuation_year_or_as_amended_is_not_renamed():
    assert not upcoming.renamed_on_floor("SHARE Act of 2026", ["SHARE Act"])
    assert not upcoming.renamed_on_floor("Tyler’s Law", ["Tyler's Law"])
    assert not upcoming.renamed_on_floor("CHILD Act of 2026, as amended", ["CHILD Act of 2026"])
    assert not upcoming.renamed_on_floor("Bipartisan American Affordability and Jobs Act of 2026",
                                         ["Survivor Justice Tax Prevention Act",
                                          "Bipartisan American Affordability and Jobs Act of 2026"])
    assert not upcoming.renamed_on_floor(
        "To amend the Public Health Service Act to reauthorize the Stop, Observe, Ask, and Respond to Health and Wellness "
        "Training Program", ["To amend the Public Health Service Act to reauthorize the Stop, Observe, Ask, and Respond "
                             "to Health and Wellness Training Program, and for other purposes."])
    assert not upcoming.renamed_on_floor("", ["Anything"])
    # the schedule's own wording of the same bill (House schedules, May 11 to Nov 30, 2026)
    for floor_t, cg in [
            ("Securing Community Upgrades for a Resilient Grid (SECURE Grid) Act", "SECURE Grid Act"),
            ("NEXUS for Families Act", "To require the Commissioner of U.S. Customs and Border Protection to link together "
             "applications of family members throughout the NEXUS application process, and for other purposes."),
            ("USCIRF Reauthorization Act of 2025", "United States Commission on International Religious Freedom Reauthorization Act of 2026"),
            ("Censuring Representative Chuck Edwards", "In the matter of allegations relating to Representative Chuck Edwards."),
            ("To provide for the equitable settlement of certain Indian land disputes regarding land in Illinois, and for other purposes.",
             "A bill to provide for the equitable settlement of certain Indian land disputes regarding land in Illinois, and for other purposes."),
            ("Reimbursable Screening Service Program Extension Act of 2026", "Reimbursable Screening Services Program Extension Act of 2026"),
            ("School-Based Health Centers Reauthorization Act of 2026",
             "To amend the Public Health Service Act to reauthorize the school-based health centers grant program.")]:
        assert not upcoming.renamed_on_floor(floor_t, [cg]), floor_t
    assert upcoming.renamed_on_floor("Epstein Files Transparency Act II", ["Responsible Legislating Act", "To advance responsible policies."])


def test_floor_title_drops_as_amended_only():
    assert congress.floor_title("Tyler’s Law, as amended") == "Tyler’s Law"
    assert congress.floor_title("CHILD Act of 2026, as amended ") == "CHILD Act of 2026"
    assert congress.floor_title("Muhammad Ali American Boxing Revival Act of 2026 ") == "Muhammad Ali American Boxing Revival Act of 2026"


def test_stored_text_that_lacks_the_floor_title_is_the_old_bill():
    # once the House passes H.R. 185, Congress.gov lists "Epstein Files Transparency Act II" within a day, but GovInfo's
    # newest text can stay the 2025 introduced text (the Responsible Legislating Act) for days
    fx = Path(__file__).parent / "fixtures"
    old = (fx / "BILLS-119hr185ih-head.txt").read_text(encoding="utf-8")
    assert upcoming.text_lacks_floor_title("Epstein Files Transparency Act II", old)
    assert not upcoming.text_lacks_floor_title("Responsible Legislating Act", old)
    # H.R. 5267's short title starts at character 4,121 of its reported text
    franchise = (fx / "BILLS-119hr5267rh-head.txt").read_text(encoding="utf-8")
    assert not upcoming.text_lacks_floor_title("American Franchise Act", franchise)
    assert not upcoming.text_lacks_floor_title("Anything", "")


# ---------------------------------------------------------------- a floor bill's title: the schedule's over a stale display title

def test_floor_line_title_prefers_the_schedules_title_when_it_differs():
    # H.R. 5334: Congress.gov's display title stayed "SEED Act" (Aug 7 - Sep 19, 2026) after its text changed
    assert upcoming.floor_line_title("SEED Act", "Lindsey O. Graham Sanctioning Russia and Iran Act of 2026") == \
        "Lindsey O. Graham Sanctioning Russia and Iran Act of 2026"


def test_floor_line_title_keeps_the_display_title_when_they_match():
    # same title_key: curly vs straight quote, a trailing year, ", as amended" stripped by congress.floor_title
    assert upcoming.floor_line_title("Tyler's Law", "Tyler’s Law") == "Tyler's Law"
    assert upcoming.floor_line_title("SHARE Act of 2026", "SHARE Act") == "SHARE Act of 2026"


def test_floor_line_title_does_not_swap_in_an_official_floor_title():
    # H.R. 1669 is scheduled by its official title (Nov 30, 2026), which is also its display title; the short
    # display title here is made up, to show that an official floor title never replaces one
    long_ = "To amend the Public Health Service Act to reauthorize the Stop, Observe, Ask, and Respond to Health and Wellness Training Program"
    assert upcoming.floor_line_title("SOAR to Health and Wellness Reauthorization Act", long_) == \
        "SOAR to Health and Wellness Reauthorization Act"
    assert upcoming.floor_line_title(long_, long_) == long_


def test_floor_line_title_with_one_side_missing():
    assert upcoming.floor_line_title("", "Stop Insider Trading Act") == "Stop Insider Trading Act"
    assert upcoming.floor_line_title("Stop Insider Trading Act", "") == "Stop Insider Trading Act"
    assert upcoming.floor_line_title(None, None) == ""


def test_an_act_added_to_a_bill_that_kept_its_name_is_named_too():
    """H.R. 2290, Congress.gov's titles on Jan 1, 2027: one Dec 30 email called it the Pandemic and All-Hazards
    Preparedness and Response Act, the other the World War II Women's Memorial Location Act."""
    from congress_common import upcoming
    ww2, pan, hc = ("World War II Women's Memorial Location Act", "Pandemic and All-Hazards Preparedness and Response Act of 2026",
                    "Health Care Extenders and Improvement Act")
    part = "Short Titles for portions of this bill from ENR (Enrolled) bill text"
    rows = [{"title": pan, "type": part, "version": "ENR"}, {"title": ww2, "type": "Short Titles from ENR (Enrolled) bill text", "version": "ENR"},
            {"title": hc, "type": part, "version": "ENR"},
            {"title": pan, "type": "Short Title(s) from Engrossed Amendment House for portions of this bill", "version": "EAH"},
            {"title": hc, "type": "Short Title(s) from Engrossed Amendment House for portions of this bill", "version": "EAH"},
            {"title": ww2, "type": "Display Title", "version": None}, {"title": ww2, "type": "Short Title(s) as Introduced", "version": "IH"}]
    both = f"{ww2} (now includes the {pan})"
    for held in ("enr", "eah"):                 # the tracker held one text, the Congress emails the other
        assert upcoming.title_for_text(ww2, rows, f"BILLS-119hr2290{held}") == both
    assert upcoming.carries(both) and not upcoming.carries(ww2)
    assert upcoming.title_for_text(ww2, rows, "BILLS-119hr2290ih") == ww2       # described from the memorial bill's text
    # a bill amended under its own name carries nothing (H.R. 7613, the ROTOR Act)
    rotor = [{"title": "ROTOR Act", "type": "Short Titles from ENR (Enrolled) bill text", "version": "ENR"},
             {"title": "ROTOR Act", "type": "Short Title(s) from Engrossed Amendment Senate bill text", "version": "EAS"},
             {"title": "ALERT Act", "type": "Short Title(s) as Introduced", "version": "IH"}]
    assert upcoming.title_for_text("ROTOR Act", rotor, "BILLS-119hr7613enr") == "ROTOR Act"
    # S. 4668: the amendment names only parts, so the bill keeps its name
    sports = [{"title": "IGNITE HBCU Excellence Act", "type": "Short Title(s) from Engrossed Amendment House for portions of this bill", "version": "EAH"},
              {"title": "Protect College Sports Act of 2026", "type": "Short Title(s) as Introduced", "version": "IS"}]
    assert upcoming.title_for_text("Protect College Sports Act of 2026", sports, "BILLS-119s4668eah") \
        == "Protect College Sports Act of 2026 (now includes the IGNITE HBCU Excellence Act)"
