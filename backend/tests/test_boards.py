"""Reading many job boards, and finding new ones."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app.models import Event  # noqa: E402
from ingestion.tech_roles import is_tech
from ingestion import ats_fetcher, boards  # noqa: E402
from ingestion.discover_boards import _NOT_EMPLOYERS, clean_name, names_in  # noqa: E402
from tests.test_live_view import NOW, session  # noqa: E402,F401

PERSONIO = """<?xml version="1.0" encoding="UTF-8"?><workzag-jobs>
<position><id>7</id><office>Berlin</office><name>Softwareentwickler (m/w/d)</name><createdAt>2026-12-01T10:00:00+00:00</createdAt>
<jobDescriptions><jobDescription><name>Profil</name><value><![CDATA[<ul><li>Java</li><li>Docker</li></ul>]]></value></jobDescription></jobDescriptions></position>
<position><id>8</id><office>Berlin</office><name>Koch</name></position></workzag-jobs>"""


def test_personio_xml():
    [job] = ats_fetcher.parse_personio(PERSONIO.encode(), "acme")
    assert (job["country"], job["skills"], job["source_url"]) == ("DE", "Docker|Java", "https://acme.jobs.personio.de/job/7")
    assert job["event_date"].isoformat() == "2026-12-01T10:00:00+00:00"


def test_recruitee_dates_and_fields():
    [job] = ats_fetcher.parse_recruitee({"offers": [{
        "id": 1, "title": "Developer", "city": "Amstelveen", "country": "Nederland", "country_code": "NL", "hybrid": True,
        "published_at": "2026-12-18 10:25:14 UTC", "description": "<p>PHP</p>",
        "salary": {"min": "4000", "max": "5000", "period": "month", "currency": "EUR"}}]}, "acme")
    assert job["event_date"].isoformat() == "2026-12-18T10:25:14+00:00"
    assert (job["country"], job["workplace"], job["skills"], job["salary_min"]) == ("NL", "hybrid", "PHP", 4000)


def test_a_company_with_two_boards_is_not_closed_when_one_fails(session):
    def ad(key):
        return dict(kind="hiring", company="Acme", title=key, lat=1.0, lon=1.0, event_date=NOW, source_name="ashby",
                    confidence="high", dedupe_key=key)
    answers = {"a": [ad("a1"), ad("a2")], "b": [ad("b1")]}

    def fetch(slug):
        if isinstance(answers[slug], Exception):
            raise answers[slug]
        return answers[slug]

    def run():
        db = session()
        boards.ingest(db, [("ashby", ["a", "b"], fetch)], name_of=lambda vendor, slug: "Acme")
        still = sorted(k for (k,) in db.query(Event.dedupe_key).filter(Event.closed_at.is_(None)))
        db.close()
        return still

    assert run() == ["a1", "a2", "b1"]
    answers["b"] = OSError("down")
    assert run() == ["a1", "a2", "b1"]
    answers["b"] = []
    assert run() == ["a1", "a2"]


def test_two_boards_with_the_same_ads(session):
    """berg.recruitee.com and bergtoys.recruitee.com list the same ids; that lost a whole run."""
    ad = dict(kind="hiring", company="Berg Toys", title="Process Engineer", country="NL", source_name="recruitee",
              confidence="high", event_date=NOW, dedupe_key="same")
    db = session(autoflush=False)       # as the application's sessions are
    boards.ingest(db, [("recruitee", ["berg", "bergtoys"], lambda slug: [dict(ad)])], name_of=lambda vendor, slug: "Berg Toys")
    assert db.query(Event).count() == 1
    db.close()


def test_nothing_is_left_uncommitted_while_the_next_board_is_read(session):
    """One open transaction for many boards kept the site and other collectors out."""
    waiting = []

    def boards_in_turn(_):
        for n in range(3):
            waiting.append(db.in_transaction())
            yield "ashby", str(n), [dict(kind="hiring", company="Acme", title="Engineer", country="US", source_name="ashby",
                                         confidence="high", event_date=NOW, dedupe_key=str(n))], None

    db = session()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(boards, "read_all", boards_in_turn)
        boards.ingest(db, [], name_of=lambda vendor, slug: "Acme")
    assert waiting == [False, False, False]
    db.close()


def test_found_boards_do_not_repeat_the_chosen_ones():
    for vendor in boards.CHOSEN:
        slugs = [s.lower() for s in boards.slugs_of(vendor)]
        assert len(slugs) == len(set(slugs)), vendor


def test_names_from_the_crawl_index():
    text = ('io,greenhouse,job-boards)/acme/jobs/1 20261201 {"url": "https://job-boards.greenhouse.io/acme/jobs/1"}\n'
            'io,greenhouse,job-boards)/embed/job_board?for=beta 20261201 {"url": "https://job-boards.greenhouse.io/embed/job_board?for=Beta"}\n'
            'io,greenhouse,zzz)/no 20261201 {}')
    assert names_in(text, "io,greenhouse,job-boards)/", "path") == {"acme", "beta"}
    assert names_in("com,recruitee,acme)/o/x 2026 {}", "com,recruitee,", "host") == {"acme"}


@pytest.mark.parametrize("title, name", [
    ("Jobs at Merantix Momentum", "Merantix Momentum"), ("Pleo Jobs", "Pleo"), ("Acme GmbH | Karriere", "Acme"),
    ("Müller GmbH &amp; Co. KG", "Müller"), ("Hiring Lab", "Hiring Lab"), ("N26", "N26"),
    ("Jobs bei ", ""), ("Jobs bei Deine Karriere bei Argon &amp; Co Deutschland", "Argon & Co Deutschland"),
    ("Scale Army Careers Jobs", "Scale Army"), ("Astera Labs Early Career - North America 2027", "Astera Labs"),
    ("Sentry", "Sentry"), ("LILT (Production)", "LILT"), ("Atlas", "Atlas")])
def test_company_names_from_page_titles(title, name):
    assert clean_name(title) == name


def test_agencies_and_test_boards_are_left_out():
    assert _NOT_EMPLOYERS.search("Edobestsandbox") and _NOT_EMPLOYERS.search("Acme Staffing")
    assert not _NOT_EMPLOYERS.search("Testlio") and not _NOT_EMPLOYERS.search("Recruitee")
    assert _NOT_EMPLOYERS.search("Coupang Internal") and not _NOT_EMPLOYERS.search("SandboxAQ")


def test_a_refusal_makes_every_thread_wait(monkeypatch):
    class Answer:
        def __init__(self, status, wait=""):
            self.status_code, self.headers = status, {"Retry-After": wait}

        def raise_for_status(self):
            pass

    answers, slept = [Answer(429, "7"), Answer(200), Answer(200)], []

    class Session:
        def request(self, method, url, json, timeout):
            return answers.pop(0)

    monkeypatch.setattr(boards, "_local", type("L", (), {"session": Session()})())
    monkeypatch.setattr(boards, "_quiet_until", {})
    monkeypatch.setattr(boards.time, "sleep", slept.append)
    assert boards.get("https://a.example.com/x").status_code == 200
    # Another company on the same server waits as well.
    boards.get("https://b.example.com/x")
    assert slept[0] == 0 and 6 < slept[1] <= 7 and 6 < slept[2] <= 7


def test_large_employers_bring_other_trades():
    for title in ("Clinical Laboratory Scientist I - 3rd Shift", "Clinical Specialist, CRM", "Sales Administrator", "UK Laboratory Administrator",
                  "Senior Principal Scientist, PK Sciences", "Facilities Engineer", "Reagent OPS Scientist"):
        assert not is_tech(title), title
    for title in ("Data Scientist, Oncology", "Laboratory Information Systems Developer", "ServiceNow Administrator", "ASIC Design Engineer",
                  "Research Scientist, Reinforcement Learning", "Software Engineer, Clinical Development", "Leader, IT Quality Systems"):
        assert is_tech(title), title


def test_software_for_a_trade_is_software():
    for title in ("Software Engineer, Therapist Experience", "Firmware Engineer, HVAC", "Embedded Engineer - HVAC",
                  "Platform Engineer, Laboratory Automation"):
        assert is_tech(title), title
    for title in ("Mental Health Therapist", "Registered Nurse, Front End Days", "HVAC Engineer"):
        assert not is_tech(title), title
