"""
Additional public ATS job boards: Ashby, BambooHR, Breezy, Gupy, Personio, Recruitee, Teamtailor, Workable.

Why this exists
---------------
Greenhouse and Lever are popular with US tech startups and almost nowhere
else. That skew is the single biggest reason this dataset reads as
demo-scale: it isn't that companies aren't hiring, it's that most of them
publish through a vendor we didn't read. Each adapter below is another
public, keyless JSON board, so coverage grows without adding a scraper or
a ToS problem.

Each vendor gets a small adapter: given a board slug, return raw job dicts,
plus a normaliser that maps that vendor's field names onto our event shape.
Adding a vendor should be ~20 lines and a fixture, not a new pipeline.

The parsers are deliberately written to degrade rather than explode: a job
missing a field is skipped, not fatal, so one vendor changing a key doesn't
take a whole run down with it.
"""
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, Base, engine  # noqa: E402
from app.models import Event  # noqa: E402
from app.skills import extract, plain_text  # noqa: E402
from ingestion import boards, geo_report  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402
from ingestion.details import ashby_salary, period, salary, workplace  # noqa: E402

ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
RECRUITEE_URL = "https://{slug}.recruitee.com/api/offers/"
WORKABLE_URL = "https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"
PERSONIO_URL = "https://{slug}.jobs.personio.de/xml"
TEAMTAILOR_URL = "https://{slug}.teamtailor.com/jobs.rss"
BREEZY_URL = "https://{slug}.breezy.hr/json"
BAMBOOHR_URL = "https://{slug}.bamboohr.com/careers/list"
BAMBOOHR_AD = "https://{slug}.bamboohr.com/careers/{id}"
GUPY_URL = "https://{slug}.gupy.io/"
GUPY_AD = "https://{slug}.gupy.io/jobs/{id}"

# BambooHR and Gupy tell the date and the text of an ad only on its own page.
# {dedupe key: date} of the ads whose page has been read, so that it is read once.
READ = {}


def _dedupe_key(source, external_id):
    return hashlib.sha256(f"{source}:{external_id}".encode()).hexdigest()


def _parse_date(value):
    """Tolerant ISO-8601 parse. Vendors differ on 'Z' vs offsets vs date-only."""
    if not value:
        return datetime.now(timezone.utc)
    if isinstance(value, (int, float)):  # epoch millis
        try:
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        except (ValueError, OSError):
            return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
            try:
                return datetime.strptime(str(value)[:10], fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        return datetime.now(timezone.utc)


def _build(source, slug, external_id, title, location_name, url, raw_date, country=None, details=None, text=None):
    """Shared event construction + the geocode gate every adapter needs."""
    if not is_tech(title):
        return None
    place = geo_report.locate(location_name or "", country)
    if not place:
        return None
    return {
        "kind": "hiring",
        "company": boards.display_name(source, slug),
        "title": title,
        "city": location_name,
        **place,
        "event_date": _parse_date(raw_date),
        "source_name": source,
        "source_url": url,
        "confidence": "high",
        "raw_snippet": location_name,
        "workplace": workplace(location_name),
        "skills": None if text is None else extract(title, text),
        "text": text,
        "dedupe_key": _dedupe_key(source, external_id),
        **{k: v for k, v in (details or {}).items() if v is not None},
    }


# --- parsers (pure -- these are what the tests exercise) -------------------

def parse_ashby(payload, slug):
    out = []
    for job in (payload or {}).get("jobs", []) or []:
        if not job.get("isListed", True):
            continue
        ev = _build(
            "ashby", slug, job.get("id") or job.get("jobId") or job.get("title"),
            job.get("title"), job.get("location"),
            job.get("jobUrl") or job.get("applyUrl"), job.get("publishedAt"),
            country=((job.get("address") or {}).get("postalAddress") or {}).get("addressCountry"),
            details={"workplace": workplace(job.get("workplaceType") or ("remote" if job.get("isRemote") else "")),
                     **ashby_salary(job.get("compensation"))},
            text=job.get("descriptionPlain"),
        )
        if ev:
            out.append(ev)
    return out


def parse_recruitee(payload, slug):
    out = []
    for job in (payload or {}).get("offers", []) or []:
        pay = job.get("salary") or {}
        location_name = ", ".join(
            p for p in (job.get("city"), job.get("country")) if p
        ) or job.get("location")
        ev = _build(
            "recruitee", slug, job.get("id"), job.get("title"), location_name,
            job.get("careers_url") or job.get("careers_apply_url"),
            (job.get("published_at") or job.get("created_at") or "").replace(" UTC", "+00:00"),
            country=job.get("country_code"),
            details={"workplace": "hybrid" if job.get("hybrid") else "remote" if job.get("remote") else
                     "onsite" if job.get("on_site") else None,
                     **salary(pay.get("min"), pay.get("max"), pay.get("currency"), period(pay.get("period")))},
            text=plain_text(f"{job.get('description') or ''} {job.get('requirements') or ''}"),
        )
        if ev:
            out.append(ev)
    return out


def parse_workable(payload, slug):
    out = []
    for job in (payload or {}).get("jobs", []) or []:
        location_name = ", ".join(
            p for p in (job.get("city"), job.get("country")) if p
        ) or job.get("location")
        ev = _build(
            "workable", slug, job.get("shortcode") or job.get("id"),
            job.get("title"), location_name,
            job.get("url") or job.get("application_url"), job.get("published_on"),
            text=plain_text(job["description"]) if job.get("description") else None,
        )
        if ev:
            out.append(ev)
    return out


def parse_personio(xml, slug):
    """Personio publishes XML. The office is free text, usually just a city."""
    out = []
    for job in ElementTree.fromstring(xml).iter("position"):
        job_id = job.findtext("id")
        ev = _build(
            "personio", slug, f"{slug}:{job_id}", (job.findtext("name") or "").strip(), (job.findtext("office") or "").strip(),
            f"https://{slug}.jobs.personio.de/job/{job_id}", job.findtext("createdAt"),
            text=plain_text(" ; ".join(part.text or "" for part in job.iterfind("jobDescriptions/jobDescription/value"))),
        )
        if ev:
            out.append(ev)
    return out


_TT = "{https://teamtailor.com/locations}"


def parse_teamtailor(xml, slug):
    """RSS with one item per job, which can name several offices."""
    out = []
    for item in ElementTree.fromstring(xml).iter("item"):
        remote = {"fully": "remote", "hybrid": "hybrid", "temporary": "hybrid", "none": "onsite"}.get(item.findtext("remoteStatus"))
        try:
            published = parsedate_to_datetime(item.findtext("pubDate"))
        except (TypeError, ValueError):
            published = None
        text = plain_text(item.findtext("description") or "")
        offices = {(o.findtext(f"{_TT}city") or "", o.findtext(f"{_TT}country") or "") for o in item.iter(f"{_TT}location")}
        for city, country in sorted(offices):
            ev = _build(
                "teamtailor", slug, f"{item.findtext('guid')}:{city}:{country}", (item.findtext("title") or "").strip(),
                ", ".join(p for p in (city, country) if p), item.findtext("link"), published and published.isoformat(),
                details={"workplace": remote}, text=text,
            )
            if ev:
                out.append(ev)
    return out


def parse_breezy(jobs, slug):
    out = []
    for job in jobs or []:
        place = job.get("location") or {}
        country = place.get("country") or {}
        state = (place.get("state") or {}).get("name")
        ev = _build(
            "breezy", slug, job.get("id"), job.get("name"),
            ", ".join(p for p in (place.get("city"), state, country.get("name")) if p) or place.get("name"),
            job.get("url"), job.get("published_date"), country=country.get("id"),
            details={"workplace": "remote" if place.get("is_remote") else None},
        )
        if ev:
            out.append(ev)
    return out


def _with_ad(source, slug, ad_id, title, place, url, workplace_, read, country=None):
    """An event of a board that shows date and text only on the ad's own page, which `read` returns."""
    ev = _build(source, slug, f"{slug}:{ad_id}", title, place, url, None, country=country, details={"workplace": workplace_})
    if not ev:
        return None
    if ev["dedupe_key"] in READ:
        ev["event_date"] = READ[ev["dedupe_key"]]
    else:
        published, text = read(url)
        text = plain_text(text or "")
        ev.update(event_date=_parse_date(published), skills=extract(title, text), text=text)
    return ev


def parse_bamboohr(payload, slug, read):
    out = []
    for job in (payload or {}).get("result") or []:
        at, office = job.get("atsLocation") or {}, job.get("location") or {}
        place = ", ".join(p for p in (at.get("city") or office.get("city"), at.get("state") or at.get("province") or office.get("state"),
                                      at.get("country")) if p)
        kind = {"1": "remote", "2": "hybrid"}.get(str(job.get("locationType")))
        ev = _with_ad("bamboohr", slug, job.get("id"), job.get("jobOpeningName"), place,
                      BAMBOOHR_AD.format(slug=slug, id=job.get("id")), kind, read)
        if ev:
            out.append(ev)
    return out


def parse_gupy(page, slug, read):
    """Brazil's most used job board. The list is in the page as JSON."""
    out = []
    for job in page.get("jobs") or []:
        office = job.get("workplace") or {}
        at = office.get("address") or {}
        place = ", ".join(p for p in (at.get("city"), at.get("state"), at.get("country")) if p)
        ev = _with_ad("gupy", slug, job.get("id"), job.get("title"), place, GUPY_AD.format(slug=slug, id=job.get("id")),
                      {"on-site": "onsite"}.get(office.get("workplaceType"), office.get("workplaceType")), read)
        if ev:
            out.append(ev)
    return out


# --- live fetchers --------------------------------------------------------

def fetch_ashby(slug):
    return parse_ashby(boards.get(ASHBY_URL.format(slug=slug), timeout=60).json(), slug)


def fetch_recruitee(slug):
    return parse_recruitee(boards.get(RECRUITEE_URL.format(slug=slug)).json(), slug)


def fetch_workable(slug):
    return parse_workable(boards.get(WORKABLE_URL.format(slug=slug)).json(), slug)


def fetch_personio(slug):
    return parse_personio(boards.get(PERSONIO_URL.format(slug=slug)).content, slug)


def fetch_teamtailor(slug):
    return parse_teamtailor(boards.get(TEAMTAILOR_URL.format(slug=slug)).content, slug)


def fetch_breezy(slug):
    return parse_breezy(boards.get(BREEZY_URL.format(slug=slug)).json(), slug)


def _bamboohr_ad(url):
    ad = boards.get(f"{url}/detail").json()["result"]["jobOpening"]
    return ad.get("datePosted"), ad.get("description")


def fetch_bamboohr(slug):
    return parse_bamboohr(boards.get(BAMBOOHR_URL.format(slug=slug)).json(), slug, _bamboohr_ad)


def gupy_page(url):
    found = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', boards.get(url).text, re.S)
    if not found:
        raise RuntimeError("the page holds no data: its layout has probably changed")
    return json.loads(found[1])["props"]["pageProps"]


def _gupy_ad(url):
    ad = gupy_page(url)["job"]
    return ad.get("publishedAt"), " ".join(ad.get(part) or "" for part in ("description", "responsibilities", "prerequisites"))


def fetch_gupy(slug):
    return parse_gupy(gupy_page(GUPY_URL.format(slug=slug)), slug, _gupy_ad)


VENDORS = [(vendor, boards.slugs_of(vendor), fetch) for vendor, fetch in (
    ("ashby", fetch_ashby), ("personio", fetch_personio), ("recruitee", fetch_recruitee),
    ("workable", fetch_workable), ("teamtailor", fetch_teamtailor),
    ("breezy", fetch_breezy), ("bamboohr", fetch_bamboohr), ("gupy", fetch_gupy))]


def run():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        READ.update(db.query(Event.dedupe_key, Event.event_date).filter(
            Event.source_name.in_(("bamboohr", "gupy")), Event.skills.isnot(None), Event.text_hash.isnot(None)))
        return boards.ingest(db, VENDORS)
    finally:
        db.close()


if __name__ == "__main__":
    run()
