"""
Large job cuts in the EU and Norway: Eurofound's European Restructuring Monitor.

Eurofound is an EU agency. Its correspondents in 28 countries screen the
national press every day and record each announced cut of 100+ jobs (or 10% of
a site of 250+), with a link to the article. For Europe this is what WARN
notices are for the US, except that it is announcements in the press and not
filings, hence confidence "medium".

Reuse is allowed for commercial purposes too, with the source named
(eurofound.europa.eu/en/pages/legal-information), but not copying the site as
a whole. So this keeps two years of the twenty-four, five facts per case and a link back, asks for
one page a second, and stops at the first page it already knows.

    python -m ingestion.erm_fetcher
"""
import hashlib
import os
import re
import sys
import time
from datetime import datetime, timedelta

import requests
from bs4 import BeautifulSoup
from sqlalchemy import func

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Event  # noqa: E402
from app.places import resolve  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402

BASE = "https://apps.eurofound.europa.eu/restructuring-events"
SOURCE = "eurofound_erm"
KEEP_DAYS = 730
MAX_PAGES = 260          # a year is about 110 pages of ten
MAX_DETAILS = 400        # per run; the rest wait at country level for the next one
DELAY_SECONDS = 1.0
CONTACT = os.getenv("PULSEMAP_CONTACT", "").strip()
HEADERS = {"User-Agent": f"pulsemap/0.2 (job market map{'; ' + CONTACT if CONTACT else ''})"}


def parse_list(html):
    """Rows of one search page. Raises when the page no longer looks like one."""
    rows = []
    for tr in BeautifulSoup(html, "html.parser").select("table tr"):
        link = tr.find("a", href=re.compile(r"/detail/\d+"))
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if not link or len(cells) < 6:
            continue
        rows.append({
            "id": re.search(r"/detail/(\d+)", link["href"])[1],
            "date": datetime.strptime(cells[0], "%d %B %Y"),
            "country": cells[1], "company": cells[2], "sector": cells[3], "type": cells[4],
            "change": int(re.sub(r"[^\d-]", "", cells[5].replace("−", "-")) or 0),
        })
    if not rows and "No large restructuring event matches" in html:
        raise ValueError("Eurofound's database is empty at the moment")
    if not rows:
        raise ValueError("no events on the Eurofound page: its layout has probably changed")
    return rows


def parse_detail(html):
    """(region text, affected units text) of a factsheet."""
    facts = {}
    for dt in BeautifulSoup(html, "html.parser").find_all("dt"):
        dd = dt.find_next_sibling("dd")
        facts[dt.get_text(" ", strip=True).lower()] = dd.get_text(" ", strip=True) if dd else ""
    return facts.get("region", ""), facts.get("location of affected unit(s)", "")


def place_of(country, region="", units="", named=None):
    """
    The most precise place inside the stated country.

    Correspondents write "Brindisi, Taranto, Foggia" or "Wolfsburg
    (Tappenbeck)". A name found only in another country is ignored. The name
    that was used is appended to `named`.
    """
    named = [] if named is None else named
    whole = resolve(country)
    if not whole or whole.precision not in ("country", "city"):
        return None                       # "World" and "European Union" are not places

    def inside(names):
        for name in names:
            hit = resolve(f"{name}, {country}") if name.strip() else None
            if hit and hit.precision == "city" and hit.country == whole.country:
                named.append(name.strip())
                return hit

    unit = inside(re.split(r"[,;/()]| and ", units))
    if unit:
        return unit
    # "Bayern; Niederbayern; Landshut, Landkreis": the last is the smallest.
    parts = [re.sub(r"^(arr|prov)\.\s*|,.*$", "", p.strip(), flags=re.I) for p in region.split(";")]
    area = inside(reversed(parts))
    if area:
        return area._replace(precision="county")
    return whole._replace(precision="country")


def build_event(row, region="", units="", detailed=False):
    if row["change"] >= 0:
        return None                       # expansions are announcements, not open jobs
    named = []
    place = place_of(row["country"], region, units, named)
    company = canonicalize_company(row["company"])
    if not place or not company:
        return None
    jobs = -row["change"]
    return {
        "kind": "layoff", "company": company,
        "title": f"{row['type']}: {jobs:,} jobs ({row['sector']})",
        "headcount": jobs,
        # The town the point is on; for a wider area, the unit as written.
        "city": (named[0] if named and place.precision == "city" else re.split(r"[,;/(]", units)[0].strip()) or None,
        **place.as_event(),
        "event_date": row["date"], "source_name": SOURCE,
        "source_url": f"{BASE}/detail/{row['id']}", "confidence": "medium",
        "raw_snippet": f"{'factsheet' if detailed else 'list'}: {region} | {units}",
        "dedupe_key": hashlib.sha256(f"erm:{row['id']}".encode()).hexdigest(),
    }


def _get(url):
    time.sleep(DELAY_SECONDS)
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def _known(db):
    """{case id: already read in detail} for the cases in the database."""
    rows = db.query(Event.source_url, Event.raw_snippet).filter(Event.source_name == SOURCE)
    return {url.rsplit("/", 1)[-1]: (text or "").startswith("factsheet") for url, text in rows}


def collect(known, get=_get, now=None, complete=True):
    """New and still incomplete cases, newest first. Unless `complete`, familiar pages have unread ones behind them."""
    oldest = (now or datetime.utcnow()) - timedelta(days=KEEP_DAYS)
    todo = []
    for page in range(1, MAX_PAGES + 1):
        rows = parse_list(get(f"{BASE}/search?page={page}"))
        todo += [r for r in rows if r["change"] < 0 and r["date"] >= oldest and not known.get(r["id"])]
        # Cases are added with a delay, so one familiar page is not the end.
        seen = [r["id"] in known for r in rows if r["change"] < 0]
        if rows[-1]["date"] < oldest or (complete and page >= 5 and seen and all(seen)):
            break
    events = []
    for number, row in enumerate(todo):
        region = units = ""
        detailed = False
        if number < MAX_DETAILS:
            try:
                region, units = parse_detail(get(f"{BASE}/detail/{row['id']}"))
                detailed = True
            except (requests.RequestException, ValueError) as error:
                print(f"[erm] {row['id']}: {error}")
        event = build_event(row, region, units, detailed)
        if event:
            events.append(event)
    return events


def run():
    db = SessionLocal()
    try:
        first = db.query(func.min(Event.event_date)).filter(Event.source_name == SOURCE).scalar()
        # The first runs kept one year only, and a run can be cut short.
        complete = bool(first) and first <= datetime.utcnow() - timedelta(days=KEEP_DAYS - 60)
        events = collect(_known(db), complete=complete)
        inserted, skipped = upsert_events(db, events)
        # The upsert keeps the first text, which is where "read" is recorded.
        for event in events:
            if event["raw_snippet"].startswith("factsheet"):
                db.query(Event).filter(Event.dedupe_key == event["dedupe_key"]).update(
                    {Event.raw_snippet: event["raw_snippet"], Event.city: event["city"]}, synchronize_session=False)
        db.commit()
    finally:
        db.close()
    print(f"Eurofound: {inserted} new cases, {skipped} updated.")
    return inserted, skipped


if __name__ == "__main__":
    run()
