"""What was opened and taken down since a past day."""
from datetime import timedelta

import pytest

from app import changes
from app.routers import job_pages
from tests.test_job_pages import _jobs
from tests.test_offices import SF
from tests.test_pages import NOW, site  # noqa: F401


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()
    changes._followed.clear()


def _days(n):
    return NOW - timedelta(days=n)


def _history(db, days=40):
    """One employer collected every day; another only a gap ago."""
    for day in range(days, 0, -4):
        _jobs(db, 1, name=f"steady{day}-", company="Steady", first_seen_at=_days(day))


def test_opened_and_closed_are_counted_at_the_same_employers(site):  # noqa: F811
    db, web = site
    _history(db)                                                                    # 3 before day 30, 7 later
    _jobs(db, 2, name="gone", company="Steady", first_seen_at=_days(39), closed_at=_days(5))
    _jobs(db, 1, name="blink", company="Steady", first_seen_at=_days(9), closed_at=_days(5))
    _jobs(db, 30, name="new", company="Newcomer", first_seen_at=_days(8))
    since = changes.since_when(db)
    assert since.date() == _days(30).date()
    rows = changes.rows_since(db.query(changes.Event).filter_by(company="Steady"), db, since).all()
    assert vars(changes.movements(rows, since, lambda e: ["all"])["all"]) == dict(then=5, now=10, opened=8, closed=3)
    b = job_pages.board(db)
    assert b.followed == 1 and all((m.then, m.now, m.opened, m.closed) == (5, 10, 8, 3) for m in (b.moves["all"], b.moves["where", "berlin"]))
    page = web.get("/company/steady/").text
    assert "<b>+5</b>jobs since " in page and "Change since" in page
    assert "<b>+5</b>jobs since " in web.get("/jobs/tech/berlin/").text


def test_a_new_employer_and_a_long_gap_are_no_growth(site):  # noqa: F811
    db, web = site
    _jobs(db, 5, name="old", company="Acme", first_seen_at=_days(100))
    _jobs(db, 12, name="now", company="Acme", first_seen_at=_days(2))
    assert changes.since_when(db) is None and changes.since_when(db, "Acme") is None and changes.since_when(db, "Nobody") is None
    assert "jobs since" not in web.get("/company/acme/").text
    ready = (_days(2).replace(hour=0) + timedelta(days=8)).strftime("%Y-%m-%d")
    assert f"will be shown from {ready}" in web.get("/market/").text


def test_an_ad_that_is_no_longer_checked_is_neither_open_nor_closed(site):  # noqa: F811
    db, _ = site
    _history(db)
    _jobs(db, 4, name="lost", company="Steady", first_seen_at=_days(39), last_seen_at=_days(20), **SF)
    since = changes.since_when(db)
    assert changes.rows_since(db.query(changes.Event), db, since).count() == 10


def test_the_market_shows_what_moved(site, monkeypatch):  # noqa: F811
    db, web = site
    monkeypatch.setattr(job_pages, "ENOUGH_THEN", 2)
    _history(db)
    page = web.get("/market/").text
    assert "What has changed" in page and "+233.3%" in page and 'href="../jobs/tech/germany/"' in page
