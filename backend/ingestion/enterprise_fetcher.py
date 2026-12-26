"""
Career sites of large employers on Oracle Recruiting and Eightfold, and of Japanese ones on HRMOS
and HERP (japan_fetcher.py).

Like Workday, these are what banks, manufacturers, universities and
governments use, so they fill in the countries and trades that start-up job
boards miss. Both answer with JSON that names the country of every job and the
day it was posted.

A board is "host/site" for Oracle (eeho.fa.us2.oraclecloud.com/CX_45001) and
"tenant/domain" for Eightfold (paypal/paypal.com). They are found by
discover_boards.py and kept in boards.csv. Eightfold tenants whose robots.txt
closes the job search are left out there, and are asked again on every run.
"""
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, Base, engine  # noqa: E402
from app.models import Event  # noqa: E402
from ingestion import boards, japan_fetcher, successfactors_fetcher  # noqa: E402
from ingestion.ats_fetcher import _build  # noqa: E402

ORACLE_URL = ("https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
              "&finder=findReqs;siteNumber={site},limit={limit},offset={offset},sortBy=POSTING_DATES_DESC&expand=requisitionList")
ORACLE_AD = "https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{id}"
ORACLE_PAGE = 200       # it gives no more at once
EIGHTFOLD = "https://{tenant}.eightfold.ai"
# Two versions of one search; an employer has either.
EIGHTFOLD_NEW = EIGHTFOLD + "/api/pcsx/search?domain={domain}&query=&start={offset}"
EIGHTFOLD_OLD = EIGHTFOLD + "/api/apply/v2/jobs?domain={domain}&start={offset}&num=10"

_WORKPLACE = {"ORA_REMOTE": "remote", "ORA_HYBRID": "hybrid", "ORA_ON_SITE": "onsite", "remote": "remote", "hybrid": "hybrid", "onsite": "onsite"}


def _all(page, key, step, slug):
    """
    Every job of a list read in pages. `page(offset)` returns (jobs, total).
    Raises when the list came incomplete: what is missing would be closed.
    A page can hold fewer than it should: Oracle counts ads that it does not
    show. An empty page before the end is a failure.
    """
    jobs, total = page(0)
    found = {key(j): j for j in jobs}
    for offset in range(step, total, step):
        jobs, _ = page(offset)
        if not jobs and offset + step < total:
            raise RuntimeError(f"{slug}: only {len(found)} of {total} jobs came")
        found.update({key(j): j for j in jobs})
    return list(found.values())


def oracle_page(slug, offset=0):
    host, site = slug.split("/")
    url = ORACLE_URL.format(host=host, site=site, limit=ORACLE_PAGE, offset=offset)
    for wait in (5, 30, None):
        try:
            answer = boards.get(url, timeout=60).json()["items"][0]
            break
        except requests.ConnectionError:    # asked too often, it stops taking connections for a while
            if wait is None:
                raise
            time.sleep(wait)
    return answer.get("requisitionList") or [], answer.get("TotalJobsCount") or 0


def parse_oracle(jobs, slug):
    host, site = slug.split("/")
    out = []
    for job in jobs:
        out.append(_build("oracle", slug, f"{host}:{job['Id']}", job.get("Title"), job.get("PrimaryLocation"),
                          ORACLE_AD.format(host=host, site=site, id=job["Id"]), job.get("PostedDate"), country=job.get("PrimaryLocationCountry"),
                          details={"workplace": _WORKPLACE.get(job.get("WorkplaceTypeCode"))}))
    return [e for e in out if e]


def fetch_oracle(slug):
    return parse_oracle(_all(lambda offset: oracle_page(slug, offset), lambda j: j["Id"], ORACLE_PAGE, slug), slug)


def _eightfold(url):
    """Eightfold answers 403 for some minutes when it is asked too often, about 8 times a second."""
    for wait in (60, 180, None):
        try:
            time.sleep(0.4)
            return boards.get(url, timeout=60)
        except requests.HTTPError as error:
            # "PCSX is not enabled for this user": the employer has the other version.
            if wait is None or error.response.status_code != 403 or "PCSX" in error.response.text:
                raise
            time.sleep(wait)


def eightfold_open(tenant):
    """Whether robots.txt opens the job search. Some employers close all of it."""
    return "Allow: /api/pcsx" in _eightfold(EIGHTFOLD.format(tenant=tenant) + "/robots.txt").text


def eightfold_page(slug, offset=0, old=False):
    tenant, domain = slug.split("/")
    answer = _eightfold((EIGHTFOLD_OLD if old else EIGHTFOLD_NEW).format(tenant=tenant, domain=domain, offset=offset)).json()
    answer = answer if old else answer["data"]
    return answer.get("positions") or [], answer.get("count") or 0


def eightfold_search(slug):
    """The version of the search this employer has, as a function of the offset."""
    try:
        first = eightfold_page(slug)
        old = False
    except requests.HTTPError as error:
        if error.response.status_code != 403:
            raise
        first = eightfold_page(slug, old=True)
        old = True
    return lambda offset: first if offset == 0 else eightfold_page(slug, offset, old)


def parse_eightfold(jobs, slug):
    tenant, _ = slug.split("/")
    out = []
    for job in jobs:
        # "Chennai, TN, IN": the same in every language, and it ends with the country.
        places = job.get("standardizedLocations") or job.get("locations") or [job.get("location") or ""]
        country = re.search(r", ([A-Z]{2})$", (job.get("standardizedLocations") or [""])[0] or "")
        shown = (job.get("locations") or places)[0]
        posted = job.get("postedTs") or job.get("t_create")
        event = _build("eightfold", slug, f"{tenant}:{job['id']}", job.get("name"), places[0],
                       job.get("canonicalPositionUrl") or f"{EIGHTFOLD.format(tenant=tenant)}/careers/job/{job['id']}",
                       datetime.fromtimestamp(posted, tz=timezone.utc).isoformat() if posted else None, country=country and country[1],
                       details={"workplace": _WORKPLACE.get(job.get("workLocationOption") or job.get("work_location_option"))})
        if event:
            event["city"] = event["raw_snippet"] = shown or places[0]
            out.append(event)
    return out


def fetch_eightfold(slug):
    if not eightfold_open(slug.split("/")[0]):
        raise RuntimeError("robots.txt closes the job search")
    return parse_eightfold(_all(eightfold_search(slug), lambda j: j["id"], 10, slug), slug)


VENDORS = [("oracle", boards.slugs_of("oracle"), fetch_oracle), ("eightfold", boards.slugs_of("eightfold"), fetch_eightfold),
           ("hrmos", boards.slugs_of("hrmos"), japan_fetcher.fetch_hrmos), ("herp", boards.slugs_of("herp"), japan_fetcher.fetch_herp),
           ("successfactors", boards.slugs_of("successfactors"), successfactors_fetcher.fetch_successfactors)]


def run():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        japan_fetcher.SEEN.update(url.split("/")[4] for url, in db.query(Event.source_url).filter(Event.source_name == "hrmos").distinct())
        fields = ("event_date", "city", "lat", "lon", "region", "country", "location_precision", "skills", "workplace")
        japan_fetcher.KNOWN.update((key, dict(zip(fields, values))) for key, *values in db.query(
            Event.dedupe_key, *(getattr(Event, f) for f in fields)).filter(Event.source_name == "herp", Event.text_hash.isnot(None)))
        successfactors_fetcher.SEEN.update(url.split("/")[2] for url, in db.query(Event.source_url).filter(
            Event.source_name == "successfactors", Event.source_url.isnot(None)))
        return boards.ingest(db, VENDORS)
    finally:
        db.close()


if __name__ == "__main__":
    run()
