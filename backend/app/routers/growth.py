"""
Where hiring grows and where it shrinks: jobs opened and taken down, never open jobs alone.

    net change = opened - closed

Only employers followed for the whole time are counted (changes.py), so a new
source is no hiring boom. People in layoff notices stand next to the change and
are not subtracted from it: a notice covers every line of work, names the place
of the notice and not of the desk, and often months ahead of the last day.
"""
import threading
import time
import weakref
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..changes import companies_followed, movements, ready_from, rows_since, since_when
from ..database import get_db
from ..models import Event
from ..offices import city_name, near, points
from ..places import country_name
from ..roles import classify
from .job_pages import COLUMNS, board
from .pages import _notices, _people, _place, company_slugs

router = APIRouter(prefix="/api", tags=["growth"])

ENOUGH_COMPANY = 20     # jobs then or now, for a place in the list of employers
ENOUGH_CITY = 5
LISTED = 15
CACHE_SECONDS = 1800
_cache = weakref.WeakKeyDictionary()        # engine -> {days: (time, answer)}
_working = threading.Lock()


def _numbers(m):
    return {"then": m.then, "now": m.now, "opened": m.opened, "closed": m.closed, "net": m.now - m.then}


def _work_out(db, days):
    now = datetime.utcnow()
    since = since_when(db, now=now, days=days)
    ready = ready_from(db)
    head = {"generated_at": now.isoformat(timespec="seconds"), "days": days, "since": since and since.date().isoformat(),
            "ready_from": ready and ready.date().isoformat()}
    if not since:
        return {**head, "employers": 0, "all": None, "layoffs": None, "roles": [], "countries": [], "cities": [], "growing": [], "shrinking": []}
    known = companies_followed(db, since)
    rows = [e for e in rows_since(db.query(*COLUMNS), db, since) if e.company in known]
    at_city = {}
    for e in rows:
        for at in points(e):
            at_city.setdefault(at, []).append(e)

    def groups(e):
        yield "all", None
        yield "company", e.company
        yield "role", classify(e.title)[0]
        if e.country:
            yield "country", e.country
        for at in points(e):
            yield "city", at
    moves = movements(rows, since, groups)

    def of(kind, fewest=1):
        return [(name, m) for (k, name), m in moves.items() if k == kind and max(m.then, m.now) >= fewest]
    notices = _notices(db).filter(Event.event_date >= since).all()
    b, slugs = board(db), company_slugs(db)
    cities = []
    for at, m in of("city", ENOUGH_CITY):
        slug = b.city_at.get(at)
        name = b.wheres[slug].name if slug else city_name(at_city[at], at) or _place(at_city[at][0])
        cities.append({"name": name, "country": at[2], "lat": at[0], "lon": at[1], **_numbers(m),
                       "people_in_notices": _people([e for e in notices if near(at, e)]),
                       **({"page": f"jobs/tech/{slug}/"} if ("tech", slug) in b.pages else {})})
    companies = [{"company": name, **_numbers(m), "people_in_notices": _people([e for e in notices if e.company == name]),
                  **({"page": f"company/{slugs[name]}/"} if name in slugs else {})} for name, m in of("company", ENOUGH_COMPANY)]
    largest = lambda list_: sorted(list_, key=lambda r: -max(r["then"], r["now"]))  # noqa: E731
    return {
        **head, "employers": len({e.company for e in rows}), "all": _numbers(moves["all", None]) if ("all", None) in moves else None,
        "layoffs": {"notices": len(notices), "people": _people(notices)},
        "roles": largest({"role": name, **_numbers(m)} for name, m in of("role")),
        "countries": largest({"country": name, "name": country_name(name), **_numbers(m)} for name, m in of("country", ENOUGH_CITY)),
        "cities": largest(cities),
        "growing": sorted((c for c in companies if c["net"] > 0), key=lambda c: (-c["net"], c["company"]))[:LISTED],
        "shrinking": sorted((c for c in companies if c["net"] < 0), key=lambda c: (c["net"], c["company"]))[:LISTED],
    }


def growth(db, days):
    """The answer of /api/delta, kept for half an hour: it takes seconds to work out."""
    kept = _cache.setdefault(db.get_bind(), {})
    with _working:
        if days not in kept or time.monotonic() - kept[days][0] > CACHE_SECONDS:
            kept[days] = (time.monotonic(), _work_out(db, days))
    return kept[days][1]


@router.get("/delta")
def delta(days: int = Query(30, ge=7, le=30, description="compare with this many days ago"), db: Session = Depends(get_db)):
    """
    Jobs opened and taken down since then, by kind of work, country, city and employer.

    `since` is null while the unbroken collection is shorter than a week;
    `ready_from` then tells the first day with an answer.
    """
    return growth(db, days)
