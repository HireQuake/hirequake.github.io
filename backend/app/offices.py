"""
Which jobs are open in which city, and who was let go there.

Boards write one city in many ways ("US, CA, Santa Clara", "Santa Clara,
California"), so a city is the point it was placed at, not its text. Layoff
notices use a list with every town, whose points differ a little from those of
the jobs: a notice belongs to a city when it is within NEAR_KM of it.
"""
import math
import re
from collections import Counter
from datetime import datetime, timedelta
from functools import lru_cache
from types import SimpleNamespace

from .places import country_name, resolve
from .roles import classify

NEAR_KM = 8
CUTS_DAYS = 730         # layoffs shown next to the jobs of a city
_SEVERAL = re.compile(r"\s*[;|•]\s*|\s+or\s+")


@lru_cache(maxsize=50000)
def _others(text):
    """Points of the cities in "Denver, CO; Long Beach, CA". The ad itself stands at the first one."""
    found = [resolve(piece) for piece in _SEVERAL.split(text) if piece]
    return tuple((round(p.lat, 3), round(p.lon, 3), p.country) for p in found if p and p.precision == "city")


def points(e):
    """The cities of one ad as (lat, lon, country); none when only a country or a state is known."""
    if e.location_precision != "city" or e.lat is None:
        return []
    own = (round(e.lat, 3), round(e.lon, 3), e.country)
    if not e.city or not _SEVERAL.search(e.city):
        return [own]
    return list(dict.fromkeys((own, *_others(e.city))))


def city_name(ads, at):
    """What most ads call the city, as long as it is the name of that very point."""
    votes, country = Counter(), re.escape(country_name(at[2]) or "-")
    for e in ads:
        for part in re.split(r"\s*[,;|()/•]\s*|\s+[-–—]\s+|\s+or\s+", e.city or ""):
            if part and not re.search(r"\d", part):
                # "Israel Tel Aviv" and "Fort Meade MD US" are written without punctuation.
                part = re.sub(r"\s+[A-Z]{2}\s+(US|USA|United States( of America)?)$", "", part.strip())
                votes[re.sub(rf"^{country}\s+(?=\S)|(?<=\S)\s+{country}$", "", part)] += 1
    votes = Counter({name: n for name, n in votes.items() if len(name) > 2})      # "DC", "SF"
    for name, _ in votes.most_common(8):
        place = resolve(name, at[2])
        if place and place.precision == "city" and (round(place.lat, 3), round(place.lon, 3)) == at[:2]:
            return name if name != name.lower() and name != name.upper() else name.title()
    return None


def state_of(ads, at):
    """The state of a US city, from an ad that stands there: another may name it second, after a city elsewhere."""
    return next((e.region for e in ads if e.region and points(e)[0] == at), None) if at[2] == "US" else None


def near(at, e):
    """Is this notice from the city at that point?"""
    if e.location_precision != "city" or e.lat is None or e.country != at[2]:
        return False
    north, east = (e.lat - at[0]) * 111.2, (e.lon - at[1]) * 111.2 * math.cos(math.radians(at[0]))
    return math.hypot(north, east) <= NEAR_KM


def recent(notices, now=None):
    since = (now or datetime.utcnow()) - timedelta(days=CUTS_DAYS)
    return [e for e in notices if e.event_date and e.event_date >= since]


def role_counts(titles):
    """[(role, jobs, {level: jobs})], the most wanted first."""
    roles = {}
    for title in titles:
        role, level = classify(title)
        roles.setdefault(role, Counter())[level] += 1
    return sorted(((role, sum(levels.values()), levels) for role, levels in roles.items()), key=lambda r: (r[0] == "other", -r[1]))


def offices(jobs, notices):
    """
    The cities where a company has open jobs, largest first, and the number of
    jobs without a city. `jobs` is a list of lists: the ads of each job.
    """
    cities, nowhere = {}, 0
    for ads in jobs:
        here = {}
        for e in ads:
            for at in points(e):
                here.setdefault(at, e)
        nowhere += not here
        for at, e in here.items():
            cities.setdefault(at, []).append(e)
    cuts = recent(notices)
    out = [SimpleNamespace(at=at, ads=ads, jobs=len(ads), name=city_name(ads, at), roles=role_counts(e.title for e in ads),
                           cuts=[n for n in cuts if near(at, n)]) for at, ads in cities.items()]
    return sorted(out, key=lambda o: (-o.jobs, o.at)), nowhere
