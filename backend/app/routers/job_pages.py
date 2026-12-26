"""
Pages that answer a search: "Remote Python jobs in Germany", "Go jobs in
Berlin". The map is one JavaScript page and cannot be found that way.

/jobs/{what}/ and /jobs/{what}/{where}/, each with an Atom feed. `what` is a
skill, a role or all tech jobs, alone or remote; `where` a country or a city.
A page exists only with MIN_JOBS openings: a page with two jobs helps nobody,
and thousands of them would look like spam.

/market/ sums the same jobs up. Everything is worked out from one pass over
the open jobs, see `Board`.
"""
import re
import threading
import time
import unicodedata
import weakref
from collections import Counter
from datetime import datetime, timedelta
from statistics import median
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..changes import companies_followed, movements, ready_from, rows_since, signed, since_when
from ..database import get_db
from ..live import OLD_DAYS, is_live
from ..models import Event, SkillWeek
from ..offices import CUTS_DAYS, city_name, near, points, recent, role_counts
from ..pagetext import city, country, num, russian, t
from ..places import country_name
from ..roles import LEVEL_NAMES, classify
from ..standing import FEWEST, UNDATED, measure
from .pages import FEED_ITEMS, LEVEL_TEXT, ROLE_PAGES, _notice_table, _people, _roles_cell, _table, _day, _feed, _link, _notices, _page, _place, _places, _t, company_slugs, russian_paths

router = APIRouter(include_in_schema=False)

MIN_JOBS = 10
MIN_IN_CITY = 15        # for one skill or role in one city
LISTED = 60
ENOUGH_PAY = 20         # published salaries for a median, as in the statistics panel
CACHE_SECONDS = 1800
SUMMED = 25             # companies in the summary of a place
CUTS_SHOWN = 30

COLUMNS = [getattr(Event, name) for name in (
    "id", "job_key", "kind", "company", "title", "headcount", "city", "region", "country", "lat", "lon", "location_precision", "event_date",
    "source_url", "dedupe_key", "first_seen_at", "closed_at", "workplace", "salary_min", "salary_max", "salary_currency", "salary_period", "skills")]


def skill_slug(skill):
    text = skill.lower().replace("c++", "cpp").replace("c#", "csharp").replace(".net", "dotnet")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def place_slug(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def yearly_usd(job):
    """The middle of a published US yearly salary, or None."""
    if job.salary_currency == "USD" and job.salary_period == "year" and job.salary_min:
        return (job.salary_min + (job.salary_max or job.salary_min)) / 2
    return None


class Board:
    """The open jobs sorted into pages: `pages[(what, where)]` is a list of jobs, newest first."""

    def __init__(self, db):
        since = datetime.utcnow() - timedelta(days=OLD_DAYS)
        rows = db.query(*COLUMNS).filter(Event.kind == "hiring", Event.confidence != "demo", is_live(db), or_(
            Event.event_date.is_(None), Event.event_date.between(since, datetime.utcnow() + timedelta(days=1)))).all()
        rows.sort(key=lambda e: (e.event_date or datetime.min, e.id), reverse=True)     # some sources tell no date
        jobs = {}
        for e in rows:
            jobs.setdefault(e.job_key or e.id, []).append(e)
        self.jobs = [self._job(ads) for ads in jobs.values()]
        self.whats = {"tech": ("Tech", {}), "remote": ("Remote tech", {"work": "remote"})}
        self.wheres = {}
        self.city_at = {}       # point -> address of the city
        self._name_places(rows)
        found = {}
        for job in self.jobs:
            for what in self._whats(job):
                for where in ("", *job.wheres):
                    found.setdefault((what, where), []).append(job)
        self.since, self.followed, self.moves = self._moves(db)
        self.pages = {}
        for (what, where), list_ in found.items():
            city = where and self.wheres[where].city
            if len(list_) >= (MIN_IN_CITY if city and what not in ("tech", "remote") else MIN_JOBS):
                self.pages[what, where] = list_

    def _moves(self, db):
        """What was open then and now at the employers followed since then: {group: its movement}, see changes.py."""
        since = since_when(db)
        if not since:
            return None, 0, {}
        known = companies_followed(db, since)
        country_at = {p.country: slug for slug, p in self.wheres.items() if not p.city}

        def groups(e):
            yield "all"
            yield "role", classify(e.title)[0]
            yield "where", country_at.get(e.country)
            for at in points(e):
                yield "where", self.city_at.get(at)
        rows = [e for e in rows_since(db.query(*COLUMNS), db, since) if e.company in known]
        return since, len({e.company for e in rows}), movements(rows, since, groups)

    @staticmethod
    def _job(ads):
        first = ads[0]
        return SimpleNamespace(
            ads=ads, company=first.company, title=first.title, date=first.event_date, role=classify(first.title)[0],
            remote=any(e.workplace == "remote" for e in ads), skills=first.skills.split("|") if first.skills else [],
            read=first.skills is not None, wheres=[], at={at for e in ads for at in points(e)}, pay=next((p for p in map(yearly_usd, ads) if p), None))

    def _name_places(self, rows):
        found = {}
        for e in rows:
            for at in points(e):
                found.setdefault(at, []).append(e)
        countries = {e.country for e in rows if e.country}
        by_country = {}
        for code in sorted(countries):
            slug = place_slug(country_name(code)) or code.lower()
            self.wheres[slug] = SimpleNamespace(name=_in_text(country_name(code)), city=False, country=code, at=None)
            by_country[code] = slug
        for at, ads in sorted(found.items(), key=lambda item: -len(item[1])):
            if len(ads) < MIN_JOBS or not (name := city_name(ads, at)):
                continue
            region = next((e.region for e in ads if points(e)[0] == at), None)
            area = region if at[2] in ("US", "CA") and region else country_name(at[2])
            if name == country_name(at[2]):    # Singapore has a page as a country
                continue
            slug = place_slug(name)
            if slug in self.wheres:     # the largest Cambridge is /cambridge/, the next /cambridge-ma/
                slug = place_slug(f"{name} {area}")
            if not slug or slug in self.wheres:
                continue
            self.wheres[slug] = SimpleNamespace(name=name, city=True, country=at[2], at=at[:2])
            self.city_at[at] = slug
        for job in self.jobs:
            places = {by_country.get(e.country) for e in job.ads}
            places |= {self.city_at.get(at) for at in job.at}
            job.wheres = [p for p in places if p]

    def _whats(self, job):
        subjects = [(skill_slug(s), s, {"skill": s}) for s in job.skills]
        if job.role in ROLE_PAGES:
            slug, name = ROLE_PAGES[job.role]
            subjects.append((slug, name, {"role": job.role}))
        yield "tech"
        if job.remote:
            yield "remote"
        for slug, name, query in subjects:
            if slug not in self.whats:
                self.whats[slug] = (name, query)
                self.whats[f"remote-{slug}"] = (f"Remote {name}", {**query, "work": "remote"})
            yield slug
            if job.remote:
                yield f"remote-{slug}"

    def subject(self, what):
        """The name of a skill or a kind of work, with "Remote" before it."""
        name, query = self.whats[what]
        if not russian():
            return name
        inside = "IT" if "skill" not in query and "role" not in query else query.get("skill") or t(ROLE_PAGES[query["role"]][1])
        return f"{inside}, удалённо" if query.get("work") else inside

    def place(self, where):
        place = self.wheres[where]
        return place.name if not russian() else city(place.name) if place.city else country(place.country)

    def heading(self, what, where):
        if not russian():
            return f"{self.whats[what][0]} jobs" + (f" in {self.wheres[where].name}" if where else "")
        # Without cases: "Вакансии Go: Берлин" and not "в Берлине".
        query = self.whats[what][1]
        kind = "Удалённые" if query.get("work") else ""
        if "skill" in query:
            text = f"{kind} вакансии {query['skill']}"
        elif "role" in query:
            name = t(ROLE_PAGES[query["role"]][1])
            return f"{kind} вакансии: ".strip().capitalize() + " " + (name if name[:2].isupper() else name[0].lower() + name[1:]) + (f", {self.place(where)}" if where else "")
        else:
            text = f"{kind} IT-вакансии"
        text = text.strip()
        return text[0].upper() + text[1:] + (f": {self.place(where)}" if where else "")

    def path(self, what, where):
        return f"jobs/{what}/{where}/" if where else f"jobs/{what}/"

    def map_query(self, what, where):
        query = {"layoffs": "0", **self.whats[what][1]}
        if where:
            place = self.wheres[where]
            query |= {"lat": place.at[0], "lon": place.at[1], "z": 8.5} if place.city else {"country": place.country}
        from urllib.parse import urlencode
        return urlencode(query)


def _in_text(name):
    """"jobs in the United States", but "jobs in Germany"."""
    return f"the {name}" if re.match(r"(United|Czech Rep|Dominican Rep|Philippines|Bahamas|Isle|Cayman)", name) else name.replace("The ", "the ")


_boards = weakref.WeakKeyDictionary()       # engine -> (time, Board)


_building = threading.Lock()


def prepare(engine):
    """Build the board, or build it again, unless that is being done already."""
    if _building.acquire(blocking=False):
        try:
            with Session(engine) as db:
                _boards[engine] = (time.monotonic(), Board(db))
        finally:
            _building.release()


def board(db):
    """The board. An old one is replaced in the background: a visitor gets it at once instead of waiting 20 seconds."""
    engine = db.get_bind()
    known = _boards.get(engine)
    if not known:
        with _building:     # whoever comes while it is built waits for that one
            known = _boards.get(engine)
            if not known:
                known = _boards[engine] = (time.monotonic(), Board(db))
    elif time.monotonic() - known[0] > CACHE_SECONDS and not _building.locked():
        threading.Thread(target=prepare, args=(engine,), daemon=True).start()
    return known[1]


def known_board(db):
    """The board if it is there already. A company page only wants its links, and building it takes 20 seconds."""
    return _boards.get(db.get_bind(), (0, None))[1]


def job_paths(db):
    """Every page here and every feed, for the sitemap and the static export."""
    b = board(db)
    pages = [b.path(*key) for key in sorted(b.pages)]
    return ["jobs/", "market/", *pages], [f"{p}feed.xml" for p in pages]


def _tags(b, keys, root, label=None):
    items = "".join(f'<li><a href="{root}{b.path(*k)}">{_t((label or b.heading)(*k))} {num(len(b.pages[k]))}</a></li>' for k in keys)
    return f'<ul class="tags">{items}</ul>' if items else ""


def _largest(b, wanted, n):
    return sorted((k for k in b.pages if wanted(*k)), key=lambda k: (-len(b.pages[k]), k))[:n]


@router.get("/api/search-pages")
def search_pages(db: Session = Depends(get_db)):
    """{"skill|role|remote|country": address}, so that the map can link its filters to their page. See pageKey in dataset.js.
    "ru:" before the key gives the page in Russian, where there is one."""
    b = board(db)
    russian = russian_paths(db)
    out = {}
    for what, where in b.pages:
        if what == "tech" and not where or where and b.wheres[where].city:
            continue
        query = b.whats[what][1]
        key = [query.get("skill"), query.get("role"), query.get("work"), where and b.wheres[where].country]
        key, path = "|".join(v or "" for v in key), b.path(what, where)
        out[key] = path
        if path in russian:
            out[f"ru:{key}"] = f"ru/{path}"
    return out


@router.get("/jobs/")
def jobs_index(db: Session = Depends(get_db)):
    b = board(db)
    plain = lambda what: not what.startswith("remote")  # noqa: E731
    roles = {slug for slug, _ in ROLE_PAGES.values()}
    body = f"""<h1>{t("Tech jobs by skill and place")}</h1>
<p class="lead">{t("{n} open tech jobs from the employers' own job boards. Ads older than six months are left out.", n=num(len(b.jobs)))}</p>
<p><a class="btn" href="../">{t("Open the map")}</a><a class="btn" href="../market/">{t("The market in numbers")}</a></p>
<h2>{t("Skills")}</h2>{_tags(b, _largest(b, lambda w, p: not p and plain(w) and w != "tech" and w not in roles, 80), "../", lambda w, p: b.subject(w))}
<h2>{t("Kinds of work")}</h2>{_tags(b, _largest(b, lambda w, p: not p and w in roles, 20), "../", lambda w, p: b.subject(w))}
<h2>{t("Remote")}</h2>{_tags(b, _largest(b, lambda w, p: not p and not plain(w), 30), "../", lambda w, p: b.subject(w))}
<h2>{t("Countries")}</h2>{_tags(b, _largest(b, lambda w, p: w == "tech" and p and not b.wheres[p].city, 90), "../", lambda w, p: b.place(p))}
<h2>{t("Cities")}</h2>{_tags(b, _largest(b, lambda w, p: w == "tech" and p and b.wheres[p].city, 120), "../", lambda w, p: b.place(p))}"""
    return _page(t("Tech jobs by skill, country and city"), t("{n} open tech jobs by skill, country and city, straight from company job boards.", n=num(len(b.jobs))),
                 "jobs/", body, paths=russian_paths(db))


def _jobs_or_404(b, what, where):
    if (what, where) not in b.pages:
        raise HTTPException(404, "No page for these jobs")
    return b.pages[what, where]


def _here(job, b, where):
    """The ads of the job in this place, or all: Berlin first on a page about Berlin."""
    if not where:
        return job.ads
    place = b.wheres[where]
    fits = [e for e in job.ads if ((*place.at, place.country) in points(e) if place.city else e.country == place.country)]
    return fits or job.ads


def _summary(db, b, where, jobs, root):
    """Who hires here, for what, and who was let go: the page for all tech jobs of a place starts with it."""
    pages, by_company = company_slugs(db), {}
    for j in jobs:
        by_company.setdefault(j.company, []).append(j.title)
    top = sorted(by_company.items(), key=lambda item: (-len(item[1]), item[0]))[:SUMMED]
    rows = [[f'<a href="{root}company/{pages[c]}/">{_t(c)}</a>' if c in pages else _t(c), num(len(titles)), _roles_cell(role_counts(titles))]
            for c, titles in top]
    out = f"<h2>{t('Who is hiring, and for what')}</h2>{_table([t('Company'), t('Open jobs'), t('Looking for')], rows, text=(2,))}"
    roles = [[_t(t(ROLE_PAGES[r][1] if r in ROLE_PAGES else "Other")), num(n), *(num(levels[x]) if levels[x] else "" for x in LEVEL_NAMES)]
             for r, n, levels in role_counts(j.title for j in jobs)]
    out += f"<h2>{t('Kinds of work')}</h2>" + _table([t("Work"), t("Open jobs"), *(t(LEVEL_TEXT[x]).capitalize() for x in LEVEL_NAMES)], roles)
    place = b.wheres[where]
    if not place.city:
        return out, None
    at = (*place.at, place.country)
    box = _notices(db).filter(Event.country == place.country, Event.lat.between(at[0] - 0.1, at[0] + 0.1),
                              Event.event_date >= datetime.utcnow() - timedelta(days=CUTS_DAYS))
    cuts = recent(e for e in box if near(at, e))
    if cuts:
        shown = (t("Newest {n} of {all} notices of the last two years, all lines of work.", n=CUTS_SHOWN, all=num(len(cuts))) if len(cuts) > CUTS_SHOWN
                 else t("Notices of the last two years, all lines of work: {n}.", n=num(len(cuts))))
        out += f'<h2>{t("Layoffs in this city")}</h2><p class="dim">{shown}</p>' + _notice_table(cuts[:CUTS_SHOWN], pages, root)
    return out, cuts


def _jobs_page(db, what, where):
    b = board(db)
    jobs = _jobs_or_404(b, what, where)
    path = b.path(what, where)
    root = "../" * path.count("/")
    heading = b.heading(what, where)
    week = datetime.utcnow() - timedelta(days=7)
    fresh = sum(j.date is not None and j.date >= week for j in jobs)
    companies = Counter(j.company for j in jobs)
    pays = [j.pay for j in jobs if j.pay]
    facts = [(num(len(jobs)), t("open jobs"), "green"), (num(len(companies)), t("company" if len(companies) == 1 else "companies"), "green"),
             (num(fresh), t("posted in the last 7 days"), "green")]
    if what == "tech" and b.since and ("where", where) in b.moves:
        m = b.moves["where", where]
        facts.append((signed(m.now - m.then), t("jobs since {day}, at the {n} companies followed all that time: {opened} opened, {closed} taken down",
                                                day=_day(b.since), n=num(b.followed), opened=num(m.opened), closed=num(m.closed)), "red" if m.now < m.then else "green"))
    if len(pays) >= ENOUGH_PAY:
        facts.append((f"${median(pays) / 1000:,.0f}K", t("median of {n} published US salaries", n=num(len(pays))), "green"))
    summary, cuts = _summary(db, b, where, jobs, root) if what == "tech" and where else ("", None)
    if cuts:
        facts.append((num(_people(cuts)), t("people in layoff notices, two years"), "red"))
    pages = company_slugs(db)
    rows = []
    for j in jobs[:LISTED]:
        slug = pages.get(j.company)
        ads = _here(j, b, where)
        name = f'<a href="{root}company/{slug}/">{_t(j.company)}</a>' if slug else _t(j.company)
        rows.append(f'<tr><td class="d">{_day(j.date)}</td><td>{_link(ads[0].source_url, j.title or t("Open job"))}<br>'
                    f'<span class="dim">{name} · {_t(_places(ads))}</span></td></tr>')
    own = b.whats[what][1].get("skill")
    together = Counter(s for j in jobs for s in j.skills if s != own)
    remote = what.startswith("remote")
    base = what.removeprefix("remote-") if what != "remote" else "tech"
    other = base if remote else ("remote" if base == "tech" else f"remote-{base}")
    related = [k for k in [(other, where), (what, ""), ("remote" if remote else "tech", where)] if k in b.pages and k != (what, where)]
    nearby = _largest(b, lambda w, p: w == what and p and p != where and (not where or b.wheres[p].country == b.wheres[where].country
                                                                          or not b.wheres[p].city), 24)
    listed = f' <span class="dim">{t("(newest {n} of {all})", n=LISTED, all=num(len(jobs)))}</span>' if len(jobs) > LISTED else ""
    skills = "".join(f"<li><a href=\"{root}{b.path(skill_slug(s), where)}\">{_t(s)} {num(n)}</a></li>" if (skill_slug(s), where) in b.pages
                     else "" for s, n in together.most_common(18))
    who = "".join(f'<li><a href="{root}company/{pages[c]}/">{_t(c)} {num(n)}</a></li>' for c, n in companies.most_common(18) if c in pages)
    body = f"""<h1>{_t(heading)}</h1>
<p class="lead">{t("From the employers' own job boards, newest first. Ads older than six months are left out.")}</p>
<div class="facts">{"".join(f'<div class="fact {color}"><b>{n}</b>{_t(text)}</div>' for n, text, color in facts)}</div>
<p><a class="btn" href="{root}?{_t(b.map_query(what, where))}">{t("See them on the map")}</a><a class="btn" href="feed.xml">{t("New ones by RSS")}</a></p>
{summary}
<h2>{t("Open jobs")}{listed}</h2><div class="scroll"><table><tbody>{"".join(rows)}</tbody></table></div>
{f'<h2>{t("Who is hiring")}</h2><ul class="tags">{who}</ul>' if who and not summary else ""}
{f'<h2>{t("Skills named with it" if own else "Skills named in these jobs")}</h2><ul class="tags">{skills}</ul>' if skills else ""}
<h2>{t("More")}</h2>{_tags(b, list(dict.fromkeys(related + nearby)), root)}
<p><a href="{root}jobs/">{t("All skills and places")}</a></p>"""
    top = ", ".join(c for c, _ in companies.most_common(3))
    return _page(heading, t("{heading}: {n} open, {fresh} posted in the last 7 days. Hiring: {top}.", heading=heading, n=num(len(jobs)), fresh=num(fresh), top=top),
                 path, body, "feed.xml", russian_paths(db))


def _jobs_feed(db, what, where):
    b = board(db)
    jobs = _jobs_or_404(b, what, where)
    path = b.path(what, where)
    # One entry per job, not one per city.
    return _feed(b.heading(what, where), f"{path}feed.xml", [_here(j, b, where)[0] for j in jobs[:FEED_ITEMS]], path)


@router.get("/jobs/{what}/")
def jobs_page(what: str, db: Session = Depends(get_db)):
    return _jobs_page(db, what, "")


@router.get("/jobs/{what}/feed.xml")
def jobs_feed(what: str, db: Session = Depends(get_db)):
    return _jobs_feed(db, what, "")


@router.get("/jobs/{what}/{where}/")
def jobs_page_in(what: str, where: str, db: Session = Depends(get_db)):
    return _jobs_page(db, what, where)


@router.get("/jobs/{what}/{where}/feed.xml")
def jobs_feed_in(what: str, where: str, db: Session = Depends(get_db)):
    return _jobs_feed(db, what, where)


# --- the market in numbers ---------------------------------------------------

ENOUGH_WEEKS = 4        # of history before a change is called one


def _monday(day):
    return (day - timedelta(days=day.weekday())).date()


def remember_skills(db, now=None):
    """
    This week's number of open jobs per skill. Nothing else keeps it: which
    skills grow cannot be worked out afterwards. A later run of the same week
    replaces the numbers. The empty name is the number of jobs whose text was
    read, because shares can be compared while the list of companies grows and
    counts cannot.
    """
    week = _monday(now or datetime.utcnow())
    jobs = [j for j in Board(db).jobs if j.read]
    if not jobs:
        return 0
    counts = Counter(s for j in jobs for s in j.skills)
    counts[""] = len(jobs)
    db.query(SkillWeek).filter(SkillWeek.week == week).delete()
    db.add_all(SkillWeek(week=week, skill=s, jobs=n) for s, n in counts.items())
    db.commit()
    return len(counts)


def _skill_changes(db):
    """{skill: change of its share in percentage points}, and since when; empty before ENOUGH_WEEKS."""
    weeks = [w for (w,) in db.query(SkillWeek.week).distinct().order_by(SkillWeek.week)]
    if not weeks or (weeks[-1] - weeks[0]).days < 7 * ENOUGH_WEEKS:
        return {}, None
    first = max((w for w in weeks if (weeks[-1] - w).days >= 7 * ENOUGH_WEEKS), default=weeks[0])
    share = []
    for week in (first, weeks[-1]):
        counts = dict(db.query(SkillWeek.skill, SkillWeek.jobs).filter(SkillWeek.week == week).all())
        total = counts.pop("", 0) or 1
        share.append({s: n / total * 100 for s, n in counts.items()})
    return {s: v - share[0].get(s, 0) for s, v in share[1].items()}, first


@router.get("/market/")
def market(db: Session = Depends(get_db)):
    b = board(db)
    read = [j for j in b.jobs if j.read]
    counts = Counter(s for j in read for s in j.skills)
    changes, since = _skill_changes(db)
    pay, role_pay, role_jobs = {}, {}, Counter()
    for j in b.jobs:
        role_jobs[j.role] += 1
        if j.pay:
            role_pay.setdefault(j.role, []).append(j.pay)
            for s in j.skills:
                pay.setdefault(s, []).append(j.pay)

    def money(values):
        return f"${median(values) / 1000:,.0f}K" if values and len(values) >= ENOUGH_PAY else "—"

    roles_at = {slug for slug, _ in ROLE_PAGES.values()}

    def subject(slug, name):
        return f'<a href="../jobs/{slug}/">{_t(t(name) if slug in roles_at else name)}</a>' if (slug, "") in b.pages else _t(t(name) if slug in roles_at else name)

    skills = [[subject(skill_slug(s), s), num(n), f"{n / len(read) * 100:.1f}%", money(pay.get(s))]
              + ([f"{changes.get(s, 0):+.1f}"] if since else []) for s, n in counts.most_common(40)]
    head = [t("Skill"), t("Open jobs"), t("Share of jobs"), t("Median US salary")] + ([t("Share since {day}, points", day=since)] if since else [])
    best = sorted(((median(v), s, len(v)) for s, v in pay.items() if len(v) >= 100), reverse=True)[:15]
    roles = [[subject(*ROLE_PAGES[r]), num(n), money(role_pay.get(r))] for r, n in role_jobs.most_common() if r in ROLE_PAGES]
    where = Counter(w for j in b.jobs for w in j.wheres if not b.wheres[w].city)
    remote = Counter(w for j in b.jobs if j.remote for w in j.wheres if not b.wheres[w].city)
    stated = Counter(w for j in b.jobs if any(e.workplace for e in j.ads) for w in j.wheres if not b.wheres[w].city)

    def spot(w):
        return f'<a href="../jobs/tech/{w}/">{_t(b.place(w))}</a>' if ("tech", w) in b.pages else _t(b.place(w))
    countries = [[spot(w), num(n), f"{remote[w] / stated[w] * 100:.0f}%" if stated[w] >= 50 else "—"] for w, n in where.most_common(20)]
    hiring = Counter(j.company for j in b.jobs)
    cuts = _notices(db).order_by(None).filter(Event.event_date >= datetime.utcnow() - timedelta(days=OLD_DAYS)).with_entities(
        Event.company, func.count(Event.id), func.sum(Event.headcount), func.max(Event.event_date)).group_by(Event.company)
    pages = company_slugs(db)
    both = [[f'<a href="../company/{pages[c]}/">{_t(c)}</a>' if c in pages else _t(c), num(hiring[c]), num(n),
             num(people) if people else t("not stated"), _day(last)] for c, n, people, last in cuts if hiring[c]]
    both.sort(key=lambda r: r[-1], reverse=True)
    growth = "" if since else f'<p class="dim">{t("Which skills grow will be shown once {n} weeks of numbers are collected.", n=ENOUGH_WEEKS)}</p>'
    unread = (f'<p class="dim">{t("Shares are of the {n} jobs whose text can be read. Workday boards give only the title.", n=num(len(read)))}</p>'
              if len(read) < len(b.jobs) else "")
    title = t("The tech job market in numbers")
    body = f"""<h1>{title}</h1>
<p class="lead">{t("{n} open jobs at {companies} companies, from their own job boards and Sweden's public job service. Companies with other kinds of job sites are missing and US employers are over-represented, so compare the shares, not the totals.", n=num(len(b.jobs)), companies=num(len(hiring)))}</p>
{_changed(db, b, subject, spot)}
<h2>{t("Skills named in the ads")}</h2>{growth}{unread}{_table(head, skills)}
<h2>{t("Best paid skills")}</h2><p class="dim">{t("Median of published US yearly salaries, skills with 100 or more of them. A skill does not cause the salary: some are simply named in senior jobs.")}</p>
{_table([t("Skill"), t("Median"), t("Salaries")], [[subject(skill_slug(s), s), f"${m / 1000:,.0f}K", num(n)] for m, s, n in best])}
<h2>{t("Kinds of work")}</h2>{_table([t("Work"), t("Open jobs"), t("Median US salary")], roles)}
{_ages(db, subject)}{_juniors(b, subject)}
<h2>{t("Countries")}</h2><p class="dim">{t("Remote: the share among jobs that state where the work is done.")}</p>{_table([t("Country"), t("Open jobs"), t("Remote")], countries)}
{f"<h2>{t('Hiring and cutting at once')}</h2><p class='dim'>{t('Companies with open tech jobs and a layoff notice in the last six months. Matched by name.')}</p>"
 + _table([t("Company"), t("Open jobs"), t("Notices"), t("People"), t("Last notice")], both[:40]) if both else ""}"""
    return _page(title, t("{n} open tech jobs by skill, country and city, straight from company job boards.", n=num(len(b.jobs))), "market/", body, paths=russian_paths(db))


def _ages(db, subject):
    """How long the open jobs have been advertised, by kind of work."""
    jobs = {}
    for e in db.query(Event.id, Event.job_key, Event.title, Event.event_date, Event.source_name).filter(
            Event.kind == "hiring", Event.confidence != "demo", Event.event_date.isnot(None), Event.source_name.notin_(UNDATED), is_live(db)):
        jobs.setdefault(e.job_key or e.id, []).append(e)
    of_role = {}
    for ads in jobs.values():
        of_role.setdefault(classify(ads[0].title)[0], []).append(ads)
    rows = []
    for role, name in [("", t("All jobs")), *((r, subject(*ROLE_PAGES[r])) for r in ROLE_PAGES)]:
        m = measure(list(jobs.values()) if not role else of_role.get(role, []))
        if m.known >= FEWEST:
            rows.append([name, num(m.known), num(m.median), f"{m.over60 / m.known * 100:.0f}%", f"{m.over90 / m.known * 100:.0f}%"])
    if not rows:
        return ""
    rows[1:] = sorted(rows[1:], key=lambda r: -int(r[3][:-1]))
    note = t("Open jobs whose job board tells when they were published. An old ad is not proof of a fake one.")
    return (f'<h2>{t("How long jobs have been open")}</h2><p class="dim">{note} <a href="../methods/">{t("How this is counted")}</a></p>'
            + _table([t("Work"), t("Jobs with a date"), t("Median age, days"), t("Over 60 days"), t("Over 90 days")], rows))


def _juniors(b, subject):
    """The share of jobs for beginners, by kind of work."""
    levels = {}
    for j in b.jobs:
        levels.setdefault(j.role, Counter())[classify(j.title)[1]] += 1
    rows = []
    for role, c in levels.items():
        n = sum(c.values())
        if role in ROLE_PAGES and n >= ENOUGH_THEN:
            low, high = c["intern"] + c["junior"], c["senior"] + c["staff"] + c["lead"]
            rows.append((low / n, [subject(*ROLE_PAGES[role]), num(n), f"{low / n * 100:.1f}%", f"{high / n * 100:.1f}%", f"{c['mid'] / n * 100:.1f}%"]))
    if not rows:
        return ""
    note = t("Read from the job title. Most titles name no level, so compare the kinds of work with each other. The change month by month is being collected.")
    return (f'<h2>{t("Jobs for beginners")}</h2><p class="dim">{note}</p>'
            + _table([t("Work"), t("Open jobs"), t("Intern and junior"), t("Senior and above"), t("Level not named")], [r for _, r in sorted(rows, key=lambda r: -r[0])]))


ENOUGH_THEN = 100       # jobs then, for a change to mean something


def _changed(db, b, subject, spot):
    """What grew and what shrank, at the same employers."""
    if not b.since:
        ready = ready_from(db)
        return f'<p class="dim">{t("What grows and what shrinks will be shown from {day}, after a week of unbroken collection.", day=_day(ready))}</p>' if ready else ""

    def table(name, kind, cell):
        found = [(m.now / m.then - 1, cell(g[1]), m.then, m.now) for g, m in b.moves.items() if g[0] == kind and g[1] and m.then >= ENOUGH_THEN and cell(g[1])]
        found.sort(key=lambda r: (-r[0], r[1]))
        shown = found if len(found) <= 20 else found[:10] + found[-10:]
        return _table([t(name), t("Then"), t("Now"), t("Change")], [[c, num(then), num(now), f"{r * 100:+.1f}%"] for r, c, then, now in shown]) if shown else ""
    return (f'<h2>{t("What has changed")}</h2><p class="dim">'
            + t("Open jobs on {day} and now, only at the {n} companies followed for all that time: a newly added employer is not growth.", day=_day(b.since), n=num(b.followed))
            + "</p>" + table("Work", "role", lambda r: subject(*ROLE_PAGES[r]) if r in ROLE_PAGES else "")
            + "<br>" + table("Place", "where", lambda w: spot(w)))
