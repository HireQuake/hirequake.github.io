"""
How long ads have been up, and which come back: what can be known about ads nobody is hired through.

Nobody outside the company can tell that an ad is not meant seriously, so
nothing here says so. It gives three numbers and one score made of them, with
the parts always next to it:

- the median age of the open jobs;
- the share advertised for more than 60 and more than 90 days;
- of the ads taken down, the share whose text came back as a new ad in the same place.

Only sources that date every ad count. Workday says no more than "30+ days
ago", SuccessFactors and HRMOS date only the ads that appear after we first
looked. Taking the dates they do give would leave their fresh ads alone and
make the most stale employer look perfect, so an employer whose jobs are
mostly there gets no number at all.

Personio and Breezy tell a date, but not the right one. On 2026-12-26 the dates
of 80 random old ads were compared with their pages. Of the 45 pages of other
boards that show a date, 44 agreed within a day; of 8 at Personio, 3 did, and
of 6 at Breezy, none. Oracle and BambooHR pages show no date to compare with.
"""
from datetime import datetime, timedelta
from statistics import median
from types import SimpleNamespace

from sqlalchemy import func

from .models import Event

OLD, VERY_OLD = 60, 90          # days; conventions, not findings
FEWEST = 10                     # jobs of known age, or ads taken down, for a number about an employer
FEWEST_IN_CITY = 5
BACK_WITHIN = timedelta(days=90)
LOOK_BACK = timedelta(days=180)
ENOUGH_KNOWN = 0.8              # of the jobs must have a date, or the rest could turn the result round
UNDATED = {"workday", "successfactors", "hrmos", "personio", "breezy"}


def age(e, now):
    """Days since the ad was published, None when its source does not say so for all of its ads."""
    return None if e.event_date is None or e.source_name in UNDATED else max(0, (now - e.event_date).days)


def measure(jobs, now=None):
    """`jobs` is a list of lists: the ads of each job. A job is as old as its oldest ad."""
    now = now or datetime.utcnow()
    days = [max(ages) for ages in ([a for a in (age(e, now) for e in ads) if a is not None] for ads in jobs) if ages]
    return SimpleNamespace(jobs=len(jobs), known=len(days), median=round(median(days)) if days else None,
                           over60=sum(d > OLD for d in days), over90=sum(d > VERY_OLD for d in days))


def enough(m, fewest=FEWEST):
    return m.known >= fewest and m.known >= m.jobs * ENOUGH_KNOWN


def reposts(db, company=None, now=None):
    """
    {company: (ads that came back, ads taken down)} in the last half a year.

    Matched by the text, so a new number or title does not hide it. An ad that
    was up next to the old one is another opening, not a return.
    """
    now = now or datetime.utcnow()
    query = db.query(Event.company, Event.text_hash, Event.country, Event.lat, Event.lon, Event.first_seen_at, Event.closed_at).filter(
        Event.kind == "hiring", Event.confidence != "demo", Event.text_hash.isnot(None), Event.text_hash != "", Event.first_seen_at.isnot(None))
    if company:
        query = query.filter(Event.company == company)

    def key(e):
        return e.company, e.text_hash, e.country, e.lat and round(e.lat, 2), e.lon and round(e.lon, 2)
    down = query.filter(Event.closed_at > now - LOOK_BACK).all()
    began = {}
    for e in query.filter(Event.first_seen_at > now - LOOK_BACK):
        began.setdefault(key(e), []).append(e.first_seen_at)
    out = {}
    for e in down:
        back, all_ = out.get(e.company, (0, 0))
        # One run finds the new ad and then closes the old one: hours before the closing is still "after".
        came = any(e.first_seen_at < first and e.closed_at - timedelta(days=1) <= first <= e.closed_at + BACK_WITHIN for first in began.get(key(e), ()))
        out[e.company] = back + came, all_ + 1
    return out


def score(m, returned=None):
    """
    0 to 100, or None when too little is known. 100: nothing is older than 60 days. 0: everything is older than 90.

    Half of it is the share over 60 days, half the share over 90. When enough
    ads were taken down to tell, the share that came back takes off up to half
    of what is left.
    """
    if not enough(m):
        return None
    fresh = 100 - 50 * m.over60 / m.known - 50 * m.over90 / m.known
    rate = repost_rate(returned)
    return round(fresh * (1 - (rate or 0) / 2))


def repost_rate(returned):
    return returned[0] / returned[1] if returned and returned[1] >= FEWEST else None


def summary(m, returned=None):
    """The numbers as plain data, None where too little is known."""
    told = enough(m)
    rate = repost_rate(returned)
    return {
        "freshness_score": score(m, returned), "median_age_days": m.median if told else None,
        "share_over_60_days": round(m.over60 / m.known, 3) if told else None,
        "share_over_90_days": round(m.over90 / m.known, 3) if told else None,
        "share_of_closed_ads_that_came_back": None if rate is None else round(rate, 3),
        "jobs": m.jobs, "jobs_with_a_known_age": m.known,
    }
