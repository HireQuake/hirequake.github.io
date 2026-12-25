import csv
import hashlib
import io
import json
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, case, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..jobkey import JOB
from ..live import OLD_DAYS, is_live, real_or_demo
from ..models import Event
from ..roles import classify

router = APIRouter(prefix="/api", tags=["events"])


def _apply_common_filters(q, kind, days, country, min_confidence, source=None):
    """Shared by /events and /events/export so the CSV a user downloads always
    matches what they were just looking at on the map -- same filters, same
    rows, just a different shape."""
    if days:
        cutoff = datetime.utcnow() - timedelta(days=days)
        q = q.filter(Event.event_date.isnot(None), Event.event_date >= cutoff)
    if kind:
        q = q.filter(Event.kind == kind)
    if country:
        q = q.filter(Event.country == country)
    if source:
        # Comma-separated so the UI can offer "show me ATS + WARN only"
        # without needing one request per source.
        wanted = [s.strip() for s in source.split(",") if s.strip()]
        if wanted:
            q = q.filter(Event.source_name.in_(wanted))
    if min_confidence:
        order = {"demo": 0, "low": 0, "medium": 1, "high": 2}
        threshold = order.get(min_confidence, 0)
        allowed = [k for k, v in order.items() if v >= threshold]
        q = q.filter(Event.confidence.in_(allowed))
    return q


def _event_properties(e):
    return {
        "id": e.id,
        "kind": e.kind,
        "company": e.company,
        "title": e.title,
        "headcount": e.headcount,
        "city": e.city,
        "region": e.region,
        "country": e.country,
        "event_date": e.event_date.isoformat() if e.event_date else None,
        "source_name": e.source_name,
        "source_url": e.source_url,
        "confidence": e.confidence,
        # How precisely lat/lon locate this: "city", "state" (the point is a
        # state centroid, not the actual town) or null for rows written
        # before the column existed. Exposed so the map can draw a
        # state-level point differently instead of implying precision the
        # data doesn't have.
        "location_precision": e.location_precision,
        "workplace": e.workplace,
        "salary_min": e.salary_min,
        "salary_max": e.salary_max,
        "salary_currency": e.salary_currency,
        "salary_period": e.salary_period,
        "skills": e.skills.split("|") if e.skills else [],
        # Equal for ads of one job, see app/jobkey.py.
        "job_key": e.job_key,
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """
    Also reports schema drift, so a deploy smoke-test catches it.

    A health check that says "ok" while every real query is dying on a
    missing column is worse than no health check -- that combination is what
    turned a failed migration into a silently blank map.

    Checked against the request's own session, so it reports on the database
    actually being served rather than on whatever the module-level engine
    happens to point at.
    """
    from ..database import check_schema_is_current, SCHEMA_HELP

    problems = check_schema_is_current(bind=db.get_bind())
    if problems:
        return {"status": "degraded", "schema_problems": problems, "fix": SCHEMA_HELP}
    return {"status": "ok"}


# One list of columns for the server and frontend/src/dataset.js.
MAP_FIELDS = ["id", "kind", "company", "title", "place", "date", "source", "confidence", "headcount", "role", "level", "workplace", "salary_min", "salary_max",
              "currency", "period", "skills", "job"]
# Repeated values are sent once and referred to by number.
MAP_SHARED = ("kind", "company", "source", "confidence", "role", "level", "workplace", "currency", "period")
MAP_PLACE = ("city", "region", "country", "lat", "lon", "precision")      # one number for all six
MAP_NEWEST = 60                 # jobs in the list before the whole map is there
# What the database is asked for: reading whole rows took three times as long.
MAP_COLUMNS = [getattr(Event, name) for name in (
    "id", "kind", "company", "title", "city", "region", "country", "lat", "lon", "location_precision", "event_date",
    "source_name", "source_url", "confidence", "headcount", "workplace", "salary_min", "salary_max", "salary_currency",
    "salary_period", "skills", "job_key")]
# Collection takes place every few hours.
MAP_CACHE_SECONDS = 300
MAP_TOO_OLD_SECONDS = 3600      # nobody came for an hour: wait for a new one
MAP_MAX = 400_000
_map_cache = {}


_building = threading.Lock()


def _build_map(db):
    parts = {}
    for name, payload in _map_payload(db).items():
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        parts[name] = body, f'"{hashlib.sha256(body).hexdigest()[:32]}"'
    cached = _map_cache[str(db.get_bind().url)] = (time.monotonic(), parts)
    return cached


def _rebuild_map(bind):
    try:
        with Session(bind) as db:
            _build_map(db)
    finally:
        _building.release()


def _start(work, *args):
    threading.Thread(target=work, args=args, daemon=True).start()


def _cached(request, db, part):
    """`part` of the map from memory. An old one is still sent while a new one is made: that takes seconds."""
    key = str(db.get_bind().url)
    cached = _map_cache.get(key)
    if not cached or time.monotonic() - cached[0] > MAP_TOO_OLD_SECONDS:
        with _building:             # visitors who come together wait for one map
            newer = _map_cache.get(key)
            cached = newer if newer and newer is not cached else _build_map(db)
    elif time.monotonic() - cached[0] > MAP_CACHE_SECONDS and _building.acquire(blocking=False):
        _start(_rebuild_map, db.get_bind())
    body, etag = cached[1][part]
    headers = {"ETag": etag, "Cache-Control": "public, max-age=60"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


@router.get("/links")
def map_links(request: Request, db: Session = Depends(get_db)):
    """
    Addresses of the ads on the map, {id: url}. A third of all the data and
    needed only when somebody opens an ad, so they are apart from /map.
    """
    return _cached(request, db, "links")


@router.get("/overview")
def map_overview(request: Request, db: Session = Depends(get_db)):
    """The first picture of the map. Its generated_at also tells whether /map has to be downloaded again."""
    return _cached(request, db, "overview")


@router.get("/map")
def map_data(request: Request, db: Session = Depends(get_db)):
    """
    Everything the map shows, in one compact answer.

    /events returns GeoJSON for one viewport and at most 5,000 rows of it.
    With 14,000 live events the map silently showed a third. The browser can
    hold all of them; it then filters without asking the server again.
    """
    return _cached(request, db, "map")


def _map_payload(db):
    # Layoffs older than a year stay on the pages and in the export.
    since = datetime.utcnow() - timedelta(days=370)
    rows = (db.query(*MAP_COLUMNS).filter(Event.lat.isnot(None), Event.lon.isnot(None), is_live(db))
            .filter(or_(Event.kind == "hiring", Event.event_date >= since))
            .order_by(Event.event_date.desc(), Event.id.desc()).limit(MAP_MAX + 1).all())
    cut = len(rows) > MAP_MAX       # counted here: copies are merged below
    rows = rows[:MAP_MAX]
    shared = {name: {} for name in MAP_SHARED}
    skills = {}
    # Ads of one job in one place are one icon. The first ad ever seen stays,
    # so that links to it keep working. In several places it is several icons
    # with a common number in "job".
    first = {}
    for e in rows:
        if e.kind == "hiring" and e.job_key:
            at = (e.job_key, round(e.lat, 3), round(e.lon, 3))
            first[at] = min(e.id, first.get(at, e.id))
    places = Counter(key for key, *_ in first)
    numbers, links, spots = {}, {}, {}
    out = []
    for e in rows:
        number = None
        if e.kind == "hiring" and e.job_key:
            if first[e.job_key, round(e.lat, 3), round(e.lon, 3)] != e.id:
                continue
            if places[e.job_key] > 1:
                number = numbers.setdefault(e.job_key, len(numbers))
        role, level = classify(e.title) if e.kind == "hiring" else (None, None)
        values = dict(zip(MAP_FIELDS, (
            e.id, e.kind, e.company, e.title, spots.setdefault((
                e.city, e.region, e.country, round(e.lat, 3), round(e.lon, 3), e.location_precision), len(spots)), int(e.event_date.replace(tzinfo=timezone.utc).timestamp()) if e.event_date else None,
            e.source_name, e.confidence, e.headcount, role, level, e.workplace, e.salary_min,
            e.salary_max, e.salary_currency, e.salary_period,
            [skills.setdefault(s, len(skills)) for s in e.skills.split("|")] if e.skills else None, number)))
        for name, table in shared.items():
            if values[name] is not None:
                values[name] = table.setdefault(values[name], len(table))
        out.append(list(values.values()))
        if e.source_url:
            links[e.id] = e.source_url
    now = datetime.utcnow()
    head = {"generated_at": now.isoformat(timespec="seconds"), "cut": cut}
    tables = {name: list(table) for name, table in {**shared, "skills": skills}.items()}
    places = list(spots)
    return {"links": links, "map": {**head, **_columns(out, tables, places)}, "overview": {**head, **_overview(out, tables, places, now)}}


def _columns(rows, shared, places):
    """
    Column by column: a quarter smaller than row by row, and the browser keeps
    it as it is instead of making an object with 26 fields for each of 240,000 jobs.
    """
    columns = {name: list(values) for name, values in zip(MAP_FIELDS, zip(*rows) if rows else [()] * len(MAP_FIELDS))}
    before, dates = 0, []
    for value in columns["date"]:           # newest first, so the steps are small
        dates.append(None if value is None else before - value)
        before = before if value is None else value
    columns["date"] = dates
    for name, values in columns.items():
        filled = [i for i, v in enumerate(values) if v is not None]
        if len(filled) < len(values) / 2:   # mostly empty: only where something is, and what
            columns[name] = {"at": [i - j for i, j in zip(filled, [0, *filled])], "is": [values[i] for i in filled]}
    return {"count": len(rows), "shared": shared, "places": {name: [p[i] for p in places] for i, name in enumerate(MAP_PLACE)}, "columns": columns}


def _overview(rows, shared, places, now):
    """What the map shows first, a hundred times smaller: the bubbles without any filter, and the newest jobs."""
    at = {name: i for i, name in enumerate(MAP_FIELDS)}
    hiring = shared["kind"].index("hiring") if "hiring" in shared["kind"] else None
    today = now.replace(tzinfo=timezone.utc).timestamp()
    bubbles, jobs, layoffs, newest = {}, set(), 0, []
    for row in rows:
        date, job = row[at["date"]], row[at["kind"]] == hiring
        if job and date is not None and date < today - OLD_DAYS * 86400:
            continue
        _, _, _, lat, lon, precision = places[row[at["place"]]]
        bubble = bubbles.setdefault((lat, lon), [lat, lon, 1, 0, 0])
        bubble[2] &= precision in ("county", "state", "country")
        bubble[3 if job else 4] += 1
        layoffs += not job
        if job:
            key = row[at["id"]] if row[at["job"]] is None else -1 - row[at["job"]]
            if key not in jobs and len(newest) < MAP_NEWEST and date is not None and date <= today:
                newest.append(row)
            jobs.add(key)
    # Only the names these jobs use.
    used, own, rows = {}, {}, []
    for row in newest:
        row = list(row)
        for name in shared:
            i = at[name]
            numbers = used.setdefault(name, {})
            if name == "skills" and row[i]:
                row[i] = [numbers.setdefault(v, len(numbers)) for v in row[i]]
            elif name != "skills" and row[i] is not None:
                row[i] = numbers.setdefault(row[i], len(numbers))
        row[at["place"]] = own.setdefault(row[at["place"]], len(own))
        row[at["job"]] = None
        rows.append(row)
    small = {name: [table[v] for v in used.get(name, {})] for name, table in shared.items()}
    return {"jobs": len(jobs), "layoffs": layoffs, "spots": list(bubbles.values()), "newest": _columns(rows, small, [places[v] for v in own])}


@router.get("/events")
def list_events(
    request: Request,
    response: Response,
    kind: Optional[str] = Query(None, description="hiring | layoff"),
    days: int = Query(180, description="only events from the last N days"),
    country: Optional[str] = None,
    min_confidence: Optional[str] = Query(None, description="high | medium | low"),
    source: Optional[str] = Query(
        None,
        description="comma-separated source_name filter, e.g. 'greenhouse,warn_act'",
    ),
    bbox: Optional[str] = Query(
        None,
        description="minLon,minLat,maxLon,maxLat -- restrict to the current map "
                     "viewport instead of pulling every point worldwide.",
    ),
    include_closed: bool = Query(False, description="also return postings that have been taken down"),
    limit: int = Query(5000, le=20000, description="hard cap to protect the API as data volume grows"),
    offset: int = Query(0),
    db: Session = Depends(get_db),
):
    """
    Returns a GeoJSON FeatureCollection, ready to drop straight into a
    MapLibre/Mapbox GeoJSON source.

    Sends an ETag. Panning a map re-requests the same viewport constantly,
    and most of those requests are for data that hasn't changed since the
    last ingestion run -- so a matching If-None-Match gets a 304 with no
    body instead of re-serializing thousands of features.
    """
    q = db.query(Event).filter(Event.lat.isnot(None), Event.lon.isnot(None))
    if not include_closed:
        q = q.filter(is_live(db))
    q = _apply_common_filters(q, kind, days, country, min_confidence, source)

    if bbox:
        try:
            min_lon, min_lat, max_lon, max_lat = (float(x) for x in bbox.split(","))
            q = q.filter(
                Event.lon >= min_lon, Event.lon <= max_lon,
                Event.lat >= min_lat, Event.lat <= max_lat,
            )
        except ValueError:
            pass  # malformed bbox -> ignore rather than 500

    rows = q.order_by(Event.event_date.desc()).offset(offset).limit(limit).all()

    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [e.lon, e.lat]},
            "properties": _event_properties(e),
        }
        for e in rows
    ]
    payload = {"type": "FeatureCollection", "features": features}

    # ETag over the actual response body. Cheaper approaches (max(ingested_at),
    # row count) are tempting but wrong here: they'd miss an edit that
    # replaced a row without changing either, and would collide across
    # different filter combinations that legitimately return different data.
    body = json.dumps(payload, sort_keys=True, default=str)
    etag = '"' + hashlib.sha256(body.encode("utf-8")).hexdigest()[:32] + '"'

    if request.headers.get("if-none-match") == etag:
        # 304 must not carry a body -- returning the payload here would
        # defeat the entire point of the check.
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "public, max-age=60"})

    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=60"
    return payload


@router.get("/events/export")
def export_events(
    kind: Optional[str] = Query(None, description="hiring | layoff"),
    days: int = Query(180, description="only events from the last N days"),
    country: Optional[str] = None,
    min_confidence: Optional[str] = Query(None, description="high | medium | low"),
    source: Optional[str] = Query(None, description="comma-separated source_name filter"),
    include_closed: bool = Query(False, description="also return postings that have been taken down"),
    limit: int = Query(20000, le=MAP_MAX, description="hard cap so a runaway export can't take down the DB"),
    db: Session = Depends(get_db),
):
    """
    Same filters as /events, but as a downloadable CSV instead of GeoJSON --
    for anyone who wants to actually analyze the data (spreadsheet, pandas,
    whatever) rather than just look at it on the map. Deliberately a plain
    CSV, not GeoJSON-as-CSV, so lat/lon are their own columns.
    """
    q = db.query(Event)
    if not include_closed:
        q = q.filter(is_live(db))
    q = _apply_common_filters(q, kind, days, country, min_confidence, source)
    rows = q.order_by(Event.event_date.desc()).limit(limit).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "kind", "company", "title", "headcount", "city", "region", "country",
        "lat", "lon", "location_precision", "event_date", "source_name",
        "source_url", "confidence", "workplace", "salary_min", "salary_max", "salary_currency", "salary_period",
        "skills", "job_key",
    ])
    for e in rows:
        writer.writerow([
            e.id, e.kind, e.company, e.title, e.headcount, e.city, e.region, e.country,
            e.lat, e.lon, e.location_precision or "",
            e.event_date.isoformat() if e.event_date else "",
            e.source_name, e.source_url, e.confidence, e.workplace or "", e.salary_min or "", e.salary_max or "",
            e.salary_currency or "", e.salary_period or "",
            e.skills or "", e.job_key or "",
        ])
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pulsemap_events.csv"},
    )


@router.get("/events/{event_id}")
def get_event(event_id: int, db: Session = Depends(get_db)):
    """
    One event by id. Needed for deep links -- sharing a URL that opens
    straight to a specific event shouldn't require pulling the whole
    viewport and hunting for it client-side.

    Declared *after* /events/export deliberately: FastAPI matches routes in
    declaration order, so a bare `{event_id}` above it would swallow
    /events/export and fail trying to parse "export" as an int. There's a
    regression test pinning this exact ordering.
    """
    e = db.query(Event).filter(Event.id == event_id).first()
    if not e:
        raise HTTPException(status_code=404, detail=f"No event with id {event_id}")
    return {
        **_event_properties(e),
        "lat": e.lat,
        "lon": e.lon,
        "raw_snippet": e.raw_snippet,
        "ingested_at": e.ingested_at.isoformat() if e.ingested_at else None,
    }


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    """
    Headline counts. `hiring` is what is open now, not everything ever seen,
    and a job open in several cities is one job.
    `total`/`hiring`/`layoffs` cover *real* data only;
    illustrative demo rows are reported separately as `demo`.

    They used to be lumped together, which meant the most prominent number
    in the whole product -- "N events tracked" -- silently included synthetic
    events. On a project whose entire position is that you can tell how much
    to trust each figure, blending the fake ones into the hero number is the
    one place it least belongs. Splitting them also makes a fresh install
    honest by construction: before any ingestion runs, `total` is 0 and
    `demo` is 72, rather than a confident 72 that means nothing.
    """
    real = db.query(Event).filter(Event.confidence != "demo", is_live(db))
    hiring = real.filter(Event.kind == "hiring").with_entities(func.count(func.distinct(JOB))).scalar()
    layoffs = real.filter(Event.kind == "layoff").count()
    return {
        "total": hiring + layoffs,
        "hiring": hiring,
        "layoffs": layoffs,
        # Counted only while they are on the map, see live.real_or_demo.
        "demo": db.query(Event).filter(Event.confidence == "demo", real_or_demo(db)).count(),
    }


@router.get("/stats/by-country")
def stats_by_country(
    limit: int = Query(50, le=250),
    db: Session = Depends(get_db),
):
    """
    Hiring/layoff counts grouped by country -- the natural "which regions are
    hot right now" view that a single world map full of dots doesn't answer
    at a glance. Events with no country on record (a real gap for some
    low-confidence GDELT matches) are grouped under "Unknown" rather than
    silently dropped. A job open in two countries counts in both.
    """
    rows = (
        db.query(
            func.coalesce(Event.country, "Unknown").label("country"),
            func.count(func.distinct(case((Event.kind == "hiring", JOB)))).label("hiring_count"),
            func.sum(case((Event.kind == "layoff", 1), else_=0)).label("layoff_count"),
        )
        .filter(is_live(db))
        .group_by(func.coalesce(Event.country, "Unknown"))
        .order_by(func.count(Event.id).desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "country": r.country,
            "hiring_count": r.hiring_count,
            "layoff_count": r.layoff_count,
            "net_signal": r.hiring_count - r.layoff_count,
            "total": r.hiring_count + r.layoff_count,
        }
        for r in rows
    ]
