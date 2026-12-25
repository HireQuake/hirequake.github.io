"""Layoff, state and company pages, their feeds, and the static copy of them."""
import re
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import export_static  # noqa: E402
from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Event  # noqa: E402
from app.routers.pages import company_index, slugify  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
NOW = datetime.utcnow()


def _add(db, **kw):
    n = db.query(Event).count()
    base = dict(kind="layoff", company="Acme", title="WARN notice", headcount=120, city="Paris", region="TX",
                country="US", lat=33.6, lon=-95.5, event_date=NOW - timedelta(days=3), source_name="warn_act",
                source_url="https://data.texas.gov/d/x", confidence="high", dedupe_key=f"k{n}")
    if kw.get("kind") == "hiring":
        base.update(headcount=None, title="Engineer", last_seen_at=NOW, first_seen_at=NOW, source_name="greenhouse")
    db.add(Event(**{**base, **kw}))
    db.commit()


@pytest.fixture
def site(monkeypatch):
    engine = sa.create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(export_static, "SessionLocal", Session)
    monkeypatch.setenv("SITE_URL", "https://example.org/Jobmap")
    yield db, TestClient(app)
    if previous:
        app.dependency_overrides[get_db] = previous
    else:
        app.dependency_overrides.pop(get_db)


def test_a_notice_reaches_the_list_its_state_and_its_company(site):
    db, web = site
    _add(db), _add(db, headcount=80)
    for path in ("/layoffs/", "/layoffs/texas/", "/company/acme/"):
        page = web.get(path)
        assert page.status_code == 200, path
        assert "Acme" in page.text and "120" in page.text and "Paris, TX" in page.text
    assert web.get("/layoffs/ohio/").status_code == 404
    assert web.get("/company/nobody/").status_code == 404


def test_text_from_sources_cannot_inject_markup_or_script_links(site):
    db, web = site
    evil = '<script>alert(1)</script>"'
    _add(db, kind="hiring", company=evil, title=evil, city=evil, source_url="javascript:alert(1)")
    _add(db, company=evil, city=evil, source_url="javascript:alert(1)")
    slug = slugify(evil)
    for path in ("/layoffs/", "/layoffs/texas/", "/company/", f"/company/{slug}/", "/layoffs/feed.xml",
                 f"/company/{slug}/feed.xml"):
        body = web.get(path)
        assert body.status_code == 200, path
        assert "<script" not in body.text and "javascript:" not in body.text, path


def test_feeds_are_valid_and_keep_their_ids_when_the_database_is_rebuilt(site):
    db, web = site
    _add(db, company="A & B\x0b <Co>", dedupe_key="stable")
    first = ET.fromstring(web.get("/layoffs/feed.xml").content)
    uid = first.find(f"{ATOM}entry/{ATOM}id").text
    db.query(Event).delete()
    _add(db, company="Other", dedupe_key="other"), _add(db, company="A & B <Co>", dedupe_key="stable")
    ids = [e.find(f"{ATOM}id").text for e in ET.fromstring(web.get("/layoffs/feed.xml").content).iter(f"{ATOM}entry")]
    assert uid in ids and len(set(ids)) == 2


def test_demo_closed_and_future_rows_stay_out(site):
    db, web = site
    _add(db, company="Demo Co", confidence="demo")
    _add(db, company="Typo Co", event_date=NOW + timedelta(days=400))
    _add(db, kind="hiring", company="Gone Co", closed_at=NOW)
    text = web.get("/layoffs/").text + web.get("/company/").text
    for name in ("Demo Co", "Typo Co", "Gone Co"):
        assert name not in text


def test_a_single_old_notice_gets_no_page_of_its_own(site):
    db, _ = site
    _add(db, company="Once"), _add(db, company="Twice"), _add(db, company="Twice")
    assert company_index(db) == {"twice": "Twice"}


def test_similar_names_get_different_addresses():
    assert slugify("Stripe") == "stripe" and slugify("Grafana Labs") == "grafana-labs"
    assert len({slugify(n) for n in ("A+B", "A B", "A/B", "A&B", "日本", "中国")}) == 6
    assert all("/" not in slugify(n) and slugify(n) for n in ("A/B", "日本", "..", "../x"))


def test_static_copy_has_every_page_in_the_sitemap_and_no_broken_links(site, tmp_path):
    import re
    db, web = site
    _add(db), _add(db), _add(db, kind="hiring", company="Stripe")
    from tests.test_job_pages import _jobs
    from app.routers import job_pages
    job_pages._boards.clear()
    _jobs(db, 16)
    old = tmp_path / "company" / "left-the-data"
    old.mkdir(parents=True)
    export_static._write_pages(web, tmp_path)
    assert not old.exists()

    locs = [e.text for e in ET.parse(tmp_path / "sitemap.xml").iter() if e.tag.endswith("loc")]
    assert "https://example.org/Jobmap/company/stripe/" in locs
    assert "https://example.org/Jobmap/jobs/remote-python/berlin/" in locs
    for loc in locs[1:]:
        assert (tmp_path / loc.removeprefix("https://example.org/Jobmap/") / "index.html").is_file(), loc
    for page in tmp_path.rglob("index.html"):
        for href in re.findall(r'href="([^"]+)"', page.read_text(encoding="utf-8")):
            path = href.split("?")[0]
            if href.startswith("http") or path.endswith("favicon.svg"):
                continue
            target = (page.parent / path).resolve()
            if target == tmp_path.resolve():
                continue  # the map itself, built by Vite
            assert (target / "index.html").is_file() or target.is_file(), f"{page}: {href}"


def test_the_map_links_only_to_pages_that_exist(site):
    db, web = site
    _add(db, kind="hiring", company="Stripe"), _add(db, company="Once")
    pages = {c["company"]: c["page"] for c in web.get("/api/companies").json()}
    assert pages == {"Stripe": "company/stripe/", "Once": None}


def test_names_that_differ_in_capitals_have_pages_of_their_own(site):
    db, web = site
    _add(db, kind="hiring", company="ATOMS", title="Robot Engineer")
    _add(db, kind="hiring", company="Atoms", title="Web Engineer")
    hrefs = {name: href for href, name in re.findall(r'<a href="([^"]+)">(ATOMS|Atoms)</a>', web.get("/company/").text)}
    assert len(set(hrefs.values())) == 2
    assert "Robot Engineer" in web.get(f"/company/{hrefs['ATOMS']}").text
    assert "Web Engineer" in web.get(f"/company/{hrefs['Atoms']}").text
