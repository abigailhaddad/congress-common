from congress_common import actions


def act(date, text="Referred to committee."):
    return {"date": date, "text": text}


# --- tracker-weekly style (actions.py), its tests moved unchanged ---------------------------------------

def test_one_passage_listed_seven_ways_is_one_line_and_procedure_is_dropped():
    raw = ["Considered under suspension of the rules. (consideration: CR H6270-6273)",
           "DEBATE - The House proceeded with forty minutes of debate on H.R. 7934.",
           "Motion to reconsider laid on the table Agreed to without objection.",
           "Mr. Palmer moved to suspend the rules and pass the bill.",
           "On motion to suspend the rules and pass the bill Agreed to by voice vote. (text: CR H6270-6271)",
           "Passed/agreed to in House: On motion to suspend the rules and pass the bill Agreed to by voice vote. (text: CR H6270-6271)"]
    acts = [act("2026-11-18", t) for t in raw] + [act("2026-11-19", "Received in the Senate.")]
    assert actions.lines(acts, "hr") == [("2026-11-18", "Passed the House by voice vote"), ("2026-11-19", "Received in the Senate")]


def test_committee_approval_report_and_calendar_become_one_line():
    acts = [dict(act("2026-11-18", "Committee on Commerce, Science, and Transportation. Ordered to be reported with an "
                     "amendment in the nature of a substitute favorably."), committees=["Commerce, Science, and Transportation Committee"]),
            act("2026-11-20", "Committee on Commerce, Science, and Transportation. Reported by Senator Cruz with an amendment "
                "in the nature of a substitute. Without written report."),
            act("2026-11-20", "Placed on Senate Legislative Calendar under General Orders. Calendar No. 724.")]
    assert actions.lines(acts, "s") == [("2026-11-18", "Approved by Senate Commerce, with changes")]


def test_introduction_and_referral_merge_and_at_most_two_lines():
    acts = [act("2026-11-10", "Introduced in House"),
            dict(act("2026-11-10", "Referred to the House Committee on Transportation and Infrastructure."),
                 committees=["Transportation and Infrastructure Committee"])]
    assert actions.lines(acts, "hr") == [("2026-11-10", "Introduced and sent to House Transportation and Infrastructure")]
    more = acts + [act("2026-11-12", "Passed/agreed to in House: On passage Passed by the Yeas and Nays: 400 - 20 (Roll no. 9)."),
                   act("2026-11-13", "Received in the Senate."), act("2026-11-14", "Became Public Law No: 119-99.")]
    assert actions.lines(more, "hr") == [("2026-11-12", "Passed the House, 400–20"), ("2026-11-14", "Became law (Public Law 119-99)")]
    assert actions.plain(act("2026-11-12", "On motion that the House disagree to the Senate amendment, and agree to a "
                             "conference Agreed to without objection.")) is None


def test_procedure_only_week_still_shows_one_line():
    acts = [act("2026-11-20", "Placed on Senate Legislative Calendar under General Orders. Calendar No. 724.")]
    assert actions.lines(acts, "s") == [("2026-11-20", "Placed on the calendar")]


# --- cases from congress-ai-weekly's translator, in the same short form ----------------------------------

def test_actions_in_plain_english():
    p = lambda t, bt="", **kw: (actions.plain({"text": t, **kw}, bt) or (None, None))[1]  # noqa: E731
    assert p("Passed Senate without amendment by Unanimous Consent. (consideration: CR S5701; text: CR S5701)") == "Passed the Senate by unanimous consent"
    assert p("Passed Senate with an amendment by Yea-Nay Vote. 62 - 33. Record Vote Number: 270.") == "Passed the Senate with changes, 62–33"
    assert p("Passed/agreed to in Senate: Passed Senate with an amendment by Yea-Nay Vote. 62 - 33.") == "Passed the Senate with changes, 62–33"
    assert p("Cloture on the measure invoked in Senate by Yea-Nay Vote. 65 - 31. Record Vote Number: 268. (CR S5736)") == "Senate voted 65–31 to end debate"
    assert actions.plain({"text": "Cloture on the measure invoked in Senate by Yea-Nay Vote. 65 - 31."})[0] == 0   # not in a bill's list
    assert p("Committee on Commerce, Science, and Transportation. Ordered to be reported with an amendment in the nature of a "
             "substitute favorably.", "hr") == "Approved by Senate Commerce, with changes"
    assert p("Reported (Amended) by the Committee on Education and Workforce. H. Rept. 119-887.", "hr") == \
        "Reported by House Education and Workforce (H. Rept. 119-887)"
    assert p("Ordered to be Reported by Unanimous Consent.", committee="Natural Resources Committee", committee_code="hsii00") == \
        "Approved by House Natural Resources"
    assert p("Referred to the House Committee on Oversight and Government Reform.", "hr",
             committees=["Oversight and Government Reform Committee"]) == "Sent to House Oversight"
    assert p("On motion to suspend the rules and pass the bill, as amended Agreed to by voice vote. (text: CR H6262-6264)") == "Passed the House by voice vote"
    assert p("Resolution agreed to in Senate without amendment and with a preamble by Unanimous Consent.") == "Agreed to in the Senate by unanimous consent"
    # the formal notice of the other chamber's vote: a line of its own (H.R. 2347's only action the week of Nov 23,
    # 2026; it sat under "Bills that moved" with nothing under it), significance 0 so a bill's list leaves it out
    assert p("Message on Senate action sent to the House.") == "Senate formally notified the House of its action on the bill"
    assert actions.plain({"text": "Message on House action sent to the Senate."}, "s") == (
        0, "House formally notified the Senate of its action on the bill")
    assert actions.lines([{"date": "2026-11-20", "text": "Passed Senate with an amendment by Unanimous Consent."},
                          {"date": "2026-11-24", "text": "Message on Senate action sent to the House."}], "hr") == [
        ("2026-11-20", "Passed the Senate with changes by unanimous consent")]
    assert actions.lines([{"date": "2026-11-24", "text": "Message on Senate action sent to the House."}], "hr") == [
        ("2026-11-24", "Senate formally notified the House of its action on the bill")]
    assert p("Motion by Senator Thune to commit to Senate Committee on Finance with instructions (SA 6888) fell when cloture was invoked.") is None
    assert actions.dropped({"text": "Message on Senate action sent to the House."})
    assert not actions.dropped({"text": "Some new kind of action (consideration: CR S1). Calendar No. 12."})
    assert actions.raw_line({"text": "Some new kind of action (consideration: CR S1). Calendar No. 12."}) == "Some new kind of action"
    assert actions.rank("Became Public Law No: 119-1.") == 100


def test_unknown_committee_keeps_its_name():
    assert actions.plain({"text": "Referred to the Committee on Something New."}, "s")[1] == "Sent to Senate Something New"


def test_without_amendment_is_not_with_changes():
    t = "Committee on Commerce, Science, and Transportation. Ordered to be reported without amendment favorably."
    assert actions.plain({"text": t, "committees": ["Commerce, Science, and Transportation Committee"]}, "s")[1] == \
        "Approved by Senate Commerce"


def test_accepting_the_other_chambers_changes_ranks_as_passage():
    # H.R. 2347 cleared Congress on Dec 1, 2026 this way; it ranked 10 (as nothing), below a committee report
    for t in ("On motion that the House agree to the Senate amendment Agreed to by the Yeas and Nays: 249 - 176 (Roll no. 332).",
              "Resolving differences -- House actions: On motion that the House agree to the Senate amendment Agreed to by "
              "the Yeas and Nays: 249 - 176 (Roll no. 332).",
              "Resolving differences -- Senate actions: Senate concurred in the House amendment by Yea-Nay Vote. 60 - 38."):
        assert actions.rank(t) == 90, t
    for t in ("On motion that the House agree to the Senate amendment with an amendment Agreed to by voice vote.",
              "Senate concurred in the House amendment with an amendment (SA 101) by Unanimous Consent.",
              "On motion that the House agree to the Senate amendment Failed by the Yeas and Nays: 200 - 220.",
              "Mr. Westerman moved that the House agree to the Senate amendment."):
        assert actions.rank(t) < 90, t


def test_clearing_line_has_the_vote_and_postponed_proceedings_is_quiet():
    # H.R. 2347, Dec 1, 2026: the line said "House accepted the Senate's changes" with no tally, and the chair's
    # postponed voice vote showed under it as Congress.gov wrote it
    vote = "On motion that the House agree to the Senate amendment Agreed to by the Yeas and Nays: 249 - 176 (Roll no. 332)."
    assert actions.plain({"text": vote}, "hr")[1] == "House accepted the Senate's changes, 249–176"
    assert actions.plain({"text": "Senate concurred in the House amendment by Unanimous Consent."}, "s")[1] == \
        "Senate accepted the House's changes by unanimous consent"
    pp = ("POSTPONED PROCEEDINGS - At the conclusion of debate on H.R. 2347, the Chair put the question on agreeing to "
          "the Senate amendment and by voice vote, announced the ayes had prevailed. Mr. Huffman demanded the yeas and nays "
          "and the Chair postponed further proceedings until a time to be announced.")
    assert actions.dropped({"text": pp})
    assert [l for _, l in actions.lines([{"date": "2026-12-01", "text": pp}, {"date": "2026-12-01", "text": vote}], "hr")] == [
        "House accepted the Senate's changes, 249–176"]


def test_dec_1_2026_floor_lines():
    p = lambda t: actions.plain({"text": t}, "hr")
    assert p("On motion to suspend the rules and pass the bill, as amended Agreed to by the Yeas and Nays: (2/3 required): "
             "419 - 4 (Roll no. 333).")[1].endswith(", 419–4")
    for t in ("At the conclusion of debate, the Yeas and Nays were demanded and ordered. Pursuant to the provisions of clause 8, "
              "rule XX, the Chair announced that further proceedings on the motion would be postponed.",
              "At the conclusion of debate, the chair put the question on the motion to suspend the rules. Mr. Grothman objected "
              "to the vote on the grounds that a quorum was not present. Further proceedings on the motion were postponed. "
              "The point of no quorum was considered as withdrawn."):
        assert actions.dropped({"text": t}), t
    assert p("Rules Committee Resolution H. Res. 1679 Reported to House. Rule provides for consideration of H.R. 11142, "
             "H.R. 3495 and H.R. 5267.")[1] == "House Rules Committee set the terms for floor debate (H. Res. 1679)"


def test_failed_cloture_says_it_failed_and_reconsider_motion_is_dropped():
    """H.R. 2913, Dec 9, 2026: the nuclear email read "Senate voted 45–50 to end debate" for a vote that failed, then
    printed "Motion by Senator Thune to reconsider the vote by which cloture ... was not invoked" as Congress.gov wrote it."""
    p = lambda t: (actions.plain({"text": t}) or (None, None))[1]  # noqa: E731
    failed = "Cloture on the motion to proceed to the measure not invoked in Senate by Yea-Nay Vote. 45 - 50. Record Vote Number: 300. (CR S6089)"
    assert p(failed) == "Senate vote to end debate failed, 45–50"
    assert "voted 45–50 to end debate" not in (p(failed) or "")
    assert p("Cloture on the motion to proceed to the measure invoked in Senate by Yea-Nay Vote. 65 - 31.") == "Senate voted 65–31 to end debate"
    reconsider = ("Motion by Senator Thune to reconsider the vote by which cloture on the motion to proceed to the measure was "
                  "not invoked (Record Vote No. 300) entered in Senate. (CR S6089-6090)")
    assert p(reconsider) is None
    assert actions.dropped({"text": reconsider})
    lines = actions.lines([{"date": "2026-12-09", "text": reconsider}, {"date": "2026-12-09", "text": failed}], "hr")
    assert lines == [("2026-12-09", "Senate vote to end debate failed, 45–50")], lines


RECONSIDER_S4784 = ("Motion by Senator Thune to reconsider the vote (Record Vote No. 195) by which cloture was not invoked on the "
                    "motion to proceed to the measure agreed to in Senate by Voice Vote.")


def test_a_week_of_nothing_but_bookkeeping_gives_no_line():
    """S. 4784, Dec 20, 2026: its only action of the week was a motion to reconsider, and both tracker emails of Dec 23
    printed it as Congress.gov wrote it. A lone formal notice still gets its plain line (H.R. 2347, Nov 24, 2026)."""
    assert actions.lines([{"date": "2026-12-20", "text": RECONSIDER_S4784}], "s") == []
    notice = [{"date": "2026-11-24", "text": "Message on Senate action sent to the House."}]
    assert actions.lines(notice, "hr") == [("2026-11-24", "Senate formally notified the House of its action on the bill")]


def test_one_chamber_taking_up_the_others_changes_is_plain():
    """H.R. 2290 and H.R. 6703, Dec 14-20, 2026, as Congress.gov wrote them. "Resolving differences -- House actions: ..."
    went out word for word in the workforce email of Dec 23."""
    p = lambda t: actions.plain({"text": t}, "hr")[1]  # noqa: E731
    back = "House agreed to Senate amendments with amendments pursuant to H. Res. 1697"
    assert p("Resolving differences -- House actions: " + back) == p(back + " (consideration: CR H7072-7113, H7146; text: CR H7072-7108)") \
        == "House accepted the Senate's changes and added its own"
    assert p("Resolving differences -- Senate actions: Senate agreed to the House amendments to Senate amendment to H.R. 6703 by "
             "Unanimous Consent.") == "Senate accepted the House's changes by unanimous consent"
    assert p("Senate agreed to the House amendments to Senate amendments 1 and 3 to H.R. 2290 by Voice Vote.") \
        == "Senate accepted the House's changes by voice vote"
    assert actions.rank(back) < actions.rank("Senate agreed to the House amendment to S. 4631 by Unanimous Consent.") \
        < actions.rank("Presented to President.")


def test_a_defeat_outranks_the_steps_before_the_vote_but_not_passage():
    lost = ("Failed of passage/not agreed to in House On motion to suspend the rules and pass the bill Failed by the Yeas and Nays: "
            "(2/3 required): 205 - 216 (Roll no. 366).")
    won = "Passed/agreed to in House: On motion to suspend the rules and pass the bill Agreed to by voice vote."
    assert actions.rank("DEBATE - The House resumed debate on H.R. 11244.") < actions.rank(lost) < actions.rank(won)
