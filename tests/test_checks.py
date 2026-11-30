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


def test_descriptions_name_laws_offices_and_bodies_not_numbers():
    # transparency, Nov 16, 2026: "from disclosure under section 552(b)(4) of title 5"
    src = ("Information submitted is exempt from disclosure under section 552(b)(4) of title 5, United States Code. "
           "The Director of the Congressional Budget Office shall estimate savings. Section 7 of the Endangered Species "
           "Act (16 U.S.C. 1536). The Commission (Federal Power Act) chairman may pay.")
    ok = lambda s, title="X": checks.check_summary(s, src, title)  # noqa: E731
    r = ok("Exempts customer information from disclosure under section 552(b)(4) of title 5.")
    assert not r[0] and "Freedom of Information" in r[1]
    assert ok("Exempts customer information from release under the Freedom of Information Act.")[0]   # cited by section
    assert not checks.check_summary("Exempts records from the Freedom of Information Act.", "records", "X")[0]  # no cite
    assert ok("Waives consultation under section 7 of the Endangered Species Act for general permits.")[0]
    assert ok("Waives Endangered Species Act section 7 consultation for general permits.")[0]   # law, then section
    assert not ok("Waives section 7 consultation for general permits.")[0]
    assert not ok("Explains section 2107 requiring data centers to pay costs.")[0]
    assert not ok("Covers federal employees under title 5 chapter 63.")[0]
    # Nov 16: "so the director ... scores", "the commission created under the Federal Power Act"
    assert "CBO's director" in ok("Amends the budget law so the director scores preventive health savings.")[1]
    assert ok("Amends the budget law so CBO's director scores preventive health savings.")[0]
    assert not ok("Lets the chairman of the commission pay career appointees more.")[0]
    assert ok("Lets FERC's chairman pay career appointees more.")[0]
    assert checks.check_summary("Creates a CISA pilot program and sets the program's pay.", "CISA pilot program pay",
                                "X")[0]                                    # named just before
    assert ok("Lets the director of the Congressional Budget Office estimate savings.")[0]


def test_acronyms_are_spelled_out_unless_known_in_the_title_or_a_bill_name():
    src = "BAAJA changes NEPA. IIJA funding. NO FAKES Act. FAST-41 claims."
    ok = lambda s, title="X": checks.check_summary(s, src, title)  # noqa: E731
    assert "BAAJA" in ok("Floor speech explaining BAAJA's NEPA changes.")[1]   # permitting, Nov 19, 2026
    assert not ok("Notes infrastructure awards, including IIJA funding.")[0]
    assert ok("Urges passing the NO FAKES Act.")[0]
    assert ok("Limits FAST-41 claims.")[0]
    assert ok("Explains the BAAJA permitting changes.", "BAAJA explained")[0]


def test_a_retry_is_told_to_keep_the_word_limit_and_chips_counts_for_section_9901():
    # Nov 16 test of the rules: two retries named the law and ran to 26 and 27 words
    assert "25 words" in checks.check_summary("Explains section 2107.", "section 2107", "X")[1]
    src = "as defined in section 9901 of the William M. (Mac) Thornberry National Defense Authorization Act"
    assert checks.check_summary("Amends CHIPS definitions for chipmaking tools.", src, "X")[0]   # S. 3301
