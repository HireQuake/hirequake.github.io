"""Eurofound job cuts. The markup and the places are copied from the live site (24 December 2026)."""
import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingestion import erm_fetcher as erm  # noqa: E402

NOW = datetime(2026, 12, 24)


def row_html(case, date, country, company, change, sector="Manufacturing", kind="Closure"):
    link = f'<a href="/restructuring-events/detail/{case}" class="rowlink">'
    return (f'<tr> <td> {link}{date}</a> </td> <td> {link}<figure><img src="no.svg" alt="Flag" class="countryflags">'
            f'<figcaption>{country}</figcaption></figure></a> </td> <td> {link}{company}</a> </td> <td> {link}{sector}</a>'
            f' </td> <td> {link}{kind}</a> </td> <td class="job-loss"> {link}{change}</a> </td>'
            f'<td><a href="/restructuring-events/detail/{case}" class="button" title="View"></a></td> </tr>')


def page(*rows):
    head = "<tr> <th>Announcement date</th> <th>Country</th> <th>Company</th> </tr>"
    return f"<html><table>{head}{''.join(rows)}</table></html>"


DETAIL = """<dl> <dt>Type</dt> <dd><a href="#">Closure</a></dd> <dt>Country</dt> <dd><a href="#">Italy</a></dd>
<dt>Region </dt> <dd> Nord-Ovest; Piemonte; Torino </dd> <dt>Location of affected unit(s)</dt> <dd>Borgonuovo</dd></dl>"""


def test_list_row():
    (row,) = erm.parse_list(page(row_html(301672, "18 December 2026", "Norway", "Stavanger University Hospital", "-1 250")))
    assert (row["id"], row["date"], row["country"], row["change"]) == ("301672", datetime(2026, 12, 18), "Norway", -1250)


def test_a_changed_page_is_an_error_not_zero_layoffs():
    with pytest.raises(ValueError):
        erm.parse_list("<html><p>Under maintenance</p></html>")


@pytest.mark.parametrize("country,region,units,expected", [
    ("France", "", "Lille", ("FR", "city")),
    ("Germany", "Niedersachsen; Braunschweig; Wolfsburg, Kreisfreie Stadt", "Wolfsburg (Tappenbeck)", ("DE", "city")),
    ("Germany", "Bayern; Niederbayern; Landshut, Landkreis", "Vilsbiburg", ("DE", "county")),
    ("Italy", "", "Brindisi, Taranto, Foggia", ("IT", "city")),
    ("Netherlands", "", "Zierikzee, Zwolle, Rotterdam, Amsterdam", ("NL", "city")),
    # Eurofound's own mix-up: a Belgian case with a German region.
    ("Belgium", "Niedersachsen; Weser-Ems; Emsland", "Haren", ("BE", "country")),
    ("Austria", "", "", ("AT", "country")),
    ("Luxembourg", "", "", ("LU", "country")),
])
def test_place(country, region, units, expected):
    place = erm.place_of(country, region, units)
    assert (place.country, place.precision) == expected


def test_the_town_shown_is_the_one_the_point_is_on():
    row = {"id": "1", "date": NOW, "country": "France", "company": "IKKS", "sector": "Retail", "type": "Closure", "change": -60}
    assert erm.build_event(row, "", "Maine-et-Loire, Paris")["city"] == "Paris"


def test_world_and_eu_cases_have_no_place():
    assert erm.place_of("World") is None and erm.place_of("European Union") is None


def test_collect_reads_new_cuts_only_and_stops_after_two_years():
    asked = []

    def get(url):
        asked.append(url)
        if "detail" in url:
            return DETAIL
        if url.endswith("page=1"):
            return page(row_html(3, "12 December 2026", "Italy", "Kemet", "-163"),
                        row_html(2, "11 December 2026", "Germany", "Bundeswehr", "+250"),
                        row_html(1, "10 December 2026", "Italy", "Known", "-50"))
        return page(row_html(0, "1 December 2024", "Italy", "Old", "-500"))

    (event,) = erm.collect({"1": True}, get=get, now=NOW)
    assert (event["company"], event["headcount"], event["country"], event["location_precision"]) == ("Kemet", 163, "IT", "county")
    assert event["source_url"].endswith("/detail/3") and event["confidence"] == "medium"
    assert len(asked) == 3
