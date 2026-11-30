"""The Congressional Record reader: the day listing, a day's sections, boilerplate, speakers and line-wrapped hits."""
import datetime as dt
import io
import re
import zipfile

from congress_common import http, record

D = dt.date(2026, 11, 18)
PKG = "CREC-2026-11-18"
MODS = f"""<mods xmlns="http://www.loc.gov/mods/v3">
<relatedItem ID="id-{PKG}-pt1-PgH6270"><titleInfo><title>SETTLEMENT AGREEMENT INFORMATION DATABASE ACT OF 2026</title></titleInfo>
<identifier type="congressional record citation">172 Cong. Rec. H6270</identifier>
<extension><granuleClass>HOUSE</granuleClass>
<congMember bioGuideId="C001" party="R" state="KY" chamber="H" role="SPEAKING"><name type="parsed">Mr. COMER</name>
<name type="authority-fnf">James Comer</name></congMember></extension></relatedItem>
<relatedItem ID="id-{PKG}-pt1-PgH6200"><titleInfo><title>ADDITIONAL COSPONSORS</title></titleInfo>
<extension><granuleClass>HOUSE</granuleClass></extension></relatedItem>
</mods>"""
SPEECH = """<html><body><pre>
  Mr. COMER. Madam Speaker, I move to suspend the rules and pass the bill
(H.R. 7934), which borrows the definition in the Paperwork
Reduction Act.
       The text printed: section 3502 of title 44, United States Code.
</pre></body></html>"""


def zipped() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(f"{PKG}/mods.xml", MODS)
        z.writestr(f"{PKG}/html/{PKG}-pt1-PgH6270.htm", SPEECH)
        z.writestr(f"{PKG}/html/{PKG}-pt1-PgH6200.htm", "<pre>H.R. 7934: Mr. SMITH.</pre>")
    return b.getvalue()


def test_parse_zip_reads_sections_titles_and_members():
    gs = {g["granule_id"]: g for g in record.parse_zip(zipped(), D)}
    g = gs[f"{PKG}-pt1-PgH6270"]
    assert g["title"].startswith("SETTLEMENT AGREEMENT") and g["granule_class"] == "HOUSE" and g["date"] == "2026-11-18"
    assert g["members"][0]["name"] == "James Comer" and g["cite"] == "172 Cong. Rec. H6270"
    assert g["url"] == f"https://www.govinfo.gov/app/details/{PKG}/{PKG}-pt1-PgH6270"
    assert "<pre>" not in g["text"]


def test_boilerplate_sections_are_named_not_dropped_silently():
    gs = {g["granule_id"]: g for g in record.parse_zip(zipped(), D)}
    assert record.skip_reason(gs[f"{PKG}-pt1-PgH6200"]) == "additional cosponsors"
    assert record.skip_reason(gs[f"{PKG}-pt1-PgH6270"]) is None
    assert record.skip_reason({"granule_id": f"{PKG}-pt1-PgD1100", "title": "Daily Digest"}) == "Daily Digest"
    assert record.skip_reason({"granule_id": f"{PKG}-FrontMatter", "title": ""}) == "front matter"


def test_loosened_patterns_match_across_line_breaks():
    text = SPEECH
    strict = re.compile("paperwork reduction act", re.I)
    loose = re.compile(record.loosen("paperwork reduction act"), re.I)
    assert not strict.search(text) and loose.search(text)
    assert record.loosen("46 u\\.?s\\.?c\\.? (?:§+ ?)?55102") == "46\\s+u\\.?s\\.?c\\.?\\s+(?:§+\\s*)?55102"
    assert re.search(record.loosen("46 u\\.?s\\.?c\\.? (?:§+ ?)?55102"), "46 U.S.C. §55102", re.I)
    assert record.loosen("a\\ b") == "a\\ b"                       # an escaped space stays as written
    hs = record.hits(text, [loose, re.compile(record.loosen("section 3502 of title 44"), re.I)])
    assert [h[2].split()[0] for h in hs] == ["Paperwork", "section"]


def test_speaker_and_printed_text():
    g = {g["granule_id"]: g for g in record.parse_zip(zipped(), D)}[f"{PKG}-pt1-PgH6270"]
    spoken = g["text"].index("Paperwork")
    printed = g["text"].index("section 3502")
    who, indented = record.speaker_at(g, spoken)
    assert who["name"] == "James Comer" and not indented
    who, indented = record.speaker_at(g, printed)
    assert who["name"] == "James Comer" and indented          # indented: printed in the Record, not spoken


def test_issue_listing_pages_and_finds_gaps(monkeypatch):
    pages = {"*": {"packages": [{"packageId": "CREC-2026-11-17", "dateIssued": "2026-11-17", "title": "Congressional Record "
                                 "Volume 172, Issue 174, (November 17, 2026)", "lastModified": "x"},
                                {"packageId": "CREC-2026-11-17-pt1", "dateIssued": "2026-11-17", "title": "not a day"}],
                   "nextPage": "https://api.govinfo.gov/published/2026-11-16/2026-11-22?offsetMark=AoJ%2Bnext&pageSize=100"},
             "AoJ+next": {"packages": [{"packageId": "CREC-2026-11-19", "dateIssued": "2026-11-19",
                                        "title": "Congressional Record Volume 172, Issue 176, (November 19, 2026)"}],
                          "nextPage": None}}
    monkeypatch.setattr(http, "get", lambda url, params, key: pages[params["offsetMark"]])
    got = record.issues(dt.date(2026, 11, 16), dt.date(2026, 11, 22))
    assert [(x["date"].day, x["issue"]) for x in got] == [(17, 174), (19, 176)]
    assert record.missing_issues(got) == [175]
    assert record.days(dt.date(2026, 11, 16), dt.date(2026, 11, 22)) == [dt.date(2026, 11, 17), dt.date(2026, 11, 19)]
    assert record.missing_issues([]) == []


def test_fill_member_from_the_one_current_member():
    ms = [{"surname": "McClain Delaney", "name": "April McClain Delaney", "party": "D", "state": "MD", "chamber": "H",
           "bioguide": "M001232"}, {"surname": "Smith", "name": "Jason Smith", "party": "R", "state": "MO", "chamber": "H",
                                    "bioguide": "S1"}, {"surname": "Smith", "name": "Adam Smith", "party": "D", "state": "WA",
                                                        "chamber": "H", "bioguide": "S2"}]
    got = record.fill_member({"parsed": "Mrs. McCLAIN DELANEY", "chamber": "H"}, ms)
    assert got["name"] == "April McClain Delaney" and got["state"] == "MD"
    assert record.fill_member({"parsed": "Mr. SMITH", "chamber": "H"}, ms).get("name") is None      # two Smiths
    assert record.fill_member({"parsed": "Mr. SMITH of Washington", "chamber": "H"}, ms)["name"] == "Adam Smith"


def test_the_chair_ends_a_members_remarks():
    text = ("  Mr. BARRASSO. Madam President, I ask unanimous consent that the \nSenate proceed to S. \n3923.\n"
            "  The PRESIDING OFFICER. The clerk will report the bill by title.\n"
            "  The bill (S. 3923), as amended, was ordered to be engrossed.\n")
    g = {"text": text, "members": [{"bioguide": "B1", "parsed": "Mr. BARRASSO", "name": "John Barrasso", "role": "SPEAKING"}]}
    assert record.speaker_at(g, text.index("3923"))[0]["name"] == "John Barrasso"
    assert record.speaker_at(g, text.index("The bill")) == (None, False)
