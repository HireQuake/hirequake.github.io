"""
Which ads are one job.

Companies publish a job open in six cities as six ads, and it was counted six
times. Ads of one company are the same job when their titles match, apart from
the place written in them, and they name the same skills. The skills keep
apart different teams that all look for a "Senior Software Engineer".
"""
import hashlib
import re

from sqlalchemy import String, cast, func

from .models import Event
from .places import country_name

_NOISE = re.compile(r"\(\s*(?:[a-z]{1,3}\s*[/|,*]\s*)+[a-z*]{1,7}\s*\)|\b(?:remote|hybrid|on-?site)\b(?: eligible| friendly)?", re.I)
_PARTS = re.compile(r"\s+[-–—|/@]+\s+|\s*[,()\[\]|;:]\s*")


def _words(text):
    return re.findall(r"[^\W_]+(?:[+#]+)?", (text or "").casefold())


def job_key(company, title, skills, *place):
    """`place` is whatever is known about where the ad is: city, region, country code."""
    where = set(_words(" ".join(filter(None, place))))
    for code in place:
        if code and len(code) == 2:
            where.update(_words(country_name(code)))
    parts = [_words(part) for part in _PARTS.split(_NOISE.sub(" ", title or ""))]
    kept = [part for part in parts if part and not set(part) <= where] or parts
    text = "\n".join((company or "", " ".join(word for part in kept for word in part), skills or ""))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def key_of(row):
    return job_key(row.company, row.title, row.skills, row.city, row.region, row.country)


# Rows closed before the column existed have no key: each counts as itself.
JOB = func.coalesce(Event.job_key, cast(Event.id, String))
