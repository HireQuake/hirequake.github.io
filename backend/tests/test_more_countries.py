"""Sources added for coverage outside the US: four job boards, Czechia, Quebec and more US states."""
from unittest import mock
import json
from datetime import datetime

import pytest

from app.roles import classify
from ingestion import ats_fetcher as ats
from ingestion import czech_fetcher as cz
from ingestion import discover_boards as discover
from ingestion import quebec_fetcher as qc
from ingestion import warn_fetcher, warn_state_fetcher
from ingestion.tech_roles import is_tech

TEAMTAILOR = """<?xml version="1.0"?><rss xmlns:tt="https://teamtailor.com/locations"><channel><title>Bunny</title>
<item><title>Backend Developer</title><description>&lt;p&gt;Go and Kubernetes&lt;/p&gt;</description><pubDate>Mon, 07 Dec 2026 14:49:03 +0100</pubDate>
<link>https://bunny.teamtailor.com/jobs/1</link><remoteStatus>hybrid</remoteStatus><guid>g1</guid><tt:locations>
<tt:location><tt:city>Ljubljana</tt:city><tt:country>Slovenia</tt:country></tt:location>
<tt:location><tt:name>HQ</tt:name><tt:city>Ljubljana</tt:city><tt:country>Slovenia</tt:country></tt:location>
<tt:location><tt:city>Warsaw</tt:city><tt:country>Poland</tt:country></tt:location></tt:locations></item>
<item><title>Shop Assistant</title><guid>g2</guid></item></channel></rss>"""


def test_teamtailor_shows_a_job_in_each_of_its_cities():
    jobs = ats.parse_teamtailor(TEAMTAILOR, "bunny")
    assert sorted(j["country"] for j in jobs) == ["PL", "SI"]
    assert len({j["dedupe_key"] for j in jobs}) == 2
    assert jobs[0]["workplace"] == "hybrid" and "Kubernetes" in jobs[0]["skills"] and jobs[0]["event_date"].day == 7


def test_breezy():
    job = {"id": "a", "name": "Data Engineer", "url": "https://x.breezy.hr/p/a", "published_date": "2026-12-01T10:00:00.000Z",
           "location": {"country": {"name": "Colombia", "id": "CO"}, "state": None, "city": "Bogotá", "is_remote": True}}
    (event,) = ats.parse_breezy([job, {"id": "b", "name": "Cook"}], "x")
    assert (event["country"], event["workplace"], event["source_name"]) == ("CO", "remote", "breezy")


@pytest.mark.parametrize("parse, payload, country", [
    (ats.parse_bamboohr, {"result": [{"id": "7", "jobOpeningName": "Software Engineer", "locationType": "2",
                                      "atsLocation": {"country": "Kenya", "city": "Nairobi"}, "location": {}}]}, "KE"),
    (ats.parse_gupy, {"jobs": [{"id": 7, "title": "Engenheiro de Dados", "workplace": {
        "workplaceType": "hybrid", "address": {"country": "Brasil", "state": "Santa Catarina", "city": "Blumenau"}}}]}, "BR"),
])
def test_the_page_of_an_ad_is_read_only_once(monkeypatch, parse, payload, country):
    monkeypatch.setattr(ats, "READ", {})
    asked = []

    def read(url):
        asked.append(url)
        return "2026-11-03T21:01:11.393Z", "<p>Python</p>"

    (event,) = parse(payload, "acme", read)
    assert (event["country"], event["skills"], event["event_date"].month, event["workplace"]) == (country, "Python", 11, "hybrid")
    ats.READ[event["dedupe_key"]] = datetime(2026, 11, 3)
    (again,) = parse(payload, "acme", read)
    assert len(asked) == 1 and again["event_date"] == datetime(2026, 11, 3) and again["skills"] is None


def test_titles_in_other_languages():
    for title in ("Desenvolvedor Java", "Engenheiro de Dados", "Analista de Sistemas", "Vývojář webu", "Systemutvikler", "Программист 1С",
                  "Programista Java", "Yazılım Geliştirici"):
        assert is_tech(title), title
    for title in ("Engenheiro Civil", "Analista Financeiro", "Inżynier budowy", "Vendedor", "Ingénieur d'Affaires ERP Sage",
                  "Executivo(a) de Vendas – Serviços de Tecnologia | Cloud & Data", "Intermediate Buildings Electrical Engineer"):
        assert not is_tech(title), title
    assert classify("Vývojář webu")[0] == classify("Программист 1С")[0] == "software"


VACANCY = {"portalId": 5, "datumVlozeni": "2026-12-01T00:00:00.000Z", "mesicniMzdaOd": 60000, "mesicniMzdaDo": None, "typMzdy": {"id": "TypMzdy/mesic"},
           "pozadovanaProfese": {"cs": "Vývojáři softwaru"}, "zamestnavatel": {"nazev": "SAP ČR, spol. s r.o."}, "profeseCzIsco": {"id": "CzIsco/25120"},
           "upresnujiciInformace": {"cs": "Java, volejte Jan Novák 777 123 456"},
           "mistoVykonuPrace": {"obec": None, "pracoviste": [{"adresa": {"obec": {"id": "Obec/1"}}}]}}


def test_czech_vacancy_without_its_contact_person():
    assert cz.is_it(VACANCY) and not cz.is_it({"profeseCzIsco": {"id": "CzIsco/75220"}}) and not cz.is_it({"profeseCzIsco": None})
    event = cz.parse(VACANCY, {"Obec/1": "Brno"})
    assert (event["company"], event["city"], event["country"], event["salary_min"], event["salary_currency"]) == ("SAP", "Brno", "CZ", 60000, "CZK")
    assert event["skills"] == "Java" and "Novák" not in str(event)
    assert cz.parse({**VACANCY, "zamestnavatel": None}, {}) is None


def test_czech_file_is_read_in_pieces():
    data = json.dumps({"polozky": [{"a": "ž" * 9}, {"a": [1, {"b": "]"}]}]}, ensure_ascii=False, indent=2).encode()
    for size in (1, 7, 1000):
        assert len(list(cz.items(data[i:i + size] for i in range(0, len(data), size)))) == 2
    with pytest.raises(RuntimeError):       # cut off: what is missing would be closed
        list(cz.items([data[:-8]]))


def _words(*lines):
    return [{"text": text, "x0": x, "x1": x + 5 * len(text), "top": top} for top, line in lines for x, text in line]


def test_quebec_notice_over_several_lines():
    page = _words(
        (10, [(36, "Liste"), (60, "des"), (80, "avis"), (100, "reçus"), (300, "2026-11-01"), (400, "2026-11-30")]),
        (20, [(32, "06-Montréal")]),
        (30, [(36, "Ubisoft"), (80, "Inc."), (105, "1179712097"), (257, "2026-11-17"), (324, "2026-12-15"), (414, "83"), (626, "518")]),
        (40, [(36, "2351"), (60, "Boulevard"), (110, "Est"), (130, "Montréal"), (442, "nombre")]),
        (50, [(36, "Nombre"), (80, "d'avis"), (110, ":"), (120, "1")]),
        (60, [(36, "Ignored")]))
    (row,) = qc.rows([page])
    assert (row["people"], row["date"], row["region"]) == (83, "2026-11-17", "06")
    event = qc.parse(row, "https://x/list.pdf")
    assert (event["company"], event["city"], event["country"], event["headcount"]) == ("Ubisoft", "Montréal, Quebec", "CA", 83)
    assert event["location_precision"] == "city"
    # The register number is missing at times, and some places are in no list of towns.
    lost = qc.parse({**row, "employer": "Nemaska Lithium 6300 Chemin Louis-Riel Nulle-Part", "region": None}, "u")
    assert lost["company"] == "Nemaska Lithium" and lost["country"] == "CA" and lost["location_precision"] != "city"


def _csv(tmp_path, text):
    path = tmp_path / "a.csv"
    path.write_text(text, encoding="utf8")
    return str(path)


def test_maryland_gives_an_address_as_the_place(tmp_path):
    a, b = warn_fetcher.parse_csv(_csv(tmp_path, 'Notice Date,Company,Location,Total Employees\n'
                                       '12/01/2026,Enterprise,"20 Hollins Street, Suite 202 Baltimore, MD 21202",292\n'
                                       '12/01/2026,Remote Firm,"2730 Shadelands Drive Walnut Creek, CA 94598",1 (Remote worker in MD)\n'), "MD")
    assert (a["city"], a["headcount"], a["location_precision"]) == ("Baltimore", 292, "city")
    assert (b["city"], b["headcount"], b["region"], b["location_precision"]) == (None, 1, "MD", "state")


def test_repeated_notices_are_counted_once(tmp_path):
    rows = warn_fetcher.parse_csv(_csv(tmp_path, "Company,City,Affected Workers (Change),Notice Received\nWantable,Milwaukee,196,12/9/2026\n"
                                       "UPDATE 1 - Wantable,Milwaukee,196 (0),12/11/2026\n"), "WI")
    assert [r["headcount"] for r in rows] == [196]
    rows = warn_fetcher.parse_csv(_csv(tmp_path, "Company,City,Affected Workers,Notice Date\nNibco,Elkhart,5,7/6/26\nNibco-Revised,Elkhart,,\n"), "IN")
    assert [(r["company"], r["event_date"]) for r in rows] == [("Nibco", datetime(2026, 7, 6))]


def test_tables_without_heading_and_one_table_a_month(tmp_path):
    out = tmp_path / "o.csv"
    plain = "<table><tr><td>Company</td><td>Location</td></tr><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>"
    warn_state_fetcher._html_to_csv(plain.encode(), str(out))
    assert out.read_text().split() == ["Company,Location", "A,B", "C,D"]
    month = "<table><thead><tr><th>Company</th><th>City</th></tr></thead><tbody><tr><td>{0}</td><td>x</td></tr><tr><td>{0}{0}</td><td>x</td></tr></tbody></table>"
    warn_state_fetcher._html_to_csv((month.format("A") + month.format("B")).encode(), str(out))
    assert len(out.read_text().split()) == 5


def test_names_of_workday_employers():
    for legal, name in (("Arctic Wolf Networks India Private Limited", "Arctic Wolf Networks"), ("US0670 Edward Don", "Edward Don"),
                        ("GE Vernova Mexico, S. de R.L. de C.V.", "GE Vernova"), ("Air India Limited", "Air India")):
        assert discover.unit_name(legal) == name


def test_only_the_largest_workday_site_of_an_employer_is_read(monkeypatch, tmp_path):
    log = tmp_path / "checked.jsonl"
    log.write_text("\n".join(map(json.dumps, (["workday", "acme/wd5/Careers", 90, "Acme"], ["workday", "acme/wd5/Interns", 3, "Acme"],
                                              ["workday", "beta/wd1/Jobs", 2, "Beta"]))) + "\n", encoding="utf8")
    monkeypatch.setattr(discover, "CHECKED", log)
    good, _ = discover.check({})
    assert sorted(row[1] for row in good) == ["acme/wd5/Careers", "beta/wd1/Jobs"]


def test_workday_address_in_common_crawl():
    line = 'com,myworkdayjobs,wd5,acme)/en-us/careers/job/x 2026 {"url": "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/X"}\n'
    line += 'com,myworkdayjobs,wd5,acme)/robots.txt 2026 {"url": "https://acme.wd5.myworkdayjobs.com/robots.txt"}'
    assert discover.names_in(line, "com,myworkdayjobs,", "workday") == {"acme/wd5/Careers"}


def test_a_workday_employer_has_one_name_for_storing_and_for_closing():
    """"Capitalone" was stored and "Capital One" looked up, so its ads never closed."""
    from ingestion import workday_fetcher as w
    for slug in ("capitalone", "hpe", "att", "a1group"):
        slug = next(s for s in w.NAMES if s.startswith(slug + "/"))
        tenant, host, site = slug.split("/")
        page = {"jobPostings": [{"title": "Software Engineer", "locationsText": "Austin, TX", "externalPath": "/job/Austin/Engineer_R1"}]}
        with mock.patch.object(w, "read_postings", return_value=page["jobPostings"]):
            assert {e["company"] for e in w.fetch_workday_board(slug)} == {w.name_of(slug)}
    assert w.name_of(next(s for s in w.NAMES if s.startswith("capitalone/"))) == "Capital One"
