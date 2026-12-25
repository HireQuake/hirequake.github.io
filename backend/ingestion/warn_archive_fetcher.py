"""
WARN notices of the US states whose registers cannot be read here.

CanaryWhistle (CC BY 4.0) copies the registers of 34 states. Many of those
refuse programs or are drawn by a script. Only notices that already took effect
are in it, so states with a register of their own in warn_state_fetcher.py are
taken from there, and from here only for the years before it begins.

    python -m ingestion.warn_archive_fetcher
"""
import csv
import hashlib
import io
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Event  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402
from ingestion.warn_fetcher import _place_us, _try_parse_date  # noqa: E402
from ingestion.warn_state_fetcher import STATE_SOURCES  # noqa: E402

CANARY_URL = "https://huggingface.co/datasets/CanaryWhistle/us-warn-layoffs/resolve/main/canarywhistle-warn-layoffs.csv"
AGENT = {"User-Agent": "pulsemap/0.2 (job market map)"}
SAME = timedelta(days=45)       # one cut is reported by several sources within weeks


def _get(url):
    response = requests.get(url, headers=AGENT, timeout=120)
    response.raise_for_status()
    return response.content.decode("utf-8-sig")


def _key(*parts):
    return hashlib.sha256(":".join(str(p) for p in parts).encode()).hexdigest()


def _name(raw):
    return canonicalize_company(raw).rstrip(" &")


def _already(known, company, area, date):
    """The same employer cutting jobs in the same state within weeks."""
    return any(abs(date - other) <= SAME for other in known.get((company.casefold(), area), ()))


def parse_canary(text, known=None, begins=None):
    """`begins`: {state: first day of the state's own register}, `known`: {(company, state): [dates]}."""
    known, begins = known or {}, begins or {}
    events = {}
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or not {"employer", "state", "employees", "notice_date"} <= set(rows[0]):
        raise ValueError("the CanaryWhistle file has other columns than before")
    for row in rows:
        company, state, date = _name(row["employer"].strip()), row["state"], _try_parse_date(row["notice_date"])
        if not company or not date or (state in begins and date >= begins[state]) or _already(known, company, state, date):
            continue
        city = (row.get("city") or "").strip()
        place = _place_us(city, state, city)
        if not place:
            continue
        lat, lon, region, precision = place
        jobs = int(row["employees"]) if row["employees"].isdigit() and int(row["employees"]) else None
        key = _key("canary", row["employer"], city, state, row["notice_date"], row["effective_date"], jobs)
        events[key] = {
            "kind": "layoff", "company": company, "headcount": jobs,
            "title": f"WARN notice: {jobs} employees affected" if jobs else "WARN notice filed",
            "city": city or None, "region": region, "country": "US", "lat": lat, "lon": lon, "location_precision": precision,
            "event_date": date, "source_name": "canarywhistle", "source_url": row.get("canarywhistle_url") or None,
            "confidence": "high", "raw_snippet": f"{row.get('closure_type')} {row.get('source_agency')}", "dedupe_key": key,
        }
    return list(events.values())


def _known(db):
    known = defaultdict(list)
    for company, where, date in db.query(Event.company, Event.region, Event.event_date).filter(
            Event.kind == "layoff", Event.confidence != "demo", Event.source_name != "canarywhistle", Event.event_date.isnot(None)):
        known[company.casefold(), where].append(date)
    return known


def _begins(db):
    """First day of each state's own register. A mistyped year must not count, so 3% of the dates are skipped."""
    dates = defaultdict(list)
    for state, date in db.query(Event.region, Event.event_date).filter(
            Event.source_name == "warn_act", Event.event_date.isnot(None), Event.region.in_(list(STATE_SOURCES))):
        dates[state].append(date)
    return {state: sorted(days)[len(days) * 3 // 100] for state, days in dates.items() if len(days) >= 15}


def _store(db, source, events):
    """The collection is corrected over time, so what it no longer has is removed here."""
    keys = {e["dedupe_key"] for e in events}
    stored = [k for (k,) in db.query(Event.dedupe_key).filter(Event.source_name == source)]
    if len(keys) < len(stored) / 2:
        raise ValueError(f"{source}: only {len(keys)} events instead of {len(stored)}, nothing changed")
    gone = [k for k in stored if k not in keys]
    for start in range(0, len(gone), 500):
        db.query(Event).filter(Event.dedupe_key.in_(gone[start:start + 500])).delete(synchronize_session=False)
    counts = upsert_events(db, events)
    db.commit()
    print(f"{source}: {counts[0]} new, {counts[1]} known, {len(gone)} removed.")
    return counts


def run():
    text, db = _get(CANARY_URL), SessionLocal()
    try:
        return _store(db, "canarywhistle", parse_canary(text, _known(db), _begins(db)))
    finally:
        db.close()


if __name__ == "__main__":
    run()
