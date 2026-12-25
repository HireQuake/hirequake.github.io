"""Pages for a skill in a place, their feeds, and the market in numbers."""
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import pytest

from app.models import Event, SkillWeek
from app.routers import job_pages
from app.routers.job_pages import MIN_IN_CITY, ROLE_PAGES, Board, remember_skills, skill_slug
from app.skills import SKILLS
from tests.test_pages import NOW, _add, site  # noqa: F401

BERLIN = dict(city="Berlin, Germany", region=None, country="DE", lat=52.524, lon=13.411, location_precision="city")


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()


def _jobs(db, n, name="job", **kw):
    first = db.query(Event).count()
    for i in range(n):
        base = dict(kind="hiring", company=f"Company {i % 4}", title=f"Software Engineer {name} {i}", skills="Go|Python",
                    workplace="remote", job_key=f"{name}{i}", source_url="https://jobs.example/1", **BERLIN)
        db.add(Event(**{**dict(event_date=NOW - timedelta(days=i), source_name="ashby", confidence="high", last_seen_at=NOW,
                               first_seen_at=NOW, dedupe_key=f"x{first + i}"), **base, **kw}))
    db.commit()


def test_a_search_has_its_page_and_feed(site):  # noqa: F811
    db, web = site
    _jobs(db, MIN_IN_CITY)
    for path, heading in (("/jobs/remote-python/germany/", "Remote Python jobs in Germany"), ("/jobs/go/berlin/", "Go jobs in Berlin"),
                          ("/jobs/software-engineering/", "Software engineering jobs"), ("/jobs/tech/berlin/", "Tech jobs in Berlin")):
        page = web.get(path)
        assert page.status_code == 200, path
        assert f"<h1>{heading}</h1>" in page.text
        assert f"<b>{MIN_IN_CITY}</b>open jobs" in page.text
        feed = ET.fromstring(web.get(f"{path}feed.xml").content)
        assert len(feed.findall("{http://www.w3.org/2005/Atom}entry")) == MIN_IN_CITY
    assert web.get("/jobs/rust/").status_code == 404
    assert web.get("/jobs/go/poland/").status_code == 404


def test_the_map_can_link_its_filters_to_a_page(site):  # noqa: F811
    db, web = site
    _jobs(db, MIN_IN_CITY)
    pages = web.get("/api/search-pages").json()
    assert pages["Go||remote|DE"] == "jobs/remote-go/germany/" and pages["|software||"] == "jobs/software-engineering/"
    assert all(web.get(f"/{path}").status_code == 200 for path in pages.values())
    assert not any("berlin" in path for path in pages.values())


def test_few_jobs_get_no_page(site):  # noqa: F811
    db, web = site
    _jobs(db, 3)
    assert web.get("/jobs/python/").status_code == 404
    assert web.get("/jobs/").status_code == 200 and web.get("/market/").status_code == 200


def test_one_job_in_two_cities_is_one_job_and_shows_the_city_asked_for(site):  # noqa: F811
    db, web = site
    _jobs(db, MIN_IN_CITY)
    _jobs(db, MIN_IN_CITY, city="Munich, Germany", lat=48.137, lon=11.575)
    assert f"<b>{MIN_IN_CITY}</b>open jobs" in web.get("/jobs/python/germany/").text
    rows = re.findall(r'<span class="dim">.*? · (.*?)</span></td>', web.get("/jobs/python/munich/").text)
    assert rows and set(rows) == {"Munich, Germany"}


def test_old_closed_and_demo_ads_are_left_out(site):  # noqa: F811
    db, _ = site
    _jobs(db, 2, "fresh")
    _jobs(db, 2, "old", event_date=NOW - timedelta(days=300))
    _jobs(db, 2, "closed", closed_at=NOW)
    _jobs(db, 2, "demo", confidence="demo")
    assert len(Board(db).jobs) == 2


def test_addresses_are_unique_and_readable():
    slugs = [skill_slug(s) for s in SKILLS]
    assert len(set(slugs)) == len(slugs) and all(slugs)
    assert not set(slugs) & ({slug for slug, _ in ROLE_PAGES.values()} | {"tech", "remote"})
    assert [skill_slug(s) for s in ("C++", "C#", ".NET", "Node.js", "CI/CD")] == ["cpp", "csharp", "dotnet", "node-js", "ci-cd"]


def test_text_from_ads_is_escaped(site):  # noqa: F811
    db, web = site
    evil = '<script>alert(1)</script>"'
    _jobs(db, MIN_IN_CITY, company=evil, title=evil, source_url="javascript:alert(1)")
    for path in ("/jobs/", "/jobs/python/", "/jobs/python/berlin/", "/jobs/python/feed.xml", "/market/"):
        text = web.get(path).text
        assert "<script" not in text and "javascript:" not in text, path


def test_growth_is_shown_only_after_weeks_and_as_a_share(site):  # noqa: F811
    db, web = site
    _jobs(db, 10)
    assert remember_skills(db, datetime(2026, 11, 4)) == 3
    assert remember_skills(db, datetime(2026, 11, 6)) == 3       # the same week again replaces it
    assert db.query(SkillWeek).count() == 3
    assert job_pages._skill_changes(db) == ({}, None)
    # Twice the jobs, but Go is now in half of them: a fall, not growth.
    _jobs(db, 10, "more", skills="Python")
    remember_skills(db, datetime(2026, 12, 9))
    changes, since = job_pages._skill_changes(db)
    assert since == date(2026, 11, 2)
    assert changes["Go"] == pytest.approx(-50) and changes["Python"] == pytest.approx(0)
    job_pages._boards.clear()
    assert "-50.0" in web.get("/market/").text


def test_companies_that_hire_and_cut(site):  # noqa: F811
    db, web = site
    _jobs(db, 4)
    _add(db, company="Company 1", headcount=77)
    _add(db, company="Company 2", headcount=88, event_date=NOW - timedelta(days=400))
    text = web.get("/market/").text
    assert "Hiring and cutting" in text and "77" in text and "88" not in text
