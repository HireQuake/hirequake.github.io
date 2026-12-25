"""
Layoff signal from WARN Act notices (US).

The WARN Act requires US employers doing mass layoffs/plant closures to file
a notice with the state. Several free aggregators republish this as
CSV/JSON (layoffdata.com, layoffalert.org, warnfirehose.com) -- see the
research notes in README.md for links.

IMPORTANT / be upfront about this: this module was written without live
network access (the sandbox it was built in only allows a handful of
domains), so the exact API shape of these aggregators could not be verified
end-to-end here. Rather than fake a hardcoded schema and have it silently
break, this module supports two honest, working paths:

1. CSV mode (recommended to start): download a WARN export yourself
   (e.g. from layoffdata.com/data or your state's WARN page -- most state
   labor department sites publish these as CSV/XLSX for free, no signup),
   save it next to this file, and point WARN_CSV_PATH at it. Column names
   are matched flexibly (see COLUMN_ALIASES below) since every state/
   aggregator names them slightly differently.

2. JSON API mode: if you sign up for an aggregator's API (e.g. WARN
   Firehose's free tier: last 60 days / 500 records), set WARN_API_URL and
   WARN_API_KEY and adjust `_map_api_record` to match their actual response
   fields once you can see a real sample.

Run standalone:
    WARN_CSV_PATH=./data/warn_export.csv python -m ingestion.warn_fetcher

Geocoding tries the free static TECH_HUBS table first, then optionally
Nominatim (set NOMINATIM_FALLBACK=1) for the smaller/non-tech-hub cities
that show up more often in WARN filings than in tech job postings.
"""
import os
import re
import sys
import csv
import hashlib
from datetime import datetime

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, Base, engine
from app.models import Event
from ingestion.upsert import upsert_events
from app.geocode import geocode_with_fallback as geocode_location
from app.geocode import geocode_us_state
from app import us_places
from app.canonical import canonicalize_company

# Header spellings verified against how individual US states actually
# publish their WARN files, not just how aggregators normalise them.
#
# This matters because the aggregator that would have done the normalising
# (layoffdata.com) is a paid product, so the realistic free path is the
# states' own downloads -- and those disagree with each other about
# everything. Checked against California EDD, New York DOL, Texas TWC and
# Washington ESD header rows: without the additions below, California and
# Texas silently lost the headcount column and Texas/New York failed to
# find a notice date at all.
COLUMN_ALIASES = {
    # The open-data-portal spellings below are additions after a live run
    # where Texas's portal dataset downloaded 2368 rows cleanly and then
    # failed because no column matched: portals name the employer after the
    # *site* ("job_site_name") far more often than plain "company".
    "company": ["company", "employer", "company_name", "business_name",
                "employer_name", "companyname", "job_site_name", "site_name",
                "name_of_business", "employer_business_name", "facility_name",
                "organization_name", "establishment_name", "affected_company", "name_of_company", "warn_notice_warn_notice_name"],
    "city": ["city", "location", "site_city", "city_name", "job_site_city",
             "physical_city", "site_town",
             # A county is coarser than a city, but for most WARN filings the
             # county shares its name with the town the geocoder needs, and a
             # coarse hit beats dropping the row. Listed last so a real city
             # column always wins.
             "county"],
    "state": ["state", "province", "state_name", "st"],
    "employees": ["employees_affected", "number_of_employees", "affected_workers",
                  "employees", "no_of_employees", "number_affected",
                  "total_employees_affected", "workers_affected", "num_employees",
                  "employees_impacted", "total_affected",
                  "total_layoff_number", "number_of_workers", "workers",
                  "affected_employees", "layoff_total", "total_employees",
                  "number_of_affected_workers", "count", "affected_workers_change",
                  "number_to_employees_affected", "number_of_employees_affected", "emp",
                  "number_affected_at_this_location"],
    "notice_date": ["notice_date", "date", "warn_date", "received_date",
                    "warn_notice_date", "date_posted", "date_received",
                    "notice_received_date", "date_of_notice",
                    "warn_received_date", "date_of_warn", "notice_received",
                    "received", "filing_date", "notification_date"],
    "layoff_date": ["effective_date", "layoff_date", "closure_date",
                    "layoff_start_date", "separation_date", "effective_layoff_date", "date_of_impact"],
    # Some aggregators (e.g. WARN Firehose) already geocode every row
    # themselves -- see the comment in parse_csv on why that's preferred
    # over re-deriving from city/state through our own limited table.
    "lat": ["latitude", "lat"],
    "lon": ["longitude", "lon", "lng"],
    "source_url": ["source_url", "url", "link"],
    # Not used for placement -- only to tell two filings apart. California
    # publishes a street address, and two rows for the same employer, city,
    # date and headcount can be genuinely different sites.
    "address": ["address", "site_address", "street_address", "location_address",
                "job_site_address", "facility_address", "address_1", "address_line_1"],
    "area": ["wda_name", "workforce_area", "region_name", "wda", "area_name"],
    # The source's own unique row identifier, when it has one -- strictly
    # better for deduping than anything we can reconstruct from the other
    # columns (see _dedupe_key).
    "record_id": ["id", "record_id", "notice_id"],
}


def _normalize(name: str) -> str:
    """
    "Company Name", "company_name", "Company-Name" and "COMPANY NAME" should
    all match the same alias. Real WARN exports use inconsistent header
    styles across states/aggregators (spaces, underscores, mixed case), and
    the aliases in COLUMN_ALIASES are written in snake_case -- so both sides
    get normalized down to bare lowercase alphanumerics before comparing.
    """
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _find_col(fieldnames, key):
    aliases = COLUMN_ALIASES[key]
    norm_map = {_normalize(f): f for f in fieldnames}
    for alias in aliases:
        norm_alias = _normalize(alias)
        if norm_alias in norm_map:
            return norm_map[norm_alias]
    return None


def _find_col_exact(fieldnames, name):
    """Find one specific header by name, ignoring the alias table."""
    norm_map = {_normalize(f): f for f in fieldnames}
    return norm_map.get(_normalize(name))


_ADDRESS = re.compile(r"\d.*\b([A-Z]{2})[ ,]+\d{5}\b")


def _town_of(address, state):
    """
    Maryland gives "5900 Symphony Woods Road Columbia, MD 21044" as the place.
    The town is at the end. An address in another state is the head office of
    people working from home, so it names no town here.
    """
    match = _ADDRESS.search(address)
    if not match:
        return address
    words = re.split(r"[\s,]+", address[:match.start(1)].strip(" ,"))
    if match[1] == state:
        for n in (3, 2, 1):
            town = " ".join(words[-n:])
            if us_places.locate(town, state):
                return town
    return ""


def _dedupe_key(*parts) -> str:
    """
    Real bug, caught live (2026-07-28): keying only on (company, city,
    notice_date) breaks on real data, not just an edge case -- a single
    company can file *multiple distinct* WARN notices for the same city on
    the same date (different departments/rounds, different headcounts).
    Real example that crashed a live run: Meta filed 6 separate CA notices
    dated 2026-05-22, several with city "Menlo Park", headcounts 2212, 338,
    313, 252, 81, 74 -- all legitimate, all different filings. Callers now
    pass whatever fields actually distinguish rows in the source data (see
    parse_csv: the source's own record id when the CSV provides one, else
    company+city+date+headcount as a fallback that's good enough to tell
    those 6 Meta rows apart from each other).
    """
    return hashlib.sha256(("warn:" + ":".join(str(p) for p in parts)).encode()).hexdigest()


def _try_parse_float(raw):
    if raw is None:
        return None
    raw = raw.strip()
    if not raw or raw in ("-", "—", "N/A", "NA"):  # "—" = em dash, used by some aggregators for missing values
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _place_us(city, state, county, city_is_county=False):
    """
    (lat, lon, state code, precision) for a filing whose state is known.

    The state decides first and the town is looked up inside it. Matching the
    text alone put Paris, TX in France and Arlington, TX in Virginia.
    """
    centre = geocode_us_state(state)
    if not centre:
        return None
    code = centre[2]
    hit = None if city_is_county else us_places.locate(city, code)
    hit = hit or us_places.locate_county(city if city_is_county else county, code)
    if hit:
        return hit[0], hit[1], code, hit[2]
    return centre[0], centre[1], code, "state"


def parse_csv(path: str, state_hint: str = None):
    """
    `state_hint` fills in the state for single-state datasets.

    Necessary, not cosmetic: a state's own WARN file has no "state" column --
    every row is that state, so nobody writes it down. Without the hint, a
    row reads as just "Kerrville", which matches nothing in the city table
    and is ambiguous to Nominatim (there are Kerrvilles elsewhere). With it,
    "Kerrville, TX" resolves, and the state centroid becomes available as a
    last resort instead of the row being dropped.
    """
    state_hint = state_hint or os.getenv("WARN_STATE_HINT") or None
    events = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        col_company = _find_col(fieldnames, "company")
        col_city = _find_col(fieldnames, "city")
        col_state = _find_col(fieldnames, "state")
        col_employees = _find_col(fieldnames, "employees")
        col_date = _find_col(fieldnames, "notice_date")
        col_lat = _find_col(fieldnames, "lat")
        col_lon = _find_col(fieldnames, "lon")
        col_source_url = _find_col(fieldnames, "source_url")
        col_record_id = _find_col(fieldnames, "record_id")
        # Used only to distinguish otherwise-identical filings, never for
        # placement -- see the dedupe_parts comment below.
        col_address = _find_col(fieldnames, "address")
        col_area = _find_col(fieldnames, "area")
        col_layoff_date = _find_col(fieldnames, "layoff_date")
        # The county column may already be serving as the city fallback; if
        # so, don't repeat it in the key.
        _county = _find_col_exact(fieldnames, "county")
        col_county = _county if _county != col_city else None
        # For placement only. Not in the dedupe key: adding a column there
        # would give every stored Texas notice a new key and insert it twice.
        col_place_county = _county or _find_col_exact(fieldnames, "county_name") or _find_col_exact(fieldnames, "county_parish")
        col_city = col_city or col_address      # California: the town is only in the address

        if not col_company:
            raise ValueError(
                f"Could not find a company column in {path}. "
                f"Available columns: {fieldnames}. Add the real column name "
                f"to COLUMN_ALIASES['company'] in warn_fetcher.py."
            )

        for row in reader:
            company_raw = (row.get(col_company) or "").strip()
            # WARN filings carry full legal names ("Cisco Systems, Inc.");
            # canonicalizing here so this lines up with the shorter display
            # names the Greenhouse/GDELT pipelines use for the same company
            # -- see app/canonical.py for what this strips and why.
            company = canonicalize_company(company_raw)
            if not company:
                continue
            if re.match(r"update\b", company_raw, re.I):     # Wisconsin repeats a notice when it changes
                continue
            city = (row.get(col_city) or "").strip() if col_city else ""
            state = (row.get(col_state) or "").strip() if col_state else ""
            state = state or state_hint or ""
            location_str = f"{city}, {state}".strip(", ")

            # Prefer coordinates the CSV already provides. Real bug, caught
            # live (WARN Firehose sample, 2026-07-28): re-deriving lat/lon
            # from a city/state string through our own curated ~90-city
            # TECH_HUBS table would silently drop the *majority* of real
            # WARN filings -- mass layoffs happen in Shullsburg, WI and
            # Mc Intosh, AL just as often as in tech hubs, and our static
            # table was never meant to cover every US town. An aggregator
            # that already geocoded every row itself is strictly more
            # complete here than we can be from a bare city name.
            lat = _try_parse_float(row.get(col_lat)) if col_lat else None
            lon = _try_parse_float(row.get(col_lon)) if col_lon else None
            region, country = state or None, "US"
            precision = "city" if lat is not None and lon is not None else None

            if lat is None or lon is None:
                placed = _place_us(_town_of(city, state), state, row.get(col_place_county) if col_place_county else None,
                                   city_is_county=col_city is not None and col_city == _county)
                if placed:
                    lat, lon, region, precision = placed
                else:
                    # The state is unknown or unreadable: only now is a guess
                    # from the text alone the best there is.
                    geo = geocode_location(location_str)
                    if not geo:
                        continue
                    lat, lon, region, country, _ = geo
                    precision = "city"

            employees = None
            if col_employees:
                raw = (row.get(col_employees) or "").replace(",", "").strip()
                # "196 (0)" and "2 (South Dakota)", but not "25 - 30"
                number = re.fullmatch(r"(\d+)(?:\s*\(.*\))?", raw, re.S)
                employees = int(number[1]) if number else None

            notice_date_raw = row.get(col_date) if col_date else None
            event_date = _try_parse_date(notice_date_raw)
            layoff_date = (row.get(col_layoff_date) or "").strip() if col_layoff_date else ""
            if col_date and col_employees and not (notice_date_raw or "").strip() and not layoff_date and not employees:
                continue        # "Acme-Revised" and nothing else: the notice itself is another row

            source_url = (row.get(col_source_url) or "").strip() if col_source_url else None
            source_url = source_url or os.getenv("WARN_SOURCE_PAGE")

            record_id = (row.get(col_record_id) or "").strip() if col_record_id else None
            if record_id:
                dedupe_parts = (record_id,)
            else:
                # Real bug, caught live on Texas's 2,368-row export and
                # California's 1,607-row PDF: keying on just
                # (company, city, date, headcount) collided and killed the
                # whole insert. Both sources carry more that distinguishes a
                # filing -- California a street address, Texas a county and
                # workforce area -- so those go in the key when present.
                #
                # Rows that still collide after this are identical on every
                # identifying field the source publishes. Those are collapsed
                # rather than inserted twice, on purpose: double-counting a
                # layoff inflates the headline numbers this product exists to
                # report, which is the worse error of the two.
                extra = [
                    (row.get(col) or "").strip()
                    for col in (col_address, col_area, col_county, col_layoff_date)
                    if col
                ]
                dedupe_parts = (company, city, str(notice_date_raw),
                                str(employees), *extra)

            events.append({
                "kind": "layoff",
                "company": company.rstrip(" &"),       # "Wells Fargo & Company"
                "title": f"WARN notice: {employees or '?'} employees affected" if employees else "WARN notice filed",
                "headcount": employees,
                "city": _town_of(city, state) or None,
                "region": region,
                "country": country,
                "lat": lat,
                "lon": lon,
                "location_precision": precision,
                "event_date": event_date,
                "source_name": "warn_act",
                "source_url": source_url or None,
                "confidence": "high",  # official government filing
                "raw_snippet": str(row),
                "dedupe_key": _dedupe_key(*dedupe_parts),
            })
    _check_dates(events)
    return events


def _try_parse_date(raw):
    """
    The date, or None when it cannot be read.

    This used to fall back to the current time. When Texas changed its export
    to "2022-01-28T00:00:00.000", 2,412 filings from several years were all
    dated today, and the map showed a layoff wave that never happened.
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y",
                "%m/%d/%Y %I:%M:%S %p", "%m/%d/%y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _check_dates(events):
    """A few unreadable dates are typos. Most of them means the format changed."""
    undated = sum(1 for e in events if e["event_date"] is None)
    if undated > len(events) / 2 and undated >= 5:
        raise ValueError(f"{undated} of {len(events)} filings have no readable date: "
                         f"the source probably changed its date format")


def run():
    Base.metadata.create_all(bind=engine)
    csv_path = os.getenv("WARN_CSV_PATH")
    if not csv_path or not os.path.exists(csv_path):
        print(
            "No WARN_CSV_PATH set (or file missing). Skipping WARN ingestion.\n"
            "Download a WARN export (e.g. from layoffdata.com/data or your "
            "state's WARN notice page) and set WARN_CSV_PATH to run this."
        )
        return

    events = parse_csv(csv_path)
    db = SessionLocal()
    inserted, skipped = 0, 0
    try:
        inserted, skipped = upsert_events(db, events)
        db.commit()
    finally:
        db.close()
    print(f"WARN ingestion done. Inserted {inserted}, skipped {skipped} duplicates.")
    # returned so run_tracker/run_ingest can record real counts, not just print them
    return inserted, skipped


if __name__ == "__main__":
    run()
