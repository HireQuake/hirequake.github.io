"""
Structured, high-confidence hiring signal from public ATS job boards
(Greenhouse + Lever). No API key required.

Run standalone:
    python -m ingestion.greenhouse_fetcher

This requires outbound internet access, which the sandbox this MVP was
scaffolded in does NOT have (its network is allowlisted to a few domains).
It will work as-is once you run it on your own machine / server / CI.

Geocoding tries the free static TECH_HUBS table first, then optionally
Nominatim (set NOMINATIM_FALLBACK=1) for locations that table doesn't cover
-- see app/geocode.py for why that's opt-in rather than always-on.
"""
import sys
import os
import hashlib
import re
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, Base, engine
from app.models import Event
from ingestion import boards, geo_report
from ingestion.tech_roles import is_tech  # noqa: E402
from ingestion.details import greenhouse_salary, lever_salary, workplace
from app.skills import extract, plain_text

GREENHOUSE_COMPANIES = boards.slugs_of("greenhouse")
LEVER_COMPANIES = boards.slugs_of("lever")


def _display_name(slug: str, vendor="greenhouse") -> str:
    return boards.display_name(vendor, slug)


GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content={content}"
LEVER_URL = "https://api.lever.co/v0/postings/{slug}?mode=json"


def _dedupe_key(source: str, external_id: str) -> str:
    return hashlib.sha256(f"{source}:{external_id}".encode()).hexdigest()


def _workplace_field(job):
    """Some companies keep it in a custom field, "Location Type" or "Workplace Type"."""
    for field in job.get("metadata") or []:
        if re.search(r"location type|workplace|work type", field.get("name") or "", re.I):
            return workplace(str(field.get("value") or ""))
    return None


def fetch_greenhouse(slug: str, detailed=frozenset()):
    """
    The board's tech jobs. Salaries and skills are only in the full texts, about 5 MB a
    board, so those are downloaded when there is a posting not in `detailed`
    (dedupe keys whose text has been read), and not on every run.
    """
    def ask(content):
        resp = boards.get(GREENHOUSE_URL.format(slug=slug, content=str(content).lower()), timeout=60)
        return [job for job in resp.json().get("jobs", []) if is_tech(job.get("title", ""))]

    jobs, read = ask(False), False
    if any(_dedupe_key("greenhouse", str(job.get("id"))) not in detailed for job in jobs):
        try:
            jobs, read = ask(True), True
        except (requests.RequestException, ValueError) as error:
            # The jobs are known already; only the details are missing.
            print(f"[greenhouse] {slug}: no full texts this time ({error})")
    out = []
    for job in jobs:
        location_name = (job.get("location") or {}).get("name", "")
        place = geo_report.locate(location_name)
        if not place:
            continue
        text = plain_text(job.get("content")) if read else None
        out.append({
            "kind": "hiring",
            "company": _display_name(slug),
            "title": job.get("title", ""),
            "city": location_name,
            **place,
            # Not updated_at: it moves with every edit, which piled months of
            # postings onto the week of the last one.
            "event_date": _parse_date(job.get("first_published") or job.get("updated_at")),
            "source_name": "greenhouse",
            "source_url": job.get("absolute_url"),
            "confidence": "high",
            "raw_snippet": location_name,
            "workplace": _workplace_field(job) or workplace(location_name),
            "detailed_at": datetime.utcnow() if read else None,
            "dedupe_key": _dedupe_key("greenhouse", str(job.get("id"))),
            "skills": extract(job.get("title"), text) if read else None,
            "text": text if read else None,
            **(greenhouse_salary(job.get("content")) if read else {}),
        })
    return out


def fetch_lever(slug: str):
    jobs = boards.get(LEVER_URL.format(slug=slug)).json()
    out = []
    for job in jobs:
        title = job.get("text", "")
        if not is_tech(title):
            continue
        location_name = (job.get("categories") or {}).get("location", "")
        place = geo_report.locate(location_name, job.get("country"))
        if not place:
            continue
        parts = [job.get("descriptionPlain"), *(plain_text(part.get("content")) for part in job.get("lists") or []), job.get("additionalPlain")]
        out.append({
            "kind": "hiring",
            "company": _display_name(slug, "lever"),
            "title": title,
            "city": location_name,
            **place,
            "event_date": _parse_date_ms(job.get("createdAt")),
            "source_name": "lever",
            "source_url": job.get("hostedUrl"),
            "confidence": "high",
            "raw_snippet": location_name,
            "workplace": workplace(job.get("workplaceType") or location_name),
            "dedupe_key": _dedupe_key("lever", str(job.get("id"))),
            "skills": extract(title, *parts),
            "text": "\n".join(filter(None, parts)),
            **lever_salary(job.get("salaryRange")),
        })
    return out


def _parse_date(value):
    if not value:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def _parse_date_ms(value_ms):
    if not value_ms:
        return datetime.now(timezone.utc)
    return datetime.fromtimestamp(value_ms / 1000, tz=timezone.utc)


def run():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        detailed = {key for (key,) in db.query(Event.dedupe_key).filter(
            Event.source_name == "greenhouse", Event.detailed_at.isnot(None), Event.skills.isnot(None), Event.text_hash.isnot(None))}
        # returned so run_tracker/run_ingest can record real counts, not just print them
        return boards.ingest(db, [
            ("greenhouse", GREENHOUSE_COMPANIES, lambda slug: fetch_greenhouse(slug, detailed)),
            ("lever", LEVER_COMPANIES, fetch_lever),
        ])
    finally:
        db.close()


if __name__ == "__main__":
    run()
