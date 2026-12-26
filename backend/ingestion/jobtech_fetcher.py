"""
All tech jobs in Sweden, from the public employment service.

Arbetsförmedlingen publishes Platsbanken, the national job site, as open data
under CC0. The JobSearch API needs no key and gives coordinates. Unlike the
company boards this is a whole national market, about 3,300 tech ads.

The text of an ad is read once, for the skills it names. Neither the text nor
the contact persons are stored.

    python -m ingestion.jobtech_fetcher
"""
import hashlib
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Event  # noqa: E402
from app.skills import extract  # noqa: E402
from ingestion import geo_report  # noqa: E402
from ingestion.close_stale import close_stale  # noqa: E402
from ingestion.details import workplace  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402

URL = "https://jobsearch.api.jobtechdev.se/search"
SOURCE = "jobtech_se"
SWEDEN = ZoneInfo("Europe/Stockholm")
DATA_IT = "apaJ_2ja_LuF"          # the occupation field "Data/IT"
PAGE = 100
MAX_PAGES = 100
# Only what is stored; the texts are 95% of the traffic and are asked for
# only on pages with an ad that has not been read.
FIELDS = ("total{value},hits{id,webpage_url,headline,employer{name},publication_date,workplace_model{label},"
          "workplace_address{municipality,country,coordinates}}")
FIELDS_AND_TEXT = FIELDS.replace("hits{id,", "hits{id,description{text},")


def _key(ad_id):
    return hashlib.sha256(f"jobtech:{ad_id}".encode()).hexdigest()


def _utc(text):
    """The API gives Swedish local time without saying so."""
    return datetime.fromisoformat(text).replace(tzinfo=SWEDEN).astimezone(timezone.utc).replace(tzinfo=None)


def parse(hit):
    title, company = hit.get("headline"), canonicalize_company((hit.get("employer") or {}).get("name") or "")
    address = hit.get("workplace_address") or {}
    if not title or not company or not hit.get("id") or address.get("country") not in (None, "Sverige"):
        return None
    place = geo_report.locate(address.get("municipality"), "SE")
    if not place:
        return None
    lon, lat = (address.get("coordinates") or [None, None])[:2]
    if lat and lon and 55 < lat < 70 and 10 < lon < 25:
        # A street address or the middle of a postcode: at least the town.
        place = {**place, "lat": round(lat, 3), "lon": round(lon, 3), "location_precision": "city"}
    text = (hit["description"] or {}).get("text") or "" if "description" in hit else None
    return {
        "kind": "hiring", "company": company, "title": title, "city": address.get("municipality"), **place,
        "event_date": _utc(hit["publication_date"]), "source_name": SOURCE,
        "source_url": hit.get("webpage_url"), "confidence": "high", "raw_snippet": None,
        "workplace": workplace((hit.get("workplace_model") or {}).get("label")),
        "skills": None if text is None else extract(title, text),
        "text": text,
        "dedupe_key": _key(hit["id"]),
    }


def fetch_all(get=requests.get, read=frozenset()):
    """
    Every current ad. The API stops at 2,100 per question, so each page asks
    for what was published before the last ad of the previous one. `read` are
    the dedupe keys of ads whose text is already known.
    """
    ads, before, total = {}, None, None
    for _ in range(MAX_PAGES):
        params = {"occupation-field": DATA_IT, "limit": PAGE, "sort": "pubdate-desc"}
        if before:
            params["published-before"] = before

        def ask(fields):
            response = get(URL, params=params, headers={"X-Fields": fields, "Accept": "application/json"}, timeout=60)
            response.raise_for_status()
            return response.json()

        payload = ask(FIELDS)
        if any(_key(h["id"]) not in read for h in payload["hits"]):
            payload = ask(FIELDS_AND_TEXT)
        total = total or payload["total"]["value"]
        fresh = [h for h in payload["hits"] if h["id"] not in ads]
        ads.update((h["id"], h) for h in fresh)
        if len(payload["hits"]) < PAGE or not fresh:
            break
        # One second later than the last ad, so that ads sharing its second
        # are asked for again and not skipped.
        last = datetime.fromisoformat(payload["hits"][-1]["publication_date"]) + timedelta(seconds=1)
        before = last.strftime("%Y-%m-%dT%H:%M:%S")
    if not total or len(ads) < total * 0.9:
        raise RuntimeError(f"only {len(ads)} of {total} Swedish ads were received")
    return list(ads.values())


def run():
    started = datetime.utcnow()
    geo_report.reset()
    db = SessionLocal()
    try:
        read = {key for (key,) in db.query(Event.dedupe_key).filter(Event.source_name == SOURCE, Event.skills.isnot(None), Event.text_hash.isnot(None))}
        events = [event for event in map(parse, fetch_all(read=read)) if event]
        inserted, skipped = upsert_events(db, events, seen_at=started)
        close_stale(db, [SOURCE], started)
        db.commit()
    finally:
        db.close()
    geo_report.print_summary()
    print(f"Sweden: {inserted} new ads, {skipped} updated.")
    return inserted, skipped


if __name__ == "__main__":
    run()
