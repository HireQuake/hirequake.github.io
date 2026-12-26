"""
How many jobs were opened and taken down since a day in the past.

Nothing has to be recorded for it: an ad keeps the time it was first seen and
the time it was gone, so what was open on any past day can be counted. Two
things would make a false growth, and are left out:

- an employer added since then, or a second job board of a known one (all its
  jobs are "new"): only employers followed for the whole time are compared;
- days without collection: the time before the last long gap is not used.
"""
import time
import weakref
from datetime import datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import func, or_

from .live import UNSEEN_DAYS
from .models import Event

WINDOW_DAYS = 30
SHORTEST_DAYS = 7       # a change over fewer days says more about the time of the week
GAP_DAYS = 7
SETTLE = timedelta(days=1)      # the first collection of an employer may take several runs
CACHE_SECONDS = 1800
_followed = weakref.WeakKeyDictionary()     # engine -> (time, start, {company: followed since})


def followed(db):
    """(when the unbroken collection began or None, {company: when the first job of its newest job board was seen})"""
    engine = db.get_bind()
    known = _followed.get(engine)
    if not known or time.monotonic() - known[0] > CACHE_SECONDS:
        real = db.query(Event).filter(Event.kind == "hiring", Event.confidence != "demo", Event.first_seen_at.isnot(None))
        days = sorted((datetime.fromisoformat(str(d)) for (d,) in real.with_entities(func.date(Event.first_seen_at)).distinct()), reverse=True)
        start = days[0] if days else None
        for day in days[1:]:
            if start - day > timedelta(days=GAP_DAYS):
                break
            start = day
        firsts = {}
        for company, first in real.with_entities(Event.company, func.min(Event.first_seen_at)).group_by(Event.company, Event.source_name):
            firsts[company] = max(first, firsts.get(company, first))
        known = _followed[engine] = (time.monotonic(), start, firsts)
    return known[1:]


def since_when(db, company=None, now=None, days=WINDOW_DAYS):
    """The day to compare with: so many days ago, or later when the history is shorter; None when it is too short."""
    now = now or datetime.utcnow()
    start, firsts = followed(db)
    first = firsts.get(company) if company else start
    if not start or not first:
        return None
    since = max(now - timedelta(days=days), max(start, first) + SETTLE)
    return since if now - since >= timedelta(days=SHORTEST_DAYS) else None


def ready_from(db):
    """The first day on which a change can be told, if the collection goes on without a gap."""
    start = followed(db)[0]
    return start + SETTLE + timedelta(days=SHORTEST_DAYS) if start else None


def companies_followed(db, since):
    return {c for c, first in followed(db)[1].items() if first <= since - SETTLE}


def rows_since(query, db, since):
    """The ads that were up at any time since then. One that merely stopped being checked is neither open nor closed."""
    newest = db.query(func.max(Event.last_seen_at)).filter(Event.kind == "hiring").scalar() or datetime.utcnow()
    return query.filter(Event.kind == "hiring", Event.confidence != "demo", Event.first_seen_at.isnot(None),
                        or_(Event.closed_at > since, Event.closed_at.is_(None) & (Event.last_seen_at >= newest - timedelta(days=UNSEEN_DAYS))))


def movements(rows, since, groups):
    """
    {group: (then, now, opened, closed)}, where now = then + opened - closed.
    `groups(row)` names the groups of an ad. An ad in several cities is one job in each.

    A job is opened when none of its ads was up on that day, and closed when
    none is up now. One that came and went in between is in both numbers.
    """
    then, now, seen = {}, {}, {}
    for e in rows:
        job = e.job_key or e.id
        for group in groups(e):
            seen.setdefault(group, set()).add(job)
            if e.first_seen_at <= since:
                then.setdefault(group, set()).add(job)
            if e.closed_at is None:
                now.setdefault(group, set()).add(job)
    out = {}
    for g, all_ in seen.items():
        old, open_ = then.get(g, set()), now.get(g, set())
        out[g] = SimpleNamespace(then=len(old), now=len(open_), opened=len(all_ - old), closed=len(all_ - open_))
    return out


def signed(change):
    return f"{change:+,}" if change else "0"
