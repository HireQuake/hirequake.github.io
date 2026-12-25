"""
Parser tests for the new ATS vendors (Ashby, Recruitee,
Workable) and Workday.

Same discipline as every other ingestion test here: synthetic fixtures
shaped like each vendor's documented response, no live network. That has a
known ceiling -- fixtures encode what I *believe* the response looks like,
so they can't catch a wrong field name -- which is why both this module and
the fetchers say plainly that nothing here has touched a live API yet.
What they do catch is the logic around the parse: filtering, location
handling, dedupe-key stability, and not exploding on malformed input.

Run:
    python -m pytest tests/test_ats_fetchers.py -v
"""
import os
import sys
import pytest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ingestion.ats_fetcher import (  # noqa: E402
    parse_ashby, parse_recruitee, parse_workable,
)
from ingestion.workday_fetcher import parse_workday, parse_posted_on  # noqa: E402


# --- Ashby ---------------------------------------------------------------

ASHBY = {"jobs": [
    {"id": "a1", "title": "Senior Backend Engineer", "location": "Berlin",
     "jobUrl": "https://jobs.ashbyhq.com/acme/a1", "publishedAt": "2026-07-01T10:00:00Z",
     "isListed": True},
    {"id": "a2", "title": "Office Manager", "location": "Berlin", "isListed": True},
    {"id": "a3", "title": "Data Engineer", "location": "Berlin", "isListed": False},
]}


def test_ashby_keeps_it_roles_only():
    out = parse_ashby(ASHBY, "acme")
    assert [e["title"] for e in out] == ["Senior Backend Engineer"]


def test_ashby_skips_unlisted_jobs():
    """isListed=False means the board is hiding it -- treat it as not open."""
    titles = [e["title"] for e in parse_ashby(ASHBY, "acme")]
    assert "Data Engineer" not in titles


def test_ashby_sets_source_and_confidence():
    e = parse_ashby(ASHBY, "acme")[0]
    assert e["source_name"] == "ashby"
    assert e["confidence"] == "high"  # first-party ATS feed
    assert e["kind"] == "hiring"


# --- Recruitee / Workable ------------------------------------------------

def test_recruitee_parses_offers():
    payload = {"offers": [
        {"id": 7, "title": "DevOps Engineer", "city": "Amsterdam", "country": "Netherlands",
         "careers_url": "https://acme.recruitee.com/o/devops", "published_at": "2026-06-30"},
    ]}
    e = parse_recruitee(payload, "acme")[0]
    assert e["source_name"] == "recruitee"
    assert e["city"] == "Amsterdam, Netherlands"
    assert e["event_date"].year == 2026


def test_workable_parses_jobs():
    payload = {"jobs": [
        {"shortcode": "ABC123", "title": "Frontend Developer", "city": "London",
         "country": "United Kingdom", "url": "https://apply.workable.com/acme/j/ABC123",
         "published_on": "2026-07-05"},
    ]}
    e = parse_workable(payload, "acme")[0]
    assert e["source_name"] == "workable"
    assert e["source_url"].endswith("ABC123")


# --- shared robustness ---------------------------------------------------

def test_all_parsers_survive_empty_and_malformed_input():
    """
    One vendor changing a key shouldn't take down a whole ingestion run, so
    every parser must degrade rather than raise.
    """
    for parser in (parse_ashby, parse_recruitee, parse_workable):
        assert parser({}, "acme") == []
        assert parser(None, "acme") == []
        assert parser({"jobs": None, "content": None, "offers": None}, "acme") == []


def test_unknown_location_is_dropped_not_guessed():
    payload = {"jobs": [{"id": "x", "title": "Software Engineer",
                         "location": "Somewhere Nobody Has Heard Of", "isListed": True}]}
    assert parse_ashby(payload, "acme") == []


def test_dedupe_key_is_stable_across_runs():
    a = parse_ashby(ASHBY, "acme")[0]["dedupe_key"]
    b = parse_ashby(ASHBY, "acme")[0]["dedupe_key"]
    assert a == b


def test_dedupe_key_differs_between_vendors_for_same_id():
    """
    The same external id at two vendors must not collide -- otherwise one
    company's posting would silently overwrite another's.
    """
    ashby = parse_ashby({"jobs": [{"id": "1", "title": "Software Engineer",
                                   "location": "Berlin", "isListed": True}]}, "acme")[0]
    recruitee = parse_recruitee({"offers": [{"id": "1", "title": "Software Engineer",
                                             "city": "Berlin"}]}, "acme")[0]
    assert ashby["dedupe_key"] != recruitee["dedupe_key"]


# --- Workday -------------------------------------------------------------

WD = {"jobPostings": [
    {"title": "Senior Software Engineer", "locationsText": "London",
     "externalPath": "/job/London/Senior-Software-Engineer_R-1", "postedOn": "Posted 5 Days Ago",
     "bulletFields": ["R-1"]},
    {"title": "Facilities Coordinator", "locationsText": "London",
     "externalPath": "/job/London/Facilities_R-2", "postedOn": "Posted Today"},
    {"title": "Data Engineer", "locationsText": "3 Locations",
     "externalPath": "/job/Multi/Data-Engineer_R-3", "postedOn": "Posted 2 Days Ago"},
]}


def test_workday_parses_and_filters():
    out = parse_workday(WD, "acme", "External", "wd1.myworkdayjobs.com")
    assert [e["title"] for e in out] == ["Senior Software Engineer"]


def test_workday_several_offices_are_shown_at_the_first():
    """
    "3 Locations" is a roll-up, not a place, but the address of the ad names
    the first office. Without one the job is left out rather than guessed.
    """
    def one(path):
        jobs = [{"title": "Data Engineer", "locationsText": "3 Locations", "externalPath": path}]
        return parse_workday({"jobPostings": jobs}, "acme", "External", "wd1.myworkdayjobs.com")
    [event] = one("/job/US-CA-Santa-Clara/Data-Engineer_R-3")
    assert (event["region"], event["location_precision"], event["city"]) == ("CA", "city", "US CA Santa Clara")
    assert one("/job/Multi/Data-Engineer_R-3") == [] and one("/job/3-Locations/Data-Engineer_R-3") == []


def test_workday_reads_every_page_or_fails(monkeypatch):
    from ingestion import workday_fetcher as w
    monkeypatch.setattr(w, "PAUSE", 0)
    jobs = [{"externalPath": f"/job/X/{i}"} for i in range(4500)]

    def server(size, lose=()):
        def page(url, offset, facets):
            own = [j for i, j in enumerate(jobs[:size]) if not facets or i % 3 == int(facets["f"][0])]
            shown = [j for i, j in enumerate(own[:2000]) if i not in lose][offset:offset + w.PAGE_SIZE]
            facet = {"facetParameter": "f", "values": [{"id": str(k), "count": len(jobs[:size][k::3])} for k in range(3)]}
            return {"total": min(2000, len(own)) if offset == 0 else 0, "jobPostings": shown, "facets": [facet]}
        return page
    monkeypatch.setattr(w, "_page", server(45))
    assert len(w.read_postings("u")) == 45
    monkeypatch.setattr(w, "_page", server(4500))       # shown 2,000 at most, so read in parts
    assert len(w.read_postings("u")) == 4500
    # The complete facet has a family too long to be shown, the other covers 40.
    page = server(4500)
    facets = [{"facetParameter": "g", "values": [{"id": "0", "count": 2400}, {"id": "1", "count": 2100}]},
              {"facetParameter": "f", "values": [{"id": "0", "count": 40}]}]
    few = {"total": 40, "jobPostings": jobs[:20]}
    monkeypatch.setattr(w, "_page", lambda url, offset, chosen: few if chosen else {**page(url, offset, chosen), "facets": facets})
    with pytest.raises(RuntimeError):
        w.read_postings("u")
    monkeypatch.setattr(w, "_page", server(300, lose=range(40, 300)))
    with pytest.raises(RuntimeError):                    # else the missing ones would be closed
        w.read_postings("u")


def test_workday_builds_absolute_url_from_external_path():
    e = parse_workday(WD, "acme", "External", "wd1.myworkdayjobs.com")[0]
    assert e["source_url"] == "https://acme.wd1.myworkdayjobs.com/External/job/London/Senior-Software-Engineer_R-1"


def test_workday_uses_the_requisition_as_stable_id():
    """
    externalPath contains the job title, so it changes if the title is
    edited -- which would look like the old posting closed and a new one
    opened, corrupting the lifecycle signal. Prefer the requisition id.
    """
    a = parse_workday(WD, "acme", "External", "wd1.myworkdayjobs.com")[0]["dedupe_key"]
    renamed = {"jobPostings": [dict(WD["jobPostings"][0],
                                    title="Senior Software Engineer II",
                                    externalPath="/job/London/Senior-Software-Engineer-II_R-1")]}
    b = parse_workday(renamed, "acme", "External", "wd1.myworkdayjobs.com")[0]["dedupe_key"]
    assert a == b


def test_workday_empty_payload_is_safe():
    assert parse_workday({}, "acme", "External", "wd1.myworkdayjobs.com") == []
    assert parse_workday(None, "acme", "External", "wd1.myworkdayjobs.com") == []


# --- Workday's relative-date text ----------------------------------------

def test_parse_posted_on_relative_days():
    now = datetime(2026, 7, 20, tzinfo=timezone.utc)
    assert parse_posted_on("Posted 5 Days Ago", now=now) == now - timedelta(days=5)


def test_parse_posted_on_today_and_yesterday():
    now = datetime(2026, 7, 20, tzinfo=timezone.utc)
    assert parse_posted_on("Posted Today", now=now) == now
    assert parse_posted_on("Posted Yesterday", now=now) == now - timedelta(days=1)


def test_parse_posted_on_hours_and_months():
    now = datetime(2026, 7, 20, tzinfo=timezone.utc)
    assert parse_posted_on("Posted 6 Hours Ago", now=now) == now - timedelta(hours=6)
    assert parse_posted_on("Posted 2 Months Ago", now=now) == now - timedelta(days=60)


def test_parse_posted_on_handles_plus_form():
    """Workday renders long-open roles as 'Posted 30+ Days Ago'."""
    now = datetime(2026, 7, 20, tzinfo=timezone.utc)
    assert parse_posted_on("Posted 30+ Days Ago", now=now) == now - timedelta(days=30)


def test_parse_posted_on_falls_back_to_now_not_crash():
    now = datetime(2026, 7, 20, tzinfo=timezone.utc)
    assert parse_posted_on("some unexpected string", now=now) == now
    assert parse_posted_on(None, now=now) == now
    assert parse_posted_on("", now=now) == now


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
