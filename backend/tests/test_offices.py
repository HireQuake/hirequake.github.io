"""What a company looks for in each city, and whom it let go there."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app import offices
from app.routers import job_pages
from tests.test_job_pages import BERLIN, _jobs
from tests.test_pages import NOW, _add, site  # noqa: F401

SF = dict(city="San Francisco, CA", region="CA", country="US", lat=37.77493, lon=-122.41942, location_precision="city")


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()


def _ad(**kw):
    return SimpleNamespace(**{**dict(title="Engineer", event_date=NOW, headcount=None), **BERLIN, **kw})


def test_an_ad_for_two_cities_counts_in_both():
    ad = _ad(**{**SF, "city": "San Francisco, California; New York, New York"})
    cities, nowhere = offices.offices([[ad]], [])
    assert sorted(c.name for c in cities) == ["New York", "San Francisco"] and nowhere == 0
    for c in cities:        # the state belongs to the first city only
        assert offices.state_of(c.ads, c.at) == ("CA" if c.name == "San Francisco" else None)


def test_one_job_counts_once_in_a_city_and_a_country_is_no_city():
    cities, nowhere = offices.offices([[_ad(), _ad()], [_ad(location_precision="country")]], [])
    assert [(c.name, c.jobs) for c in cities] == [("Berlin", 1)] and nowhere == 1


@pytest.mark.parametrize("text", ["Germany Berlin", "Berlin, Germany", "BERLIN", "Berlin Germany"])
def test_the_name_of_a_city_comes_without_its_country(text):
    ad = _ad(city=text)
    assert offices.city_name([ad], offices.points(ad)[0]) == "Berlin"


def test_a_notice_belongs_to_the_city_within_a_few_kilometres():
    at = (37.775, -122.419, "US")
    assert offices.near(at, _ad(**{**SF, "lat": 37.80}))
    assert not offices.near(at, _ad(**{**SF, "lat": 37.90}))
    assert not offices.near(at, _ad(**{**SF, "location_precision": "state"}))


def test_the_company_page_and_the_city_page_agree(site):  # noqa: F811
    db, web = site
    _jobs(db, 12, company="Acme", title="Senior Data Engineer", **SF)
    _jobs(db, 3, name="old", company="Acme", event_date=NOW - timedelta(days=400), **SF)
    _add(db, headcount=77, **SF)
    _add(db, headcount=500, event_date=NOW - timedelta(days=900), **SF)
    job_pages.board(db)
    company = web.get("/company/acme/").text
    table = company.split("<h2>By city</h2>")[1].split("</table>")[0]
    assert 'href="../../jobs/tech/san-francisco/">San Francisco, CA</a></td><td class=n>12</td>' in table
    assert "Data <b>12</b>" in table and "senior 12" in table and "77 people" in table and "500" not in table
    assert "more than six months are left out: 3." in table
    city = web.get("/jobs/tech/san-francisco/").text
    assert "Who is hiring, and for what" in city and "Layoffs in this city" in city
    assert "<b>77</b>people in layoff notices" in city and "<b>12</b>open jobs" in city


def test_no_jobs_here_does_not_mean_no_hiring(site):  # noqa: F811
    db, web = site
    _add(db), _add(db, headcount=80)
    page = web.get("/company/acme/").text
    assert "does not mean that it is not hiring" in page and "By city" not in page
