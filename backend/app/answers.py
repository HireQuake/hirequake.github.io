"""
Answers for language models: the numbers behind the pages as plain data.

A model that is asked "who is hiring in Munich?" can only retell the news.
These functions count for it. Each answer says when the data was collected and
what is missing from it, because a model repeats a number without the footnote.
app/mcp_server.py offers them to Claude, ChatGPT and other MCP clients.
"""
import re
from collections import Counter
from datetime import datetime, timedelta
from functools import lru_cache
from statistics import median

from sqlalchemy import func

from .geocode import US_STATE_NAMES
from .live import is_live
from .models import Event, IngestionRun
from .offices import offices, points, recent, near, role_counts
from .changes import movements, rows_since, since_when
from .places import country_code, country_name, resolve
from .roles import LEVEL_NAMES, classify
from .routers.growth import growth
from .routers.job_pages import ENOUGH_PAY, board, skill_slug
from .routers.pages import ROLE_PAGES, STATE_NAMES, _notices, _people, _place, company_slugs, site_url
from .standing import measure, reposts, summary

MOST = 50               # rows in one answer
ROLES = {role: name for role, (_, name) in ROLE_PAGES.items()}
_LEGAL = re.compile(r"\b(incorporated|inc|corporation|corp|company|co|llc|l l c|ltd|limited|plc|gmbh|ag|se|sa|ab|nv|bv|lp|llp|holdings?)\b")
COVERAGE = ("Tech jobs only, from employers' own job boards and some public job services. Not every employer is covered: the "
            "career sites of Google, Amazon, Apple and Meta forbid automated reading, so a missing job or company does not mean that nobody is hiring. Almost half of the "
            "jobs are in the US, so compare shares rather than totals between countries. Ads older than six months are left out.")
LAYOFF_COVERAGE = ("Layoffs that name the employer come from official US WARN notices, the notices of Quebec and Eurofound's list of large "
                   "cuts in the EU and Norway. Other countries publish no such lists. They are planned cuts in all lines of work, and small "
                   "ones need not be reported.")


class Unknown(ValueError):
    """Something that was asked for is not here. The text tells the model what to try instead."""


# --- understanding what was asked for ----------------------------------------

def _country(text):
    if not text:
        return None
    code = "GB" if text.strip().upper() == "UK" else country_code(text)
    if not code:
        raise Unknown(f"Unknown country: {text}. Use an English name such as Germany, or a two-letter code such as DE.")
    return code


def _city(text, country=None):
    """(point, name) of a city."""
    if not text:
        return None, None
    place = resolve(text, country)
    if not place or place.precision != "city":
        raise Unknown(f"Unknown city: {text}. Write it in English, add the state or country, as in 'Portland, OR', or use the country instead.")
    return (round(place.lat, 3), round(place.lon, 3), place.country), text.split(",")[0].strip()


def _state(text):
    if not text:
        return None
    code = text.strip().upper() if text.strip().upper() in STATE_NAMES else US_STATE_NAMES.get(text.strip().lower())
    if not code:
        raise Unknown(f"Unknown US state: {text}.")
    return code


@lru_cache(maxsize=100000)
def _plain(name):
    text = re.sub(r"[^\w]+", " ", name.casefold()).strip()
    return re.sub(r"\s+", " ", _LEGAL.sub(" ", text)).strip() or text


@lru_cache(maxsize=100000)
def _employer(name):
    """Notices often name one site: "Amazon SNA3", "Google (MP1)", "Google -1160", "FedEx - Rowland Heights"."""
    short = re.sub(r"\s*\(.*|\s+-\s*\S.*|(\s+(?=\S*[A-Za-z])(?=\S*\d)[A-Z\d]+)+$", "", name)
    return _plain(short) if short else _plain(name)


def _companies(db, b, text):
    """(names that are this company, names that look similar). "Acme Inc." in a notice and "Acme" on a board are one."""
    noticed = {c for (c,) in _notices(db).order_by(None).with_entities(Event.company).distinct()}
    boards = {j.company for j in b.jobs}
    names = boards | noticed
    wanted = _plain(text)
    same = {n for n in names if _plain(n) == wanted or (n in noticed and _employer(n) == wanted)}
    if text in same:    # ATOMS and Atoms are two employers
        same = {n for n in same if n == text or n.casefold() != text.casefold() or n not in boards}
    similar = sorted((n for n in names - same if re.search(rf"\b{re.escape(wanted)}\b", _plain(n))), key=lambda n: (len(n), n))[:8]
    if not same:
        hint = f" Similar names here: {'; '.join(similar)}." if similar else ""
        raise Unknown(f"No company called {text} here.{hint} It may still be hiring: not every employer is covered.")
    return same, similar


# --- wording of the answers ----------------------------------------------------

def _short(text, n=160):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n - 1] + "…"


def _roles(counts):
    return [{"role": role, "name": ROLES.get(role, "Other"), "open_jobs": n,
             "by_level": {("not_named" if x == "mid" else x): levels[x] for x in LEVEL_NAMES if levels[x]}} for role, n, levels in counts]


def _notice(e):
    return {"date": e.event_date.date().isoformat(), "company": _short(e.company), "place": _short(_place(e)),
            "people": e.headcount, "source": e.source_url}


def _cuts(notices, shown=10):
    return {"notices": len(notices), "people": _people(notices),
            "without_a_number": sum(not e.headcount for e in notices), "newest": [_notice(e) for e in notices[:shown]]}


def _top(counter, n, key):
    return [{key: name, "open_jobs": count} for name, count in counter.most_common(n)]


def _pay(jobs):
    pays = [j.pay for j in jobs if j.pay]
    return {"median_usd_per_year": round(median(pays)), "published_salaries": len(pays)} if len(pays) >= ENOUGH_PAY else None


def _answer(db, *, layoffs=False, jobs=True, page=None, **found):
    last = max(filter(None, (db.query(func.max(IngestionRun.finished_at)).filter(IngestionRun.status == "ok").scalar(),
                             db.query(func.max(Event.last_seen_at)).scalar())), default=None)
    notes = [COVERAGE] * jobs + [LAYOFF_COVERAGE] * layoffs
    return {**found, "data_collected": f"{last:%Y-%m-%d %H:%M} UTC" if last else None, "coverage": " ".join(notes),
            **({"page": f"{site_url()}/{page}"} if page else {})}


def _change(then, now, since, **more):
    return {"since": since.date().isoformat(), "open_jobs_then": then, "open_jobs_now": now, "change": now - then, **more}


def _ages(db, names):
    """Of every open job, also those advertised for more than six months, which the other numbers leave out."""
    jobs = {}
    for e in db.query(Event.id, Event.job_key, Event.event_date, Event.source_name).filter(
            Event.kind == "hiring", Event.confidence != "demo", Event.company.in_(names), is_live(db)):
        jobs.setdefault(e.job_key or e.id, []).append(e)
    returned = [n for c in names if (n := reposts(db, c).get(c))]
    return {**summary(measure(list(jobs.values())), tuple(map(sum, zip(*returned))) or None),
            "note": "An old ad is not proof of a fake one, so do not call these ghost jobs. Null: too few jobs, or the job board does not tell their dates. "
                    "freshness_score is 100 when no ad is older than 60 days and 0 when all are older than 90."}


# --- the answers -----------------------------------------------------------------

def company_overview(db, company, limit=15):
    b = board(db)
    names, similar = _companies(db, b, company)
    jobs = [j for j in b.jobs if j.company in names]
    notices = _notices(db).filter(Event.company.in_(names)).all()
    cities, nowhere = offices([j.ads for j in jobs], notices)
    slugs = company_slugs(db)
    main = Counter(j.company for j in jobs).most_common(1)[0][0] if jobs else sorted(names)[0]
    since, moves, flow = since_when(db, main), {}, None
    if since:
        found = movements(rows_since(db.query(Event).filter(Event.company.in_(names)), db, since).all(), since, lambda e: [None, *points(e)])
        moves = {at: (m.then, m.now) for at, m in found.items()}
        flow = found.get(None)
    return _answer(
        db, layoffs=True, page=f"company/{slugs[main]}/" if main in slugs else None, company=main, names_counted=sorted(names)[:20],
        similar_names_not_counted=similar, open_jobs=len(jobs),
        change=_change(*moves.get(None, (0, 0)), since, **({"opened": flow.opened, "closed": flow.closed} if flow else {})) if since else None,
        age_of_the_ads=_ages(db, names), remote_jobs=sum(j.remote for j in jobs),
        roles=_roles(role_counts(j.title for j in jobs)),
        cities=[{"city": _short(o.name or _place(o.ads[0])), "country": country_name(o.at[2]), "open_jobs": o.jobs, "roles": _roles(o.roles[:4]),
                 "people_in_layoff_notices_two_years": _people(o.cuts),
                 **({"change": moves.get(o.at, (0, 0))[1] - moves.get(o.at, (0, 0))[0]} if since else {})} for o in cities[:limit]],
        more_cities=max(0, len(cities) - limit), jobs_without_a_city=nowhere,
        note="A job open in several cities is counted in each city, and once in open_jobs.", layoffs_all_years=_cuts(notices))


def city_overview(db, city, country=None, limit=15):
    b = board(db)
    at, name = _city(city, _country(country))
    jobs = [j for j in b.jobs if at in j.at]
    box = _notices(db).filter(Event.country == at[2], Event.lat.between(at[0] - 0.1, at[0] + 0.1))
    cuts = recent(e for e in box if near(at, e))
    if not jobs and not cuts:
        raise Unknown(f"No open tech jobs or layoff notices in {name}, {country_name(at[2])}. Try the country.")
    by_company = {}
    for j in jobs:
        by_company.setdefault(j.company, []).append(j.title)
    top = sorted(by_company.items(), key=lambda item: (-len(item[1]), item[0]))[:limit]
    slug = b.city_at.get(at)
    return _answer(
        db, layoffs=True, page=f"jobs/tech/{slug}/" if ("tech", slug) in b.pages else None, city=name, country=country_name(at[2]),
        change=_change(m.then, m.now, b.since, opened=m.opened, closed=m.closed, employers_compared=b.followed) if (m := b.moves.get(("where", slug))) else None,
        open_jobs=len(jobs), companies_hiring=len(by_company), us_salaries=_pay(jobs), roles=_roles(role_counts(j.title for j in jobs)),
        top_companies=[{"company": _short(c), "open_jobs": len(titles), "roles": _roles(role_counts(titles)[:3])} for c, titles in top],
        top_skills=_top(Counter(s for j in jobs for s in j.skills), 12, "skill"), layoffs_two_years=_cuts(cuts))


def _chosen(db, b, company=None, city=None, country=None, role=None, level=None, skill=None, remote=None, words=None):
    code = _country(country)
    at, _ = _city(city, code)
    names = _companies(db, b, company)[0] if company else None
    if skill:
        known = {skill_slug(s): s for j in b.jobs for s in j.skills}
        if skill_slug(skill) not in known:
            raise Unknown(f"{skill} is not among the skills counted here. Use words to search the job titles for it.")
        skill = known[skill_slug(skill)]
    wanted = [w for w in re.findall(r"[\w+#.]+", (words or "").casefold())]

    def fits(j):
        return ((not names or j.company in names) and (not role or j.role == role) and (not skill or skill in j.skills)
                and (remote is None or j.remote == remote) and (not level or classify(j.title)[1] == level)
                and (not at or at in j.at) and (at or not code or any(e.country == code for e in j.ads))
                and all(w in (j.title or "").casefold() for w in wanted))
    return [j for j in b.jobs if fits(j)], at, code


def search_jobs(db, limit=20, **wanted):
    b = board(db)
    jobs, at, code = _chosen(db, b, **wanted)

    def row(j):
        ad = next((e for e in j.ads if (at in points(e) if at else e.country == code if code else True)), j.ads[0])
        out = {"title": _short(j.title), "company": _short(j.company), "place": _short(_place(ad)), "posted": j.date.date().isoformat() if j.date else None,
               "url": ad.source_url, "skills": j.skills[:12]}
        if len(j.ads) > 1:
            out["places"] = len(j.ads)
        if j.remote:
            out["remote"] = True
        if ad.salary_min:
            out["salary"] = {"min": ad.salary_min, "max": ad.salary_max, "currency": ad.salary_currency, "per": ad.salary_period}
        return out
    return _answer(db, jobs_found=len(jobs), companies=len({j.company for j in jobs}), shown_newest_first=[row(j) for j in jobs[:limit]],
                   note="Titles are written by the employers. The newest are shown; jobs_found counts all.")


def job_market(db, limit=15, **wanted):
    b = board(db)
    jobs, _, _ = _chosen(db, b, **wanted)
    week = datetime.utcnow() - timedelta(days=7)
    places = Counter(w for j in jobs for w in j.wheres)
    where = {city: [{"place": b.wheres[w].name, "country": country_name(b.wheres[w].country), "open_jobs": n}
                    for w, n in places.most_common() if b.wheres[w].city == city][:limit] for city in (True, False)}
    return _answer(
        db, page="market/", open_jobs=len(jobs), posted_in_the_last_7_days=sum(j.date is not None and j.date >= week for j in jobs),
        remote_jobs=sum(j.remote for j in jobs), us_salaries=_pay(jobs), roles=_roles(role_counts(j.title for j in jobs)),
        top_companies=_top(Counter(j.company for j in jobs), limit, "company"),
        top_skills=_top(Counter(s for j in jobs for s in j.skills), limit, "skill"), countries=where[False], cities=where[True])


def hiring_change(db, period="month", country=None, limit=15):
    code = _country(country)
    found = growth(db, 7 if period == "week" else 30)
    if not found["since"]:
        raise Unknown("Not known yet: a change is counted only after a week of unbroken collection"
                      + (f", which will be on {found['ready_from']}." if found["ready_from"] else "."))
    whole = next((c for c in found["countries"] if c["country"] == code), None) if code else found["all"]
    if code and not whole:
        raise Unknown(f"Too few jobs in {country_name(code)} to tell a change.")
    plain = lambda r: {k: v for k, v in r.items() if k not in ("lat", "lon", "page")}  # noqa: E731
    cities = [plain(c) for c in found["cities"] if not code or c["country"] == code]
    moved = sorted(cities, key=lambda c: -c["net"])
    more = {"countries": [plain(c) for c in found["countries"][:limit]], "roles": found["roles"], "companies_growing": [plain(c) for c in found["growing"][:limit]],
            "companies_shrinking": [plain(c) for c in found["shrinking"][:limit]], "layoffs_in_that_time": found["layoffs"]} if not code else {}
    return _answer(db, layoffs=True, page="market/", since=found["since"], employers_compared=found["employers"], total=plain(whole), **more,
                   cities_growing=[c for c in moved if c["net"] > 0][:limit], cities_shrinking=[c for c in moved[::-1] if c["net"] < 0][:limit],
                   note="net = opened - closed, only at employers followed for the whole time. A closed job was filled, cancelled or moved. "
                        "People in layoff notices are not part of net.")


def search_layoffs(db, company=None, city=None, country=None, state=None, days=365, limit=20):
    code, region = _country(country), _state(state)
    if region:
        code = "US"
    at, _ = _city(city, code)
    query = _notices(db).filter(Event.event_date >= datetime.utcnow() - timedelta(days=days))
    if company:
        query = query.filter(Event.company.in_(_companies(db, board(db), company)[0]))
    if code:
        query = query.filter(Event.country == code)
    if region:
        query = query.filter(Event.region == region)
    if at:
        query = query.filter(Event.lat.between(at[0] - 0.1, at[0] + 0.1))
    notices = [e for e in query if not at or near(at, e)]
    people = Counter()
    for e in notices:
        people[e.company] += e.headcount or 0
    return _answer(db, jobs=False, layoffs=True, page="layoffs/", days=days, **_cuts(notices, limit),
                   largest=[{"company": _short(c), "people": n} for c, n in people.most_common(10) if n])
