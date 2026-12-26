"""Opened and taken down: the numbers behind the coloured map, and the weekly history."""
from datetime import timedelta

import pytest

from app import changes, history, mcp_server
from app.models import OfficeWeek
from app.routers import growth, job_pages
from tests.test_changes import _days, _history
from tests.test_job_pages import _jobs
from tests.test_pages import NOW, _add, site  # noqa: F401


@pytest.fixture(autouse=True)
def no_cache():
    for cache in (job_pages._boards, changes._followed, growth._cache):
        cache.clear()


def _steady(db):
    _history(db)                                                                            # 3 before day 30, 7 later
    _jobs(db, 2, name="gone", company="Steady", first_seen_at=_days(39), closed_at=_days(5))
    _jobs(db, 1, name="blink", company="Steady", first_seen_at=_days(9), closed_at=_days(5))


def test_net_is_opened_minus_closed_and_layoffs_stay_apart(site):  # noqa: F811
    db, web = site
    _steady(db)
    _add(db, company="Steady", headcount=300, city="Berlin", region=None, country="DE", lat=52.52, lon=13.41, location_precision="city")
    found = web.get("/api/delta?days=30").json()
    assert found["all"] == {"then": 5, "now": 10, "opened": 8, "closed": 3, "net": 5}
    city = found["cities"][0]
    assert (city["name"], city["net"], city["people_in_notices"]) == ("Berlin", 5, 300) and city["page"] == "jobs/tech/berlin/"
    assert found["layoffs"] == {"notices": 1, "people": 300} and found["employers"] == 1
    week = web.get("/api/delta?days=7").json()["all"]
    assert (week["opened"], week["closed"]) == (1, 3)
    page = web.get("/company/steady/").text
    assert "8 jobs opened, 3 taken down" in page and "1 opened, 3 taken down" in page and "people in them: 300" in page


def test_a_second_job_board_is_no_growth(site):  # noqa: F811
    db, web = site
    _steady(db)
    _jobs(db, 50, name="other", company="Steady", source_name="greenhouse", first_seen_at=_days(3))
    found = web.get("/api/delta?days=30").json()
    assert found["employers"] == 0 and found["all"] is None and found["growing"] == []


def test_too_short_a_history_says_when_it_will_be_known(site):  # noqa: F811
    db, web = site
    _jobs(db, 12, first_seen_at=_days(2))
    found = web.get("/api/delta").json()
    assert found["since"] is None and found["ready_from"] == (_days(2) + timedelta(days=8)).date().isoformat()
    answer = mcp_server._call(db, mcp_server.TOOLS["hiring_change"], {})
    assert answer["isError"] and found["ready_from"] in answer["content"][0]["text"]


def test_an_assistant_can_ask_for_the_change(site):  # noqa: F811
    db, _ = site
    _steady(db)
    found = mcp_server._call(db, mcp_server.TOOLS["hiring_change"], {"country": "Germany"})["structuredContent"]
    assert found["total"]["net"] == 5 and found["cities_growing"][0]["name"] == "Berlin" and "not part of net" in found["note"]
    company = mcp_server._call(db, mcp_server.TOOLS["company_overview"], {"company": "Steady"})["structuredContent"]
    assert company["change"]["opened"] == 8 and company["age_of_the_ads"]["jobs"] == 10


def test_a_week_is_written_only_where_a_number_changed(site):  # noqa: F811
    db, _ = site
    _jobs(db, 3, name="a", company="Acme", job_key=None)
    first, later = NOW - timedelta(days=14), NOW
    assert history.remember_offices(db, first) == 1 and history.remember_offices(db, first) == 1     # again in that week: replaced
    assert history.remember_offices(db, later - timedelta(days=7)) == 0
    _jobs(db, 1, name="b", company="Acme", job_key=None)
    assert history.remember_offices(db, later) == 1 and db.query(OfficeWeek).count() == 2
    assert list(history.week_of(db).values()) == [4] and list(history.week_of(db, history.monday(first)).values()) == [3]


def test_the_history_ends_with_a_closing_but_not_with_silence(site):  # noqa: F811
    db, _ = site
    _jobs(db, 1, name="closed", company="Acme"), _jobs(db, 1, name="quiet", company="Silent"), _jobs(db, 1, name="on", company="Other")
    history.remember_offices(db, NOW - timedelta(days=7))
    jobs = {e.company: e for e in db.query(changes.Event)}
    jobs["Acme"].closed_at, jobs["Silent"].last_seen_at = NOW, NOW - timedelta(days=30)
    db.commit()
    assert history.remember_offices(db, NOW) == 1
    assert {key[0] for key in history.week_of(db)} == {"Silent", "Other"}
