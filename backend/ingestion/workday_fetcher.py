"""
Workday job boards -- the single biggest coverage unlock available here.

Greenhouse and Lever skew heavily toward US tech startups. Workday is what a
very large share of big, established employers actually run, across every
region -- which is exactly the segment this dataset is thinnest on, and
exactly the segment whose hiring turns are most economically interesting.

Why this needs its own module
-----------------------------
Every other ATS here is `GET /some/url` returning a job list. Workday isn't:

- It's a **POST** to a `wday/cxs` endpoint with a JSON body carrying
  pagination (`offset`, `limit`) and search facets.
- Each customer is a **tenant** with one or more **career sites**, so the
  URL has two variable parts, not one slug:
  `https://{tenant}.{host}/wday/cxs/{tenant}/{site}/jobs`
  where host is `wd1.myworkdayjobs.com`, `wd3...`, `wd5...` -- the number
  differs per customer and there's no way to derive it, so it's recorded
  per company rather than guessed.
- Locations come back as a display string (`locationsText`), for several
  offices only as "3 Locations". The first of them is in the ad's address.
- There is no text of the ad, so no skills and no salary. Asking for each ad
  separately would be tens of thousands of requests a day.
- Dates come back as human text (`postedOn`: "Posted 5 Days Ago"), not a
  timestamp -- parsed below into a real date, relative to now.

The employers are in WORKDAY_BOARDS (companies.py), each seen answering. A
list of 2,000 or more is cut off, so it is read in parts, see read_postings.
"""
import hashlib
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.places import resolve, resolve_office  # noqa: E402
from app.database import SessionLocal, Base, engine  # noqa: E402
from app.canonical import canonicalize_company  # noqa: E402
from ingestion.upsert import upsert_events
from ingestion import boards, geo_report  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402
from ingestion.close_stale import close_stale  # noqa: E402
from ingestion.companies import WORKDAY_BOARDS, WORKDAY_NAMES, COMPANY_DISPLAY_NAMES  # noqa: E402

TIMEOUT = 25
PAGE_SIZE = 20          # Workday's own default; larger values are often rejected
PAUSE = 0.2
SHOWN_AT_MOST = 2000    # a longer list says 2000 and ends there

# "3 Locations", "Multiple Locations" -- a roll-up, not a place. Geocoding
# these would silently invent a location, so they're dropped.
_MULTI_LOCATION = re.compile(r"^\s*(\d+\s+locations?|multiple\s+locations?)\s*$", re.I)

_POSTED_RE = re.compile(r"(\d+)\+?\s*(day|days|hour|hours|month|months)\s+ago", re.I)


def _display_name(tenant):
    return canonicalize_company(COMPANY_DISPLAY_NAMES.get(tenant, tenant.replace("-", " ").title()))


def parse_posted_on(text, now=None):
    """
    'Posted 5 Days Ago' -> a real datetime.

    Workday gives relative human text, not a timestamp. Unparseable values
    fall back to now rather than being dropped: the posting is real even if
    we can't date it precisely, and a wrong-but-recent date is less harmful
    here than discarding a genuine job.
    """
    now = now or datetime.now(timezone.utc)
    if not text:
        return now
    t = str(text).lower()
    if "today" in t or "just posted" in t:
        return now
    if "yesterday" in t:
        return now - timedelta(days=1)
    m = _POSTED_RE.search(t)
    if not m:
        return now
    n, unit = int(m.group(1)), m.group(2).lower()
    if unit.startswith("hour"):
        return now - timedelta(hours=n)
    if unit.startswith("month"):
        return now - timedelta(days=30 * n)
    return now - timedelta(days=n)


def _locate(text, path):
    """
    (wording, place). "3 Locations" names no place, but the address of the ad
    holds the first of them, and an ad that lists several cities is shown in
    the first everywhere on this map.
    """
    # "/job/London/Engineer_R1"; without a place it is "/job/Engineer_R1".
    first = path.split("/")[2] if path.count("/") > 2 else ""
    roll_up = not text or _MULTI_LOCATION.match(text)
    if roll_up and not re.search(r"\d+-Locations|^Multi", first):
        text = re.sub(r"-+", lambda m: " " if len(m[0]) == 1 else " - ", first)
    elif roll_up:
        geo_report.locate(text)         # counted as not a place
        return text, None
    place = resolve(text)
    if not place or place.precision != "city":
        place = max((resolve_office(text), place), key=lambda p: (p is not None, p is not None and p.precision == "city"))
    return text, geo_report.found(place) if place else geo_report.locate(text)


def _dedupe_key(external_id):
    return hashlib.sha256(f"workday:{external_id}".encode()).hexdigest()


def parse_workday(payload, tenant, site, host, now=None, name=None):
    """
    Pure parser over one page of a Workday `jobs` response. This is what the
    tests exercise; the network wrapper below is a thin shell around it.
    """
    out = []
    for job in (payload or {}).get("jobPostings", []) or []:
        title = job.get("title")
        if not is_tech(title):
            continue

        # externalPath looks like "/job/London/Software-Engineer_R-12345"
        path = job.get("externalPath") or ""
        location_name, place = _locate(job.get("locationsText") or "", path)
        if not place:
            continue
        # The requisition. The first bullet is one too at most employers, but
        # at some it is a place or a department.
        number = re.search(r"_([\w.-]*\d[\w.-]*)$", path)
        external_id = number[1] if number else (job.get("bulletFields") or [None])[0] or path or title

        out.append({
            "kind": "hiring",
            "company": name or _display_name(tenant),
            "title": title,
            "city": location_name,
            **place,
            "event_date": parse_posted_on(job.get("postedOn"), now=now),
            "source_name": "workday",
            "source_url": f"https://{tenant}.{host}/{site}{path}" if path else None,
            "workplace": "remote" if re.search(r"\b(remote|virtual)\b", f"{location_name} {title}", re.I) else None,
            "confidence": "high",
            "raw_snippet": location_name,
            "dedupe_key": _dedupe_key(f"{tenant}:{external_id}"),
        })
    return out


def _page(url, offset, facets):
    body = {"appliedFacets": facets, "limit": PAGE_SIZE, "offset": offset, "searchText": ""}
    return boards.get(url, timeout=TIMEOUT, json=body).json()


def _split(payload):
    """Facet choices that divide a list too long to be shown whole, or []."""
    best = []
    for facet in payload.get("facets") or []:
        choices = [v for v in facet.get("values") or [] if v.get("id") and v.get("count")]
        if choices and max(v["count"] for v in choices) < SHOWN_AT_MOST and \
                sum(v["count"] for v in choices) > sum(n for _, n in best):
            best = [({facet["facetParameter"]: [v["id"]]}, v["count"]) for v in choices]
    return [choice for choice, _ in best]


def _real_total(payload):
    """
    How long a list of "2000" is. Every facet that covers all postings adds up
    to it or, where one posting has several values, to more.
    """
    sums = [sum(v.get("count") or 0 for v in f.get("values") or [] if v.get("id")) for f in payload.get("facets") or []]
    return min((n for n in sums if n >= SHOWN_AT_MOST), default=None)


def read_postings(url, facets=None):
    """
    Every posting of a career site. Raises when the list came incomplete:
    what is missing from the answer would be closed as no longer open.
    """
    first = _page(url, 0, facets or {})
    total = first.get("total") or 0     # later pages say 0
    if total >= SHOWN_AT_MOST:
        parts = [] if facets else _split(first)
        expected = _real_total(first)
        if not parts or not expected:
            raise RuntimeError(f"{total} postings, more than Workday shows")
        found = {p.get("externalPath"): p for part in parts for p in read_postings(url, part)}
        if len(found) < expected * 0.97 - 1:
            raise RuntimeError(f"the parts hold only {len(found)} of {expected} postings")
        return list(found.values())
    postings = list(first.get("jobPostings") or [])
    for offset in range(PAGE_SIZE, total, PAGE_SIZE):
        time.sleep(PAUSE)
        postings += _page(url, offset, facets or {}).get("jobPostings") or []
    # The list moves while it is read, so one or two may slip through.
    if len(postings) < total * 0.97 - 1:
        raise RuntimeError(f"only {len(postings)} of {total} postings came")
    return postings


def name_of(slug):
    """One name for the ads and for closing them: under another one they would stay open forever."""
    return FOUND_NAMES.get(slug) or canonicalize_company(NAMES[slug])


def fetch_workday_board(slug):
    tenant, host, site = slug.split("/")
    postings = read_postings(f"https://{tenant}.{host}/wday/cxs/{tenant}/{site}/jobs")
    return parse_workday({"jobPostings": postings}, tenant, site, host, name=name_of(slug))


def discover_workday_board(tenant, site="External", hosts=("wd1", "wd3", "wd5", "wd2", "wd103")):
    """
    Find which `wd*` host a tenant lives on, by asking for a single job.

    The host number isn't derivable from the company name, so rather than
    guessing in the seed list we probe once and record the answer. Returns
    the working host string, or None.

    Run standalone:
        python -m ingestion.workday_fetcher --discover <tenant> [site]
    """
    for h in hosts:
        host = f"{h}.myworkdayjobs.com"
        url = f"https://{tenant}.{host}/wday/cxs/{tenant}/{site}/jobs"
        try:
            r = requests.post(
                url, json={"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""},
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                timeout=TIMEOUT,
            )
            if r.status_code == 200 and isinstance(r.json(), dict) and "jobPostings" in r.json():
                total = r.json().get("total")
                print(f"  OK  {tenant} -> {host} (site={site}, total={total})")
                return host
        except Exception:
            continue
    print(f"  --  {tenant}: no working host found (try a different site name than '{site}')")
    return None


NAMES = {f"{tenant}/{server}.myworkdayjobs.com/{site}": name for name, tenant, server, site in WORKDAY_BOARDS}
# Found by discover_boards.py. One site per employer: the others repeat its jobs.
_chosen = {tenant for _, tenant, *_ in WORKDAY_BOARDS}
FOUND_NAMES = {"{}/{}.myworkdayjobs.com/{}".format(*slug.split("/")): WORKDAY_NAMES.get(slug.split("/")[0]) or canonicalize_company(name)
               for (vendor, slug), name in boards.FOUND.items() if vendor == "workday" and slug.split("/")[0] not in _chosen}
NAMES.update(FOUND_NAMES)


def run():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        return boards.ingest(db, [("workday", list(NAMES), fetch_workday_board)],
                             name_of=lambda _, slug: name_of(slug))
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--discover":
        tenant = sys.argv[2]
        site = sys.argv[3] if len(sys.argv) > 3 else "External"
        discover_workday_board(tenant, site)
    else:
        run()
