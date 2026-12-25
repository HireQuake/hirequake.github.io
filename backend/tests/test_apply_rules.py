"""The rules of today on the ads of yesterday, and the cases a check by hand found."""
import pytest

from app.canonical import known_as
from app.places import resolve
from app.roles import classify
from ingestion import apply_rules
from ingestion.tech_roles import is_tech
from tests.test_job_pages import _jobs
from tests.test_pages import _add, site  # noqa: F401


@pytest.mark.parametrize("title, role, level", [
    ("Security Data Engineer", "data", "mid"), ("DevSecOps Engineer", "infra", "mid"), ("Senior Systemutvecklare", "software", "senior"),
    ("Associate Director, Data Science", "data", "lead"), ("Senior Associate, Software Engineer", "software", "senior"),
    ("Product Manager, Payments", "product", "mid"), ("Senior Manager, Software Engineering", "software", "lead"),
])
def test_roles_and_levels(title, role, level):
    assert classify(title) == (role, level)


@pytest.mark.parametrize("title", ["CNC Programmer", "Construction Quality Engineer", "Senior Landfill Engineer", "QHSE Engineer", "Business Developer"])
def test_other_trades_are_no_tech_jobs(title):
    assert not is_tech(title)


@pytest.mark.parametrize("title", ["Electronic Trading Developer", "Security Engineer", "IT Advisory Consultant", "Construction Software Engineer"])
def test_tech_jobs_stay(title):
    assert is_tech(title)


def test_places():
    assert resolve("Washington, District of Columbia").region == "DC"
    assert resolve("Bay Area Office").region == "CA" and resolve("Starbase, TX").region == "TX"


def test_names():
    assert known_as("Faurecia") == "Forvia" and known_as("CARTA") != known_as("Carta")


def test_stored_ads_follow_the_rules(site):  # noqa: F811
    db, _ = site
    _jobs(db, 1, name="good", company="Faurecia", title="Software Engineer", city="Washington, District of Columbia", region="WA", country="US",
          lat=47.4, lon=-120.5, location_precision="state")
    _jobs(db, 1, name="bad", title="CNC Programmer")
    _jobs(db, 1, name="own", title="CNC Programmer", source_name="jobtech_se")     # chosen there by the service's own groups
    _add(db, company="Acme")
    apply_rules.run(db)
    rows = {(e.dedupe_key, e.source_name): e for e in db.query(apply_rules.Event) if e.kind == "hiring"}
    good, own = sorted(rows.values(), key=lambda e: e.source_name)
    assert own.source_name == "jobtech_se"
    assert (good.company, good.region, good.location_precision) == ("Forvia", "DC", "city")
    assert db.query(apply_rules.Event).filter_by(kind="layoff").count() == 1


def test_a_feed_survives_a_job_without_a_date(site):  # noqa: F811
    db, web = site
    _jobs(db, 2, company="Acme", event_date=None)
    assert web.get("/company/acme/feed.xml").status_code == 200
