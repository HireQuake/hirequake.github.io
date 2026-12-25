"""
Company job boards: which there are, and how to read thousands of them politely.

boards.csv holds the companies found by discover_boards.py; the ones chosen by
hand are in companies.py and win when both know a board.
"""
import csv
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import requests

from app.canonical import canonicalize_company, known_as
from ingestion import companies, geo_report
from ingestion.close_stale import close_stale
from ingestion.upsert import upsert_events

BOARDS_FILE = Path(__file__).with_name("boards.csv")
AGENT = "pulsemap/0.1 (job board reader)"
# vendor -> (requests at a time, seconds each of them waits after an answer).
# Lever asks for one request a second in robots.txt. Greenhouse answered 429
# after some minutes of 8 at a time without a pause, Recruitee after 40 requests,
# Workable after 500 of 3 at a time.
PACE = {"greenhouse": (4, 0.3), "ashby": (4, 0.1), "personio": (3, 0.3), "lever": (1, 1), "recruitee": (1, 1),
        "workday": (6, 0), "workable": (1, 0.5), "teamtailor": (4, 0.2), "bamboohr": (4, 0.2), "breezy": (1, 0.5), "gupy": (3, 0.3),
        "oracle": (8, 0.2), "eightfold": (2, 0.5), "hrmos": (2, 0.5), "herp": (3, 0.3),
        "successfactors": (5, 0)}
DEFAULT_PACE = (1, 0.3)

CHOSEN = {
    "greenhouse": companies.GREENHOUSE_COMPANIES, "lever": companies.LEVER_COMPANIES,
    "ashby": companies.ASHBY_COMPANIES,
    "recruitee": companies.RECRUITEE_COMPANIES, "workable": companies.WORKABLE_COMPANIES, "personio": [],
    "teamtailor": [], "breezy": [], "bamboohr": [], "gupy": [], "oracle": [], "eightfold": [], "hrmos": [], "herp": [],
    "successfactors": list(companies.SUCCESSFACTORS_SITES),
}


def _load():
    """{(vendor, slug): name} of the boards that were found."""
    if not BOARDS_FILE.is_file():
        return {}
    chosen = {(vendor, slug.lower()) for vendor, slugs in CHOSEN.items() for slug in slugs}
    with BOARDS_FILE.open(encoding="utf8", newline="") as file:
        return {(row["vendor"], row["slug"]): row["name"] for row in csv.DictReader(file)
                if (row["vendor"], row["slug"].lower()) not in chosen}


FOUND = _load()


def slugs_of(vendor):
    return [*CHOSEN[vendor], *(slug for v, slug in FOUND if v == vendor)]


def display_name(vendor, slug):
    """
    The name people know. It has to match how the company appears in layoff
    notices, so it goes through the same clean-up.
    """
    name = FOUND.get((vendor, slug)) or companies.SUCCESSFACTORS_SITES.get(slug) or companies.COMPANY_DISPLAY_NAMES.get(slug) or slug.replace("-", " ").title()
    return canonicalize_company(name)


_local = threading.local()
_quiet_until = {}       # server -> when it may be asked again


def _server(url):
    # acme.recruitee.com and beta.recruitee.com are one server.
    return ".".join(url.split("/")[2].split(".")[-2:])


def get(url, timeout=30, tries=5, json=None):
    """
    GET, or POST with `json`, that waits when the server says it is asked too often. All threads
    wait then: otherwise the others keep asking and prolong the refusal.
    """
    server = _server(url)
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        _local.session.headers["User-Agent"] = AGENT
    for attempt in range(tries):
        time.sleep(max(0, _quiet_until.get(server, 0) - time.monotonic()))
        response = _local.session.request("POST" if json else "GET", url, json=json, timeout=timeout)
        if response.status_code != 429 or attempt == tries - 1:
            break
        wait = response.headers.get("Retry-After", "")
        pause = min(120, int(wait) if wait.isdigit() else 10 * 2 ** attempt)
        _quiet_until[server] = max(_quiet_until.get(server, 0), time.monotonic() + pause)
    response.raise_for_status()
    return response


def read_all(boards):
    """
    Read [(vendor, slugs, fetch)] and yield (vendor, slug, events, error) as
    they arrive. Vendors are separate servers and are read side by side.
    """
    pools = []

    def one(fetch, slug, pause):
        try:
            return fetch(slug), None
        except Exception as error:      # a company that left the vendor must not stop the others
            return None, error
        finally:
            if pause:
                time.sleep(pause)

    try:
        waiting = {}
        for vendor, slugs, fetch in boards:
            workers, pause = PACE.get(vendor, DEFAULT_PACE)
            pools.append(ThreadPoolExecutor(workers))
            waiting.update({pools[-1].submit(one, fetch, slug, pause): (vendor, slug) for slug in slugs})
        for done in as_completed(waiting):
            # Not kept: the events of all boards together are hundreds of megabytes.
            yield (*waiting.pop(done), *done.result())
    finally:
        for pool in pools:
            pool.shutdown(wait=True, cancel_futures=True)


def ingest(db, boards, name_of=display_name):
    """Store every board's postings and close those no longer listed."""
    started = datetime.utcnow()
    geo_report.reset()
    answered, failed = {}, {}
    inserted = touched = 0
    for vendor, slug, events, error in read_all(boards):
        if error:
            failed.setdefault(vendor, set()).add(known_as(name_of(vendor, slug)))
            print(f"[{vendor}] {slug} failed: {str(error)[:150]}")
            continue
        answered.setdefault(vendor, set()).add(known_as(name_of(vendor, slug)))
        new, known = upsert_events(db, events, seen_at=started)
        inserted, touched = inserted + new, touched + known
        # At once: SQLite has one writer, and the next board may be seconds away.
        db.commit()
    if not answered:
        # Otherwise a total outage would be stored as "ok, 0 new".
        raise RuntimeError("no job board answered: " + ", ".join(vendor for vendor, *_ in boards))
    # A company with two boards, one of which failed, is not fully known.
    known = {vendor: names - failed.get(vendor, set()) for vendor, names in answered.items()}
    close_stale(db, list(known), started, answered=known)
    db.commit()
    geo_report.print_summary()
    print(f"{sum(map(len, answered.values()))} companies answered, {sum(map(len, failed.values()))} did not. "
          f"{inserted} new postings, {touched} seen again.")
    return inserted, touched
