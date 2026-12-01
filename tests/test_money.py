"""2026-11-30 (billions to one decimal: 2026-12-01): the newsletter rounding rule for dollar amounts (money.py), and check_summary accepting a source amount
rounded by it while refusing a differently rounded one."""
from congress_common import checks, money


def test_rule_boundaries():
    cases = {4.7e6: "$4.7 million", 5e6: "$5 million", 9.94e6: "$9.9 million", 9.95e6: "$10 million",
             10e6: "$10 million", 10.4e6: "$10 million", 10.5e6: "$11 million", 135.6e6: "$136 million",
             315.7e6: "$316 million", 999.4e6: "$999 million", 999.5e6: "$1 billion", 999.6e6: "$1 billion",
             1.05e9: "$1.1 billion", 1.005e9: "$1 billion", 1.2e9: "$1.2 billion", 1_533_124_563: "$1.5 billion",
             63.55e9: "$63.6 billion", 264.834e9: "$264.8 billion", 2.2e9: "$2.2 billion", 40e9: "$40 billion",
             -845.2e6: "-$845 million", 4747: "$4,747"}
    for x, want in cases.items():
        assert money.round_money(x) == want, (x, money.round_money(x), want)


def test_rounded_from():
    src = "There is authorized to be appropriated $315,700,000 for fiscal year 2027 and $1.2 billion in total."
    assert money.rounded_from("Authorizes $316 million.", src) == ["$316 million"]
    assert money.rounded_from("Authorizes $316M.", src) == ["$316M"]
    assert money.rounded_from("Authorizes $300 million.", src) == []
    assert money.rounded_from("Authorizes $315.7 million.", src) == []
    assert money.rounded_from("Authorizes $1.5 billion.", "appropriated $1,533,124,563") == ["$1.5 billion"]
    assert money.rounded_from("Authorizes $1.53 billion.", "appropriated $1,533,124,563") == []   # two decimals


def test_check_summary_takes_a_rounded_amount_and_refuses_a_wrong_one():
    src = "There is authorized to be appropriated to the Department of Energy $315,700,000 for fiscal year 2027."
    assert checks.check_summary("Authorizes $316 million for the Department of Energy in fiscal year 2027.", src, "X")[0]
    assert checks.check_summary("Authorizes $315,700,000 for the Department of Energy.", src, "X")[0]
    ok, why = checks.check_summary("Authorizes $300 million for the Department of Energy.", src, "X")
    assert not ok and "300" in why
    ok, why = checks.check_summary("Authorizes $317 million for the Department of Energy.", src, "X")
    assert not ok and "317" in why


def test_receipts_act_150_million():
    """H.R. 11159, RECEIPTS Act (AI, week of Nov 23, 2026): the description said "$150,000,000"; rounded it is
    "$150 million" (or "$150M"), and both pass against the bill's own words."""
    src = ("(1) Authorization.--In addition to amounts otherwise available, there is authorized to be appropriated for "
           "the Department of Defense the following sums: (A) $150,000,000 for the deployment of automation and "
           "artificial intelligence to accelerate the audits of the financial statement of the Department.")
    assert money.round_money(150_000_000) == "$150 million"
    for amt in ("$150 million", "$150M", "$150,000,000"):
        s = f"Authorizes {amt} for the Defense Department to deploy automation and artificial intelligence to speed audits of its financial statements."
        assert checks.check_summary(s, src, "RECEIPTS Act")[0], amt
    for amt in ("$150.0 million", "$0.15 billion", "$15 million"):
        s = f"Authorizes {amt} for the Defense Department to deploy automation and artificial intelligence."
        assert not checks.check_summary(s, src, "RECEIPTS Act")[0], amt
