from congress_common.upcoming import dedupe_joint


def m(i, title, status="Scheduled", date="2026-12-02"):
    return {"kind": "meeting", "id": i, "title": title, "date": date, "status": status}


def test_a_canceled_twin_with_curly_quotes_is_dropped_when_the_live_hearing_is_there():
    live = m("119619", "“Defend, Detect, Disclose: Responding to AI-Enabled Cyber Incidents”")
    twin = m("119610", '"Defend, Detect, Disclose: Responding to AI-Enabled Cyber Incidents"', "Canceled")
    for order in ([live, twin], [twin, live]):
        out = dedupe_joint(order)
        assert [x["id"] for x in out] == ["119619"] and not out[0].get("joint")


def test_a_canceled_hearing_with_no_live_twin_stays_and_joint_hearings_still_merge():
    assert [x["id"] for x in dedupe_joint([m("1", "Budget", "Canceled")])] == ["1"]
    out = dedupe_joint([m("1", "AI and jobs"), m("2", "AI  and Jobs")])
    assert [x["id"] for x in out] == ["1"] and out[0]["joint"] is True
    assert len(dedupe_joint([m("1", "AI and jobs"), m("2", "AI and jobs", date="2026-12-03")])) == 2
