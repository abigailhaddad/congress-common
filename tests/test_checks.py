from congress_common import checks


def test_description_must_name_the_office():
    src = "Smithsonian Institution. The Secretary may appoint employees. Federal Communications Commission"
    ok = lambda s: checks.check_summary(s, src, "X")  # noqa: E731
    assert not ok("Lets the Secretary appoint museum employees.")[0]
    assert "does not say which" in ok("Lets the Secretary appoint museum employees.")[1]
    assert ok("Lets the Smithsonian Secretary appoint museum employees.")[0]
    assert ok("Lets the Secretary of the Smithsonian appoint museum employees.")[0]
    assert not ok("Lets the Commission set rates.")[0]
    assert ok("Lets the Federal Communications Commission set rates.")[0]
    assert not ok("Bars ownership of data centers, with Commission waivers.")[0]
    assert ok("Lets the Smithsonian Secretary hire staff, with Secretary-set pay.")[0]   # named earlier in the sentence


def test_numbers_names_word_limit_and_restated_title():
    src = "The Office of Personnel Management shall pay 110 percent of the rate."
    assert checks.check_summary("Lets OPM pay 110 percent of the rate.", src, "Pay Act")[0]       # OPM expanded
    assert "number 120" in checks.check_summary("Lets OPM pay 120 percent.", src, "Pay Act")[1]
    assert "'Treasury'" in checks.check_summary("Lets Treasury pay 110 percent.", src, "Pay Act")[1]
    assert "max 25" in checks.check_summary(" ".join(["word"] * 26), src, "Pay Act")[1]
    assert "repeats the title" in checks.check_summary("Federal Pay Fairness.", "Federal Pay Fairness", "Federal Pay Fairness Act")[1]
    assert checks.check_summary("Federal Pay Fairness.", "Federal Pay Fairness", "To amend title 5 on federal pay fairness")[0]
    assert checks.check_summary("Federal Pay Fairness.", "Federal Pay Fairness", "Federal Pay Fairness Act", "meeting")[0]


def test_adds_to_short_title_and_tracker_unnamed():
    assert not checks.adds_to("Holds oversight hearings on United States export controls.",
                              "Oversight hearing on United States export controls")
    assert checks.adds_to("Examines how Commerce is spending CHIPS Act manufacturing funds and plant delays.",
                          "Hearing on CHIPS Act implementation")
    assert checks.short_title({"title": "A bill to amend title 5"}) == ""
    assert checks.short_title({"title": "Workers Act"}) == "Workers Act"
    assert checks.UNNAMED_THE.search("exempts the Secretary") and not checks.UNNAMED_THE.search("the Secretary of Energy")
    assert checks.quote_ok("“the Secretary may appoint employees”", "The Secretary may appoint employees. More.") is False
    assert checks.quote_ok("Secretary may appoint employees without regard", "The Secretary may appoint employees without regard.")
