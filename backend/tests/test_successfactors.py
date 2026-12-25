"""Career sites on SAP SuccessFactors, read from their feed for job search engines."""
from datetime import datetime

import pytest

from ingestion import successfactors_fetcher as sf

ITEM = ("<item><title>{title} ({where})</title><description><![CDATA[&lt;p&gt;Docker &amp;amp; Kubernetes&lt;/p&gt;]]></description>"
        "<link>https://jobs.zf.com/job/x/{id}/</link><g:id>{id}</g:id><g:location>{where}</g:location></item>")


def _item(title="DevOps Engineer", where="Noida, UP, IN, 201305", number=7):
    return ITEM.format(title=title, where=where, id=number)


def test_an_ad_has_its_town_and_skills_but_no_date():
    event = sf.parse_item(_item(), "jobs.zf.com")
    assert (event["company"], event["title"], event["city"], event["country"], event["location_precision"]) == (
        "ZF", "DevOps Engineer", "Noida, UP, IN", "IN", "city")
    assert event["skills"] == "Docker|Kubernetes" and event["event_date"] is None
    assert sf.parse_item(_item("Forklift Operator"), "jobs.zf.com") is None


def test_an_ad_that_appears_later_is_dated(monkeypatch):
    monkeypatch.setattr(sf, "SEEN", {"jobs.zf.com"})
    assert sf.parse_item(_item(), "jobs.zf.com", now=datetime(2026, 12, 26))["event_date"] == datetime(2026, 12, 26)


@pytest.mark.parametrize("location, country, precision", [
    ("SG", "SG", "city"), ("PL", "PL", "country"), ("Yokohama, 14, JP, 231-0023", "JP", "city"), ("Dallas, TX, US, 75001", "US", "city"),
    ("Toronto, ON, CA, M5V 1A1", "CA", "city"), ("Taipei, TWN-TWN, TW", "TW", "city"), ("Nowhereville, XX, DE, 1", "DE", "country")])
def test_places(location, country, precision):
    _, place = sf.place_of(location)
    assert (place["country"], place["location_precision"]) == (country, precision)


def test_a_feed_in_pieces_and_a_broken_one():
    feed = "<rss><channel>" + "".join(_item(number=n) for n in range(5)) + "</channel></rss>"
    pieces = [feed[i:i + 37] for i in range(0, len(feed), 37)]
    assert len(list(sf.items(pieces))) == 5
    with pytest.raises(ValueError, match="broke off"):      # otherwise the missing jobs would be closed
        list(sf.items(pieces[:-3]))
