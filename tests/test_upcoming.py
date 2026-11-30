import datetime as dt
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


def test_due_drops_past_unscheduled_shown_and_joint_duplicates():
    items = [meeting(1, "2026-11-28"), meeting(2, "2026-12-02", status="Canceled"), meeting(3, "2026-12-03"),
             meeting(4, "2026-12-03"), floor(1), floor(2)]
    out = upcoming.due(items, AS_OF, {"119-s-1"})
    assert [x["id"] for x in out] == ["floor-119-s-2", "meeting-senate-3"] and out[1].get("joint")   # by date; floor week first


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
    assert "Michael Tierney to be Assistant Secretary (Office of Accountability and Whistleblower Protection)" in d
