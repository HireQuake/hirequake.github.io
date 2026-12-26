"""
Career sites on SAP SuccessFactors: HCLTech, EY, Capgemini, Wipro, ZF and others.

Every such site publishes all its jobs in one feed made for job search engines
(googlefeed.xml), with the town, the country and the full text. robots.txt
closes the application forms, not the feed or the ads.

The feed has no date. As with HRMOS, the jobs of a site read for the first time
get none, and one that appears later is dated by the day it was first seen.

A large site's feed is 80 MB and takes minutes, so it is read as a stream.
"""
import html
import re
from datetime import datetime, timezone

import requests

from app.skills import extract, plain_text
from ingestion import boards, geo_report
from ingestion.ats_fetcher import _dedupe_key, workplace
from ingestion.tech_roles import is_tech

FEED = "https://{host}/googlefeed.xml"
SEEN = set()        # sites read before, filled in by enterprise_fetcher.run

_ITEM = re.compile(r"<item>(.*?)</item>", re.S)


def _field(item, tag):
    found = re.search(rf"<{tag}>(.*?)</{tag}>", item, re.S)
    text = re.sub(r"^\s*<!\[CDATA\[|\]\]>\s*$", "", found[1]) if found else ""
    return html.unescape(text).strip()


def place_of(location):
    """(wording, place) of "Noida, UP, IN, 201305", "Yokohama, 14, JP, 231-0023" or "SG"."""
    parts = [p.strip() for p in location.split(",") if p.strip()]
    if len(parts) > 1 and not re.fullmatch(r"[A-Z]{2}", parts[-1]):
        parts.pop()                                         # the postcode
    if not parts or not re.fullmatch(r"[A-Z]{2}", parts[-1]):
        return location, geo_report.locate(location) if location else None
    country = parts.pop()
    # A state helps in the US, Canada, India and Australia; elsewhere it is often a number.
    names = [p for p in parts if not re.search(r"\d", p)]
    place = geo_report.locate(", ".join(names), country) if names else None
    if not place and len(names) > 1:
        place = geo_report.locate(names[0], country)
    return ", ".join([*names, country]), place or geo_report.locate(country, country)


def parse_item(item, host, now=None):
    title, location = _field(item, "title"), _field(item, "g:location")
    title = title.removesuffix(f"({location})").strip()
    if not title or not is_tech(title):
        return None
    wording, place = place_of(location)
    if not place:
        return None
    text = html.unescape(_field(item, "description"))
    number = _field(item, "g:id")
    return {
        "kind": "hiring", "company": boards.display_name("successfactors", host), "title": title, "city": wording, **place,
        "event_date": (now or datetime.now(timezone.utc)) if host in SEEN else None,
        "source_name": "successfactors", "source_url": _field(item, "link"), "confidence": "high", "raw_snippet": wording,
        "workplace": workplace(f"{title} {location}"), "skills": extract(title, text), "text": plain_text(text), "dedupe_key": _dedupe_key("successfactors", f"{host}:{number}"),
    }


def items(chunks):
    """The <item> elements of a feed that arrives in pieces. Raises when it breaks off."""
    rest = ""
    for chunk in chunks:
        rest += chunk
        last = 0
        for found in _ITEM.finditer(rest):
            yield found[1]
            last = found.end()
        rest = rest[last:]
    if "</rss>" not in rest:
        raise ValueError("the feed broke off")


def _chunks(response):
    response.encoding = "utf-8"
    return response.iter_content(1 << 20, decode_unicode=True)


def fetch_successfactors(host):
    with requests.get(FEED.format(host=host), headers={"User-Agent": boards.AGENT}, timeout=120, stream=True) as response:
        response.raise_for_status()
        events = {}
        for item in items(_chunks(response)):
            event = parse_item(item, host)
            if event:
                events[event["dedupe_key"]] = event
    return list(events.values())
