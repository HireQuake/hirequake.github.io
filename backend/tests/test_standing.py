"""The age of ads: no number where it would mislead."""
from datetime import timedelta

import pytest

from app import standing
from app.models import Event
from app.routers import job_pages
from tests.test_job_pages import _jobs
from tests.test_offices import SF
from tests.test_pages import NOW, site  # noqa: F401


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()


def _measured(db):
    return standing.measure([[e] for e in db.query(Event)], NOW)


def _aged(db, *ages, **kw):
    for i, days in enumerate(ages):
        _jobs(db, 1, name=f"{kw.get('company', '')}{days}-{i}-", **{"event_date": NOW - timedelta(days=days), "company": "Acme", **kw})


def test_the_score_and_its_parts(site):  # noqa: F811
    db, web = site
    _aged(db, *[10] * 5, *[70] * 3, *[100] * 2)
    m = _measured(db)
    assert (m.known, m.over60, m.over90) == (10, 5, 2) and standing.score(m) == 65
    assert standing.score(m, (5, 9)) == 65 and standing.score(m, (5, 10)) == 49       # nine closed ads are too few to tell
    page = web.get("/company/acme/").text
    assert "<b>65/100</b>freshness" in page and "<b>50%</b>older than 60 days" in page and "not proof" in page and "methods/" in page


def test_boards_that_hide_old_dates_give_no_score(site):  # noqa: F811
    """Workday calls everything older "30+ days": its known dates are the fresh ones, and the score would be 100."""
    db, web = site
    _aged(db, *[5] * 12)
    _aged(db, *[30] * 12, source_name="workday")
    assert standing.score(_measured(db)) is None and standing.summary(_measured(db))["median_age_days"] is None
    page = web.get("/company/acme/").text
    assert "/100" not in page and "does not tell when each ad was published" in page


def test_an_ad_that_comes_back_with_the_same_text(site):  # noqa: F811
    db, _ = site
    old = dict(company="Acme", text_hash="same", first_seen_at=NOW - timedelta(days=60), closed_at=NOW - timedelta(days=20))
    _jobs(db, 1, name="Engineer", **old)
    _jobs(db, 1, name="Developer", company="Acme", text_hash="same", first_seen_at=NOW - timedelta(days=10))
    assert standing.reposts(db, now=NOW) == {"Acme": (1, 1)}
    _jobs(db, 1, name="elsewhere", **{**old, "text_hash": "other", **SF})
    _jobs(db, 1, name="berlin", company="Acme", text_hash="other", first_seen_at=NOW - timedelta(days=10))      # another city
    _jobs(db, 1, name="twin", **{**old, "text_hash": "twin"})
    _jobs(db, 1, name="twin2", company="Acme", text_hash="twin", first_seen_at=NOW - timedelta(days=50))        # was open beside it
    _jobs(db, 1, name="unread", **{**old, "text_hash": None})
    assert standing.reposts(db, now=NOW) == {"Acme": (1, 3)}
