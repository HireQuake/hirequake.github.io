"""
Write the API's answers to files, so the map can run without a server.

    python -m app.export_static --out ../frontend/public/data

A scheduled GitHub Actions job ingests, runs this and publishes the result on
GitHub Pages. The files are produced by calling the real endpoints, so the
static site and the server cannot disagree about a number.

Anything that depends on the viewer (map area, date range, confidence) is
filtered in the browser: see frontend/src/staticApi.js.
"""
import argparse
import json
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from .database import SessionLocal
from .limiter import limiter
from .live import real_or_demo
from .main import app
from .models import Event, IngestionRun
from .routers.events import MAP_MAX, _map_cache
from .routers.pages import one_index, page_paths
from .routers.signals import daily_open

HIRING_PIPELINES = ("greenhouse", "ats_boards", "workday", "jobtech")
MAX_COMPANIES = 30000
TIMELINE_DAYS = 90
# The windows the interface offers: (days, bucket). Keep in step with App.jsx.
TREND_WINDOWS = ((30, "week"), (90, "week"), (180, "week"), (365, "week"), (730, "month"))


class ExportError(Exception):
    pass


def check_fresh(db, hours):
    """Refuse to publish old data under a new date."""
    since = datetime.utcnow() - timedelta(hours=hours)
    fresh = (
        db.query(IngestionRun)
        .filter(IngestionRun.source_name.in_(HIRING_PIPELINES), IngestionRun.status == "ok",
                IngestionRun.started_at >= since)
        .count()
    )
    if not fresh:
        raise ExportError(f"no hiring source succeeded in the last {hours}h")


def _timelines(companies):
    """
    Daily open counts, one list per company to keep the file small. Worked out
    by the endpoint's own function, but read at once: thousands of requests
    took longer than the collection.
    """
    now = datetime.utcnow()
    db = SessionLocal()
    try:
        seen = {}
        for company, *times in db.query(Event.company, Event.first_seen_at, Event.closed_at).filter(
                Event.kind == "hiring", Event.first_seen_at.isnot(None), real_or_demo(db)):
            seen.setdefault(company, []).append(times)
    finally:
        db.close()
    return {"start": (now - timedelta(days=TIMELINE_DAYS)).date().isoformat(), "days": TIMELINE_DAYS,
            "counts": {row["company"]: daily_open(seen.get(row["company"], []), TIMELINE_DAYS, now)
                       for row in companies if row["hiring_count"]}}


def _write_pages(client, out):
    """Layoff, state and company pages with their feeds (routers/pages.py)."""
    # Remove what an earlier run wrote, or a company that left the data
    # would keep its page in a local folder.
    for folder in ("layoffs", "company", "jobs", "market", "methods", "ru"):
        shutil.rmtree(out / folder, ignore_errors=True)
    db = SessionLocal()
    try:
        with one_index(db):
            pages, feeds = page_paths(db)
            for path in [*pages, *feeds, "pages.css", "sitemap.xml", "robots.txt"]:
                response = client.get(f"/{path}")
                if response.status_code != 200:
                    raise ExportError(f"/{path}: HTTP {response.status_code}")
                target = out / (f"{path}index.html" if path.endswith("/") else path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(response.content)
    finally:
        db.close()
    print(f"wrote {len(pages)} pages and {len(feeds)} feeds")


def export(client, out, pages_out=None):
    def get(path, **params):
        response = client.get(path, params=params)
        if response.status_code != 200:
            raise ExportError(f"{path}: HTTP {response.status_code}")
        return response.json()

    _map_cache.clear()
    events = get("/api/map")
    if events["cut"]:
        raise ExportError(f"more than {MAP_MAX} events: the map would silently lose some")
    # First: it counts the jobs, and only then is it known which companies have a page in Russian.
    search_pages = get("/api/search-pages")
    companies = get("/api/companies", limit=MAX_COMPANIES)
    if len(companies) >= MAX_COMPANIES:
        raise ExportError(f"more than {MAX_COMPANIES} companies: search would miss some")
    files = {
        "map": events,
        "overview": get("/api/overview"),
        "links": get("/api/links"),
        "search-pages": search_pages,
        "companies": companies,
        "timelines": _timelines(companies),
        "stats": get("/api/stats"),
        "countries": get("/api/stats/by-country", limit=25),
        "quality": get("/api/quality"),
        "delta-7": get("/api/delta", days=7),
        "delta-30": get("/api/delta", days=30),
        "meta": get("/api/meta"),
        "sources": get("/api/sources"),
        "trends": {
            str(days): get("/api/trends", days=days, bucket=bucket)
            for days, bucket in TREND_WINDOWS
        },
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        (out / f"{name}.json").write_text(text, encoding="utf-8")
    if pages_out:
        _write_pages(client, pages_out)
    csv = client.get("/api/events/export", params={"days": 3650, "limit": MAP_MAX})
    (out / "events.csv").write_bytes(csv.content)
    return files["stats"]


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pages", type=Path, metavar="DIR",
                        help="also write the layoff and company pages (set SITE_URL for absolute links)")
    parser.add_argument("--require-fresh-hours", type=float, metavar="N",
                        help="fail unless a hiring source succeeded in the last N hours")
    args = parser.parse_args()
    limiter.enabled = False
    try:
        if args.require_fresh_hours:
            db = SessionLocal()
            try:
                check_fresh(db, args.require_fresh_hours)
            finally:
                db.close()
        # Entered once: otherwise every request starts a thread and an event loop.
        with TestClient(app) as client:
            stats = export(client, args.out, args.pages)
    except ExportError as error:
        sys.exit(f"export stopped: {error}")
    print(f"exported {stats['hiring']} open postings and {stats['layoffs']} layoffs")


if __name__ == "__main__":
    main()
