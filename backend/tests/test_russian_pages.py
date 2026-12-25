"""The pages under /ru/: every text translated, every link leads somewhere."""
import posixpath
import re
from datetime import timedelta

import pytest

from app import changes, pagetext
from app.routers import job_pages, pages
from tests.test_job_pages import _jobs
from tests.test_offices import SF
from tests.test_pages import NOW, _add, site  # noqa: F401

ALMATY = dict(city="Almaty, Kazakhstan", region=None, country="KZ", lat=43.252, lon=76.912, location_precision="city")


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()
    changes._followed.clear()
    pagetext.missing.clear()


def _fill(db):
    for i, title in enumerate(("Security Engineer", "Data Analyst", "Office IT")):
        _jobs(db, 40, name=f"a{i}", company="Acme", title=title, first_seen_at=NOW - timedelta(days=40), event_date=NOW - timedelta(days=200 * (i == 2)))
    for day in range(36, 0, -4):
        _jobs(db, 2, name=f"d{day}", company="Acme", first_seen_at=NOW - timedelta(days=day), salary_min=100000, salary_max=120000, salary_currency="USD", salary_period="year", **SF)
    _jobs(db, 20, name="k", company="Kaspi", **ALMATY)
    _jobs(db, 1, name="s", company="Small", first_seen_at=NOW, city=None, lat=51.0, lon=9.0, location_precision="country")
    for _ in range(32):
        _add(db, **SF)
    _add(db, headcount=None, city="Berlin", region=None, country="DE", lat=52.52, lon=13.41)


def test_texts_and_links(site):  # noqa: F811
    db, web = site
    _fill(db)
    every, _ = pages.page_paths(db)
    ru = [p for p in every if p.startswith("ru/")]
    assert {"ru/layoffs/", "ru/layoffs/california/", "ru/market/", "ru/jobs/", "ru/company/", "ru/company/acme/", "ru/company/kaspi/",
            "ru/jobs/go/", "ru/jobs/go/almaty/", "ru/jobs/tech/berlin/"} <= set(ru)
    assert "ru/company/small/" not in ru and "ru/jobs/go/berlin/" not in ru
    links = set()
    for path in ru:
        page = web.get(f"/{path}")
        assert page.status_code == 200 and '<html lang="ru">' in page.text, path
        assert f'hreflang="en" href="https://example.org/Jobmap/{path[3:]}"' in page.text
        for href in re.findall(r'href="([^"]*)"', page.text):
            if not href.startswith("http"):
                target = posixpath.normpath(posixpath.join("/" + path, href.partition("?")[0]))
                links.add(target + "/" * (href.partition("?")[0].endswith("/") and target != "/"))
    assert not pagetext.missing
    known = {f"/{p}" for p in every} | {f"/{p}feed.xml" for p in every if not p.startswith("ru/")} | {"/", "/favicon.svg", "/pages.css"}
    assert links <= known, sorted(links - known)[:9]
    assert "/company/small/" in links


def test_wording(site):  # noqa: F811
    db, web = site
    _fill(db)
    pages.page_paths(db)
    assert "<h1>Вакансии Go: Алматы</h1>" in web.get("/ru/jobs/go/almaty/").text
    assert "<h1>Удалённые IT-вакансии: Германия</h1>" in web.get("/ru/jobs/remote/germany/").text
    assert "<h1>Вакансии: безопасность</h1>" in web.get("/ru/jobs/security/").text
    acme = web.get("/ru/company/acme/").text
    assert "Acme: вакансии и сокращения" in acme and "Сан-Франциско, CA" in acme and "Берлин, Германия" in acme and "Изменение с" in acme
    assert "3\u00a0840 человек" in acme
    english = web.get("/company/acme/").text        # the language of one request does not leak into the next
    assert "Acme: hiring and layoffs" in english and 'href="../../ru/company/acme/"' in english and "человек" not in english
    assert "/ru/" not in web.get("/company/small/").text


@pytest.mark.parametrize("n, text", [(1, "1 вакансия"), (3, "3 вакансии"), (11, "11 вакансий"), (12, "12 вакансий"), (21, "21 вакансия"), (105, "105 вакансий")])
def test_numbers(n, text):
    token = pagetext.LANG.set("ru")
    assert pagetext.count(n, "job") == text
    pagetext.LANG.reset(token)
