import json
import re
from pathlib import Path

from congress_common import committees


def test_committee_table_covers_congress_gov_list_and_every_entry_shortens():
    listed = json.loads((Path(__file__).parent / "fixtures/committees-119.json").read_text())
    table = {r[0]: r for r in committees.TABLE}
    assert {r["code"] for r in listed} == set(table)                  # every top-level committee, and nothing else
    for r in listed:
        assert table[r["code"]][1:3] == (r["chamber"], r["name"])
    for code, chamber, name, short in committees.TABLE:
        meeting_name = re.sub(r" Committee$", "", name)
        meeting_name = meeting_name if chamber == "Joint" else f"{chamber} {meeting_name}"
        assert committees.short(meeting_name) == (short, False), meeting_name
        assert committees.short(f"{meeting_name} Subcommittee on Oversight") == (short, True), meeting_name
        assert committees.short(f"{chamber} {name}") == (short, False), name
    expect = {"House Ways and Means": "House Ways and Means", "House Energy and Commerce": "House Energy and Commerce",
              "House Education and Workforce": "House Education and Workforce",
              "House Oversight and Government Reform": "House Oversight", "Senate Aging (Special)": "Senate Aging",
              "Senate Intelligence (Select)": "Senate Intelligence",
              "Senate Health, Education, Labor, and Pensions": "Senate HELP",
              "Senate Commerce, Science, and Transportation": "Senate Commerce",
              "House Judiciary Select Subcommittee to Investigate the Remaining Questions Surrounding January 6, 2021":
                  "House Judiciary"}
    for name, short in expect.items():
        assert committees.short(name)[0] == short, name


def test_committee_curly_apostrophe():
    assert committees.short("House Veterans’ Affairs") == ("House Veterans' Affairs", False)


def test_unknown_committee_shown_in_full():
    name = "House Select Committee on Something New, Created Next Year"
    assert committees.short(name) == (name, False)
    assert committees.short("Judiciary Subcommittee on Courts") == ("Judiciary Subcommittee on Courts", False)
