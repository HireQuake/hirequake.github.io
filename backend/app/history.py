"""
How many jobs of which kind each employer had in each city, week by week.

The times kept with every ad already tell what was open on a past day. This
keeps what they do not: how the ads were understood in that week. Rules for
places, roles and seniority get better, titles are edited, and wrong rows are
deleted; the past must not change with them.

A row is written only when a number differs from the last one written, 0
included. So the number of a week is the newest row that is not younger. All
of them every week would be 143,000 rows.
"""
from datetime import datetime, timedelta

from sqlalchemy import func

from .live import UNSEEN_DAYS, is_live
from .models import Event, OfficeWeek
from .offices import points
from .roles import classify

CHUNK = 20000


def monday(day):
    return (day - timedelta(days=day.weekday())).date()


def places(e):
    """The cities of an ad; without one its state or country, "US/CA" or "US"."""
    cities = [f"{lat},{lon},{country}" for lat, lon, country in points(e)]
    return cities or ["/".join(filter(None, (e.country, e.region if e.location_precision != "country" else None)))]


def _now_open(db):
    found = {}
    rows = db.query(Event.id, Event.job_key, Event.company, Event.title, Event.city, Event.region, Event.country, Event.lat, Event.lon,
                    Event.location_precision).filter(Event.kind == "hiring", Event.confidence != "demo", is_live(db))
    for e in rows.yield_per(5000):
        role, level = classify(e.title)
        for place in places(e):
            found.setdefault((e.company, place, role, level), set()).add(e.job_key or e.id)
    return {key: len(jobs) for key, jobs in found.items()}


def week_of(db, week=None):
    """{(company, place, role, level): jobs} in the week that begins on that Monday; the newest one by default."""
    query = db.query(OfficeWeek.company, OfficeWeek.place, OfficeWeek.role, OfficeWeek.level, OfficeWeek.jobs)
    if week:
        query = query.filter(OfficeWeek.week <= week)
    known = {}
    for *key, jobs in query.order_by(OfficeWeek.week).yield_per(5000):
        known[tuple(key)] = jobs
    return {key: jobs for key, jobs in known.items() if jobs}


def _quiet(db):
    """Employers with ads that nobody could check lately: their jobs are neither open nor gone."""
    newest = db.query(func.max(Event.last_seen_at)).filter(Event.kind == "hiring").scalar()
    if not newest:
        return set()
    return {c for (c,) in db.query(Event.company).filter(Event.kind == "hiring", Event.closed_at.is_(None),
                                                         Event.last_seen_at < newest - timedelta(days=UNSEEN_DAYS)).distinct()}


def remember_offices(db, now=None):
    """Write this week's numbers where they changed. A later run in the same week replaces them. Returns the rows written."""
    week = monday(now or datetime.utcnow())
    current = _now_open(db)
    if not current:         # a failed collection is not the end of all jobs
        return 0
    db.query(OfficeWeek).filter(OfficeWeek.week == week).delete()
    before, quiet = week_of(db), _quiet(db)
    changed = [{"company": key[0], "place": key[1], "role": key[2], "level": key[3], "week": week, "jobs": current.get(key, 0)}
               for key in current.keys() | before.keys() if current.get(key, 0) != before.get(key, 0) and key[0] not in quiet]
    for i in range(0, len(changed), CHUNK):
        db.bulk_insert_mappings(OfficeWeek, changed[i:i + CHUNK])
    db.commit()
    return len(changed)
