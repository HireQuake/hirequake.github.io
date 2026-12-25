"""A job published in several cities is one job, in every number the site shows."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from tests.map_rows import unpack
from app.jobkey import job_key  # noqa: E402
from app.routers import events as events_module  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402
from tests.test_live_view import NOW, client, session  # noqa: E402,F401


def same(a, b):
    return job_key("Acme", *a) == job_key("Acme", *b)


@pytest.mark.parametrize("a, b", [
    (("Data Engineer", "SQL", "Berlin", None, "DE"), ("Data  engineer", "SQL", "Paris", None, "FR")),
    (("Data Engineer - Berlin", "SQL", "Berlin, Germany", None, "DE"), ("Data Engineer - Paris", "SQL", "Paris", None, "FR")),
    (("Data Engineer (Germany)", "", "Berlin", None, "DE"), ("Data Engineer (Remote)", "", "Lisbon", None, "PT")),
    (("Entwickler (m/w/d)", "", "Köln", None, "DE"), ("Entwickler (w/m/d)", "", "Bonn", None, "DE")),
])
def test_one_job(a, b):
    assert same(a, b)


@pytest.mark.parametrize("a, b", [
    (("Software Engineer", "Go", "Berlin", None, "DE"), ("Software Engineer", "Java", "Berlin", None, "DE")),
    (("Software Engineer, Payments", "", "Berlin", None, "DE"), ("Software Engineer, Search", "", "Berlin", None, "DE")),
    (("C++ Developer", "", "Berlin", None, "DE"), ("C Developer", "", "Berlin", None, "DE")),
    (("Engineer II", "", "Berlin", None, "DE"), ("Engineer III", "", "Berlin", None, "DE")),
])
def test_different_jobs(a, b):
    assert not same(a, b)


def test_a_title_that_is_only_a_place_is_kept():
    assert not same(("Berlin", "", "Berlin", None, "DE"), ("Paris", "", "Paris", None, "FR"))


def _ad(key, city, lat, country="DE", **more):
    return dict(kind="hiring", company="Acme", title="Data Engineer", city=city, country=country, lat=lat, lon=10.0,
                event_date=NOW, source_name="greenhouse", confidence="high", dedupe_key=key, source_url=f"https://x/{key}", skills="Python|SQL", **more)


def test_every_number_counts_the_job_once(client, session):
    events_module._map_cache.clear()
    db = session()
    upsert_events(db, [_ad("1", "Berlin", 52.5), _ad("2", "Berlin", 52.5), _ad("3", "Paris", 48.8, "FR"),
                       _ad("4", "Berlin", 52.5) | {"title": "Designer", "skills": ""}])
    db.commit()
    db.close()
    assert client.get("/api/stats").json()["hiring"] == 2
    assert client.get("/api/companies").json()[0]["hiring_count"] == 2
    assert client.get("/api/companies/Acme").json()["hiring_count"] == 2
    assert {r["country"]: r["hiring_count"] for r in client.get("/api/stats/by-country").json()} == {"DE": 2, "FR": 1}
    page = client.get("/company/acme/").text
    assert "<b>2</b>open tech jobs" in page and page.count("Data Engineer</") <= 1 and "Paris" in page

    payload = client.get("/api/map").json()
    rows = unpack(payload)
    # Two ads in Berlin are one icon, Paris is another of the same job.
    engineers = [r for r in rows if r["title"] == "Data Engineer"]
    assert len(engineers) == 2 and engineers[0]["job"] == engineers[1]["job"] is not None
    assert engineers[0]["skills"] == ["Python", "SQL"]
    assert next(r for r in rows if r["title"] == "Designer").get("job") is None
    # The addresses of exactly these ads come separately.
    assert client.get("/api/links").json() == {str(r["id"]): f"https://x/{r['id']}" for r in rows}


def test_reading_the_text_later_updates_the_stored_ad(session):
    db = session()
    upsert_events(db, [_ad("1", "Berlin", 52.5) | {"skills": None}])
    db.commit()
    upsert_events(db, [_ad("1", "Berlin", 52.5)])
    db.commit()
    # A run that did not read the text keeps what is known.
    upsert_events(db, [_ad("1", "Berlin", 52.5) | {"skills": None}])
    db.commit()
    row = db.query(events_module.Event).one()
    assert (row.skills, row.job_key) == ("Python|SQL", job_key("Acme", "Data Engineer", "Python|SQL", "Berlin", None, "DE"))
    db.close()
