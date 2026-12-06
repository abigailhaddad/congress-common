# congress-common

Code shared by the Congress emails in the [Federal Data Stories](https://data-stories.abigailhaddad.com/) newsletter:
[congress-ai-weekly](https://github.com/abigailhaddad/congress-ai-weekly) (AI news in Congress, Federal workforce in
Congress) and [tracker-weekly](https://github.com/abigailhaddad/tracker-weekly) (Jones Act, Paperwork Reduction Act, Privacy Act).
Each pins it by commit.

- `upcoming.py`: Coming up. Committee meetings in the next 10 days and bills on the House floor schedule, fetched
  live, re-checked before a send, one line each, and the record for the full list.
- `committees.py`: short committee names ("House Oversight", "Senate HELP") for every committee on Congress.gov's
  119th-Congress list; `checks/build_committees.py` drafts the table.
- `actions.py`: Congress.gov action text in plain English, one short form for every email ("Approved by Senate Commerce").
- `checks.py`: the description rules (word limit, numbers and names in the source, no unnamed office, a law named
  rather than cited by section number, acronyms spelled out unless familiar, no restated title, no official "A bill
  to ..." titles).
- `record.py`: the Congressional Record from GovInfo: the days with a Record (and gaps in its issue numbers, a day
  not posted yet), every section of a day with its text and members, boilerplate sections, who is speaking at a point
  in a section, and keyword patterns that match across the Record's line breaks. Used by tracker-weekly
  and, for `speaker_at`, congress-ai-weekly (one copy, with every guard).
- `subject.py` (model, prompt, lengths and word lists in `subject.yaml`): the email subject, with no date: the topic's
  readable name and a short version of the edition's top item. One cheap model call sees the top item's text only and
  writes three options; the first that fits and passes the checks is used (its numbers, dollar figures and names are
  in the top item; "would" and "plans to" are kept; no "law", "passes" or "signed" the top item does not say; no
  date), otherwise the top item's own words (no ellipsis, no agency frame; a bill's number and what happened, or the number alone). No top item: the name alone. Pass the run's `topic_mail.LLMCheck` as `write(..., llm=llm)`: a call that fails (after retries: outage, overload, credit balance too low) is recorded there, which holds a send; a failed subject call is a model API failure, not an upstream item failure (the fallback subject is still used for the draft). Also used by
  [federal-register](https://github.com/abigailhaddad/federal-register).
- `markdown.py`, `congress.py`, `http.py`: Markdown escaping, Congress.gov and House floor fetchers.
- `text.yaml` (read by `text.py`): every word this package writes into the emails: the action lines and Coming up.
  Edit the words there; `tests/test_text.py` fails if one is also typed into the code. The footer line is
  [topic-mail](https://github.com/abigailhaddad/topic-mail)'s `footer()`.

Tests: `pip install -e ".[test]" && pytest`.

License: MIT.
