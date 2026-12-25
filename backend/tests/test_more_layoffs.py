"""State registers added on 2026-12-25 and the open archive of WARN notices."""
import io
from datetime import datetime

import pandas as pd
import pytest

from ingestion import erm_fetcher, warn_archive_fetcher as archive, warn_fetcher, warn_state_fetcher as states


def _parse(tmp_path, content, state, write):
    path = str(tmp_path / "warn.csv")
    write(content, path)
    return warn_fetcher.parse_csv(path, state)


def _excel(sheets):
    out = io.BytesIO()
    with pd.ExcelWriter(out) as book:
        for name, rows in sheets.items():
            pd.DataFrame(rows).to_excel(book, sheet_name=name, header=False, index=False)
    return out.getvalue()


def test_california_is_on_a_later_sheet_below_a_title(tmp_path):
    book = _excel({"Index": [["WARN Report Index"]], "Detailed WARN Report ": [
        ["WARN REPORT - 07/01/26", None, None, None, None, None, None, None],
        ["County/Parish", "Notice\nDate", "Processed\nDate", "Effective \nDate", "Company", "Layoff/\nClosure", "No. Of\nEmployees", "Address"],
        ["San Mateo County", "2026-06-26 00:00:00", "2026-07-01 00:00:00", "2026-07-29 00:00:00", "Genentech, Inc.", "Layoff Permanent",
         "103", "1 DNA Way  South San Francisco CA 94080"]]})
    (event,) = _parse(tmp_path, book, "CA", states._excel_to_csv)
    assert (event["company"], event["city"], event["headcount"], event["event_date"]) == (
        "Genentech", "South San Francisco", 103, datetime(2026, 6, 26))
    assert event["location_precision"] == "city"


def test_iowa_has_a_sheet_a_year_and_drafts(tmp_path):
    head = ["Company", "Address", "City", "County", "St", "Notice Type", "Emp #", "Notice Date", "Layoff Date"]
    row = ["Deere", "1 Main St", "Ottumwa", "Wapello", "IA", "Closing", "75", "2025-01-06 00:00:00", "2025-02-07 00:00:00"]
    book = _excel({"2026": [["Iowa WARN Log"], head, row], "2025": [["Iowa WARN Log"], head, ["Acme", *row[1:]]],
                   "Sheet2": [head, ["Draft", *row[1:]]]})
    events = _parse(tmp_path, book, "IA", states._excel_to_csv)
    assert [(e["company"], e["city"], e["headcount"]) for e in events] == [("Deere", "Ottumwa", 75), ("Acme", "Ottumwa", 75)]


def test_pennsylvania_writes_paragraphs(tmp_path):
    notice = "<h4>{}</h4><p>1303 North Plum Street, Lancaster, PA 17602</p><p>COUNTY:&nbsp;Lancaster<br># AFFECTED:&nbsp; 1,075 Nationwide<br>" \
             "EFFECTIVE DATE: 2/15/2027<br>CLOSURE OR LAYOFF: Closing</p>"
    page = "<h2>2026</h2><h3>December</h3>" + "".join(notice.format(f"Firm {i}, LLC") for i in range(25))
    events = _parse(tmp_path, page.encode(), "PA", states._pennsylvania_to_csv)
    assert len(events) == 25
    assert (events[3]["company"], events[3]["city"], events[3]["headcount"], events[3]["event_date"]) == (
        "Firm 3", "Lancaster", 1075, datetime(2026, 12, 1))
    with pytest.raises(ValueError, match="layout"):
        states._pennsylvania_to_csv(b"<p>Under maintenance</p>", str(tmp_path / "x.csv"))


HEAD = "employer,employer_canonical,city,state,employees,notice_date,effective_date,closure_type,source_agency,canarywhistle_url\n"


def test_archive_leaves_out_what_the_states_gave():
    text = HEAD + "\n".join((
        "Wells Fargo & Company,Wells Fargo,Newark,NJ,160,2025-03-01,2025-05-01,Layoff,NJ-WARN,https://canarywhistle.com/company/wells-fargo",
        "Acme Inc,Acme,Newark,NJ,20,2025-03-10,,Layoff,NJ-WARN,",           # reported two weeks earlier by another source
        "Tesla,Tesla,Fremont,CA,300,2024-01-10,,Layoff,CA-EDD,",
        "Tesla,Tesla,Fremont,CA,300,2026-07-10,,Layoff,CA-EDD,"))           # California's own register has begun
    events = archive.parse_canary(text, {("acme", "NJ"): [datetime(2025, 2, 24)]}, {"CA": datetime(2026, 5, 15)})
    assert [(e["company"], e["region"], e["headcount"], e["event_date"].year) for e in events] == [
        ("Wells Fargo", "NJ", 160, 2025), ("Tesla", "CA", 300, 2024)]
    assert all(e["location_precision"] == "city" for e in events)
    with pytest.raises(ValueError, match="columns"):
        archive.parse_canary("a,b\n1,2\n")


def test_a_second_year_is_read_behind_familiar_pages():
    row = ('<tr><td>{d}</td><td>Germany</td><td><a href="/restructuring-events/detail/{i}">Firm</a></td><td>IT</td>'
           '<td>Internal restructuring</td><td>-100</td></tr>')

    def get(url):
        if "detail" in url:
            return "<dl></dl>"
        page = int(url.rsplit("=", 1)[1])
        return "<table>" + row.format(d=f"1 {'January' if page < 9 else 'June'} {2026 if page < 9 else 2020}", i=page) + "</table>"
    known = {str(i): True for i in range(1, 8)}
    assert erm_fetcher.collect(known, get=get, now=datetime(2026, 2, 1)) == []
    assert len(erm_fetcher.collect(known, get=get, now=datetime(2026, 2, 1), complete=False)) == 1
    with pytest.raises(ValueError, match="empty at the moment"):
        erm_fetcher.parse_list("<p>No large restructuring event matches your search criteria</p>")
