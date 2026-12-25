"""Role, level, salary and workplace, and the compact map answer built from them."""
import os
import sys
from unittest import mock
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.map_rows import unpack
from app.roles import classify  # noqa: E402
from app.routers import events as events_module  # noqa: E402
from ingestion import jobtech_fetcher  # noqa: E402
from ingestion.details import ashby_salary, greenhouse_salary, lever_salary, number, salary, workplace  # noqa: E402
from tests.test_live_view import add, client, job, session  # noqa: E402,F401


@pytest.mark.parametrize("title, role, level", [
    ("Senior Machine Learning Engineer", "ai", "senior"),
    ("Staff Software Engineer, Payments", "software", "staff"),
    ("Security Engineer", "security", "mid"),
    ("Product Designer", "design", "mid"),
    ("Data Analyst Intern", "data", "intern"),
    ("Site Reliability Engineer", "infra", "mid"),
    ("Director, Technical Program Management", "product", "lead"),
    ("Data Center Asset Management", "infra", "mid"),
    ("Talent Recruiter, Research & Engineering", "other", "mid"),
    ("Embedded Firmware Engineer", "hardware", "mid"),
])
def test_role_and_level_come_from_the_title(title, role, level):
    assert classify(title) == (role, level)


def test_a_shop_network_is_not_a_computer_network():
    assert classify("Retail Network Manager")[0] != "infra"


@pytest.mark.parametrize("text, value", [
    ("$222,800", 222800), ("€25.000", 25000), ("78 300,50", 78300.5), ("$45.50", 45.5), ("n/a", None)])
def test_numbers_in_local_spellings(text, value):
    assert number(text) == value


def _greenhouse(low, high, title="Annual Salary:"):
    return (f'&lt;div class=&quot;title&quot;&gt;{title}&lt;/div&gt;&lt;div class=&quot;pay-range&quot;&gt;'
            f'&lt;span&gt;{low}&lt;/span&gt;&lt;span class=&quot;divider&quot;&gt;&amp;mdash;&lt;/span&gt;'
            f'&lt;span&gt;{high}&lt;/span&gt;&lt;/div&gt;')


def test_greenhouse_pay_range():
    assert greenhouse_salary(_greenhouse("$222,800", "$290,000 USD")) == {
        "salary_min": 222800, "salary_max": 290000, "salary_currency": "USD", "salary_period": "year"}
    assert greenhouse_salary(_greenhouse("$40", "$55 USD", "Pay"))["salary_period"] == "hour"
    assert greenhouse_salary("no range here") == {}


def test_a_senseless_salary_is_left_out():
    assert salary(0, 0, "USD", "year") == {}
    assert salary(90, 120, "USD", "year") == {}
    assert salary(200000, 100000, "USD", "year") == {}
    assert salary(100000, 120000, None, "year") == {}


def test_other_boards():
    assert lever_salary({"min": 100000, "max": 150000, "currency": "USD", "interval": "per-year-salary"})["salary_max"] == 150000
    part = {"compensationType": "Salary", "minValue": 90000, "maxValue": 110000, "currencyCode": "EUR", "interval": "1 YEAR"}
    assert ashby_salary({"summaryComponents": [part]})["salary_currency"] == "EUR"
    assert ashby_salary(None) == lever_salary(None) == {}
    assert [workplace(t) for t in ("Remote", "ON_SITE", "Hybrid remote", "", None)] == [
        "remote", "onsite", "hybrid", None, None]


def _ad(n, at, **changes):
    return {"id": str(n), "headline": "Systemutvecklare", "employer": {"name": "Acme AB"}, "webpage_url": "https://x/1",
            "publication_date": at.isoformat(timespec="seconds"), "workplace_model": None,
            "workplace_address": {"municipality": "Göteborg", "country": "Sverige", "coordinates": [11.97, 57.7]}, **changes}


def test_swedish_ads_are_paged_by_date_without_gaps(monkeypatch):
    monkeypatch.setattr(jobtech_fetcher, "PAGE", 3)
    start = datetime(2026, 12, 20)
    # Several ads share a second, also across the edge of a page.
    ads = [_ad(n, start - timedelta(seconds=n // 2)) for n in range(11)]

    class Answer:
        def __init__(self, hits):
            self.hits = hits

        def raise_for_status(self):
            pass

        def json(self):
            return {"total": {"value": len(ads)}, "hits": self.hits}

    def get(url, params, headers, timeout):
        before = params.get("published-before")
        return Answer([a for a in ads if not before or a["publication_date"] < before][:params["limit"]])

    assert len(jobtech_fetcher.fetch_all(get)) == 11

    # The texts are asked for only where an ad is new.
    asked = []

    def watch(url, params, headers, timeout):
        asked.append("description" in headers["X-Fields"])
        return get(url, params, headers, timeout)

    read = {jobtech_fetcher._key(ad["id"]) for ad in ads[1:]}
    jobtech_fetcher.fetch_all(watch, read)
    assert asked[:2] == [False, True] and not any(asked[2:])
    ad = _ad(1, start, description={"text": "Vi arbetar med Java och Docker"})
    assert jobtech_fetcher.parse(ad)["skills"] == "Docker|Java"
    assert jobtech_fetcher.parse(_ad(1, start))["skills"] is None


def test_a_swedish_ad_becomes_an_event():
    event = jobtech_fetcher.parse(_ad(1, datetime(2026, 12, 20)))
    assert (event["country"], event["location_precision"], event["lat"]) == ("SE", "city", 57.7)
    # Midnight in Sweden is still the day before in UTC.
    assert event["event_date"] == datetime(2026, 12, 19, 23)
    assert [workplace(t) for t in ("Arbete på plats", "Distansarbete", "Hybridarbete")] == ["onsite", "remote", "hybrid"]
    assert jobtech_fetcher.parse(_ad(1, datetime(2026, 12, 20), workplace_address={"country": "Norge"})) is None


def test_the_map_answer_decodes_to_the_same_events(client, session):  # noqa: F811
    events_module._map_cache.clear()
    add(session, job("a", salary_min=1000, salary_max=2000, salary_currency="EUR", salary_period="month"),
        job("b", closed_at=datetime.utcnow()), job("c", kind="layoff", headcount=50),
        job("old", kind="layoff", event_date=datetime.utcnow() - timedelta(days=500)))
    response = client.get("/api/map")
    data = response.json()
    rows = unpack(data)
    assert sorted(r["kind"] for r in rows) == ["hiring", "layoff"]
    hiring = next(r for r in rows if r["kind"] == "hiring")
    assert (hiring["role"], hiring["salary_max"], hiring["currency"]) == ("software", 2000, "EUR")
    assert abs(hiring["date"] - datetime.now(timezone.utc).timestamp()) < 90 * 86400 and hiring["lat"] and hiring["country"]
    assert client.get("/api/map", headers={"If-None-Match": response.headers["etag"]}).status_code == 304


def test_the_first_picture_agrees_with_the_whole_map(client, session):  # noqa: F811
    events_module._map_cache.clear()
    now = datetime.utcnow()
    add(session, job("a", skills="Go|SQL", job_key="k"), job("b", skills="SQL", lat=1.0, lon=2.0, job_key="k"), job("c", kind="layoff", company="Globex"),
        job("aged", event_date=now - timedelta(days=200)), job("ahead", event_date=now + timedelta(days=3)))
    first, whole = client.get("/api/overview").json(), client.get("/api/map").json()
    assert first["generated_at"] == whole["generated_at"]
    assert (first["jobs"], first["layoffs"]) == (2, 1)                          # a job in two places is one
    assert sum(s[3] for s in first["spots"]) == 3 and sum(s[4] for s in first["spots"]) == 1
    newest = unpack(first["newest"])
    assert len(newest) == 1 and newest[0]["title"] and first["newest"]["shared"]["company"] == [newest[0]["company"]]
    same = next(r for r in unpack(whole) if r["id"] == newest[0]["id"])
    assert {**same, "job": None} == newest[0]


@pytest.mark.parametrize("title, tech", [
    ("Softwareentwickler (m/w/d)", True), ("Fachinformatiker für Systemintegration", True), ("Webentwickler*in", True),
    ("PHP-ontwikkelaar", True), ("Systemutvecklare", True), ("Softwarevertrieb", False), ("Bauingenieur", False), ("Koch", False),
    # Seen when thousands of employers were added.
    ("Security Officer - Sandy Springs", False), ("Traffic Engineer", False), ("MEP Manager, Data Center Construction", False),
    ("Hospitalist - AI Research Participants", False), ("Machine Learning Engineer - Research Participants - UK", False),
    ("Registered Nurse (RN) - Back End Days", False), ("Scientist, In Vivo Pharmacology", False), ("AI Trainer - Freelance", False),
    ("Chief Information Security Officer (CISO)", True), ("Senior Information System Security Officer I", True),
    ("Security Engineer, Bridge", True), ("Software Engineer, Traffic", True), ("DevSecOps Engineer | Protein Metrics", True),
    ("Senior Machine Learning Engineer, Scenes, Traffic Controls", True), ("Computational Chemist, Senior Scientist", True),
    ("Mechanical Engineer, Satellites", True)])
def test_tech_titles(title, tech):
    from ingestion.tech_roles import is_tech
    assert is_tech(title) == tech


def test_an_old_map_is_sent_while_a_new_one_is_made(client, session):  # noqa: F811
    events_module._map_cache.clear()
    add(session, job("a"))
    count = lambda: client.get("/api/map").json()["count"]  # noqa: E731
    assert count() == 1
    add(session, job("b", title="Data Engineer"))
    key, (at, parts) = next(iter(events_module._map_cache.items()))
    started = []
    with mock.patch.object(events_module, "_start", side_effect=lambda *a: started.append(a)):
        events_module._map_cache[key] = (at - events_module.MAP_CACHE_SECONDS - 1, parts)
        assert (count(), count(), len(started)) == (1, 1, 1)
    started[0][0](*started[0][1:])
    assert count() == 2
    events_module._map_cache[key] = (at - events_module.MAP_TOO_OLD_SECONDS - 1, parts)
    assert count() == 2
