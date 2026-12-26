"""
Pages for people and search engines, and feeds to follow.

The map is one JavaScript page, so a search for "<company> layoffs" could
never lead to it. These are plain HTML: the latest notices, one page per
country, US state and company, each with an Atom feed that any reader, Slack or
Zapier can follow without an account.

Links are relative, so the same output works on a server and under
/Jobmap/ on GitHub Pages, where app/export_static.py writes it to files.

Company names and titles come from third parties. Everything goes through
`_t` (escaping), and only http(s) addresses become links.
"""
import hashlib
import os
import re
import posixpath
import unicodedata
import weakref
from contextlib import contextmanager
from datetime import datetime, timedelta
from html import escape

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..changes import movements, rows_since, signed, since_when
from ..database import get_db
from ..geocode import US_STATE_NAMES
from ..jobkey import JOB
from ..live import OLD_DAYS, is_live
from ..models import Event
from ..offices import offices, points, state_of
from ..pagetext import RUSSIAN_SPEAKING, STATES, city, count, country, in_words, num, russian, speak_russian, t
from ..places import country_name
from ..standing import FEWEST_IN_CITY, UNDATED, enough, measure, repost_rate, reposts, score

router = APIRouter(include_in_schema=False)

LATEST = 200          # notices on the front list
PER_STATE = 500
FEED_ITEMS = 50
OPENINGS = 60         # openings listed on a company page
OFFICES = 25          # cities in the table of a company page
STATE_NAMES = {}
for _name, _code in US_STATE_NAMES.items():
    STATE_NAMES.setdefault(_code, _name.title().replace(" Of ", " of "))


ROLE_PAGES = {          # role -> (address, name)
    "software": ("software-engineering", "Software engineering"), "ai": ("ai-research", "AI and research"),
    "data": ("data", "Data"), "infra": ("cloud-infrastructure", "Cloud and infrastructure"), "security": ("security", "Security"),
    "product": ("product-management", "Product and project"), "design": ("design", "Design"), "qa": ("testing", "Testing"),
    "hardware": ("hardware", "Hardware"), "support": ("support-solutions", "Support and solutions"),
}
LEVEL_TEXT = {"intern": "intern", "junior": "junior", "mid": "level not named", "senior": "senior", "staff": "staff", "lead": "lead"}


def site_url():
    return os.getenv("SITE_URL", "http://localhost:8000").rstrip("/")


def slugify(name):
    """A readable address. The hash keeps "A+B" and "A B" apart."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")
    if base and base == re.sub(r"\s+", "-", name.strip().lower()):
        return base
    return f"{base or 'company'}-{hashlib.sha256(name.encode()).hexdigest()[:6]}"


def _t(value):
    return escape(str(value if value is not None else ""), quote=True)


def _link(url, label):
    if url and re.match(r"https?://", url):
        return f'<a href="{_t(url)}" rel="nofollow noopener" target="_blank">{_t(label)}</a>'
    return _t(label)


def _day(value):
    return value.strftime("%Y-%m-%d") if value else t("no date")


def _real(db):
    return db.query(Event).filter(Event.confidence != "demo")


def _notices(db):
    return (_real(db).filter(Event.kind == "layoff", Event.event_date.isnot(None),
                               # A notice dated in the future is a typo in the filing.
                               Event.event_date <= datetime.utcnow() + timedelta(days=1))
            .order_by(Event.event_date.desc(), Event.id.desc()))


_prepared = {}      # company_index while pages are written, see one_index


@contextmanager
def one_index(db):
    """Work the index out once for thousands of pages written in a row."""
    _prepared["index"] = company_index(db)
    try:
        yield
    finally:
        _prepared.clear()


def company_index(db):
    """
    {slug: company} for companies that get a page of their own.

    One old notice alone makes a page with nothing on it, and thousands of
    those would bury the useful ones, so a company needs an open posting or at
    least two notices.
    """
    if _prepared:
        return _prepared["index"]
    rows = _real(db).filter(is_live(db)).with_entities(
        Event.company, Event.kind, func.count(Event.id)).group_by(Event.company, Event.kind)
    keep = sorted({c for c, kind, n in rows if kind == "hiring" or n >= 2})
    index = {}
    for name in keep:
        slug = slugify(name)
        if slug in index:       # ATOMS and Atoms are two employers
            slug = f"{slug}-{hashlib.sha256(name.encode()).hexdigest()[:6]}"
        index[slug] = name
    return index


def company_slugs(db):
    """{company: address} for the same companies. Links have to use it: the address does not follow from the name alone."""
    return {name: slug for slug, name in company_index(db).items()}


def area_index(db):
    """{address: (name, country, state or None, notices)}, countries first."""
    rows = _notices(db).order_by(None).with_entities(Event.country, Event.region, func.count(Event.id)) \
        .group_by(Event.country, Event.region).all()
    countries, states = {}, {}
    for country, region, n in rows:
        if country:
            countries[country] = countries.get(country, 0) + n
        if country == "US" and region in STATE_NAMES:
            states[region] = n
    areas = {}
    for code, n in sorted(states.items(), key=lambda item: -item[1]):
        areas[STATE_NAMES[code].lower().replace(" ", "-")] = (STATE_NAMES[code], "US", code, n)
    listed = {}
    for code, n in sorted(countries.items(), key=lambda item: -item[1]):
        slug = slugify(country_name(code))
        # The state of Georgia keeps /georgia/.
        listed[f"{slug}-country" if slug in areas else slug] = (country_name(code), code, None, n)
    return {**listed, **areas}


CSS = """:root{color-scheme:dark;--bg:#0b0f14;--panel:#121922;--line:#223040;--text:#e6edf3;--dim:#93a4b5;--red:#ff7b6b;--green:#3ddc84}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.55 Inter,system-ui,sans-serif}
main,header,footer{max-width:960px;margin:0 auto;padding:0 20px}header{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;padding-top:20px}
a{color:#7cc4ff}header a{color:var(--dim);text-decoration:none}header a:hover{color:var(--text)}header .brand{color:var(--text);font-weight:700;margin-right:auto}
h1{font-size:clamp(26px,5vw,38px);line-height:1.15;margin:36px 0 8px}h2{font-size:20px;margin:36px 0 10px}.lead,.dim,footer{color:var(--dim)}
.facts{display:flex;flex-wrap:wrap;gap:12px;margin:22px 0}.fact{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 18px}
.fact b{display:block;font-size:26px;line-height:1.2}.red b{color:var(--red)}.green b{color:var(--green)}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:12px}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:10px 14px;border-top:1px solid var(--line);vertical-align:top}
thead th{border-top:0;color:var(--dim);font-size:13px;font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.d{white-space:nowrap;color:var(--dim)}
.tags{display:flex;flex-wrap:wrap;gap:8px;padding:0;list-style:none}.tags a{display:block;border:1px solid var(--line);border-radius:99px;padding:5px 13px;text-decoration:none}
.btn{display:inline-block;background:#1b2836;border:1px solid var(--line);border-radius:8px;padding:9px 15px;text-decoration:none;margin:0 8px 8px 0}
@media(max-width:560px){th,td{padding:9px 10px;font-size:15px}td.d{font-size:13px}td{overflow-wrap:anywhere}.src{display:none}}
footer{font-size:14px;padding-top:40px;padding-bottom:50px}
"""


CSS_ADDRESS = f"pages.css?v={hashlib.sha256(CSS.encode()).hexdigest()[:8]}"


@router.get("/pages.css")
def stylesheet():
    """Its own file: inside each of 30,000 pages it took 80 MB of the gigabyte that GitHub Pages allows."""
    return Response(media_type="text/css", content=CSS, headers={"Cache-Control": "public, max-age=86400"})


RUSSIAN_COMPANY = 25    # open jobs that give a company a page in Russian
_in_russian = weakref.WeakKeyDictionary()       # Board -> addresses


def russian_paths(db, build=False):
    """
    Pages that also exist under /ru/. Not all: twice 30,000 pages do not fit on
    GitHub Pages. These are the general ones, every skill, every place, and all
    about companies that are large or hire where Russian is spoken.
    """
    from .job_pages import board, known_board     # it builds on this module
    b = board(db) if build else known_board(db)
    if not b:
        return frozenset()
    if b not in _in_russian:
        jobs, near_by = {}, set()
        for j in b.jobs:
            jobs[j.company] = jobs.get(j.company, 0) + 1
            if any(e.country in RUSSIAN_SPEAKING for e in j.ads):
                near_by.add(j.company)
        paths = {"layoffs/", "company/", "jobs/", "market/", "methods/", *(f"layoffs/{slug}/" for slug in area_index(db))}
        paths |= {f"company/{slug}/" for slug, name in company_index(db).items() if jobs.get(name, 0) >= RUSSIAN_COMPANY or name in near_by}
        paths |= {b.path(what, where) for what, where in b.pages if not where or what in ("tech", "remote") or b.wheres[where].country in RUSSIAN_SPEAKING}
        _in_russian[b] = frozenset(paths)
    return _in_russian[b]


def _leave_russian(html, path, paths):
    """Links of a page under /ru/ to whatever exists only in English: the map, feeds and the other pages."""
    up = "../" * (path.count("/") + 1)

    def fix(m):
        href = m[1]
        if re.match(r"https?:|#", href):
            return m[0]
        address, _, query = href.partition("?")
        target = posixpath.normpath(posixpath.join(path, address)) if address else path
        target = "" if target == "." else target + "/" * (address.endswith("/") and not target.endswith("/"))
        return m[0] if target in paths else f'href="{up}{target}{"?" + query if query else ""}"'
    return re.sub(r'href="([^"]*)"', fix, html)


def _page(title, description, path, body, feed=None, paths=frozenset()):
    """`paths` are those of russian_paths: the page tells browsers and search engines about its other language."""
    root = "../" * path.count("/")
    here = f"ru/{path}" if russian() else path
    canonical = f"{site_url()}/{here}"
    feed_tag = (f'<link rel="alternate" type="application/atom+xml" title="{_t(title)}" href="{feed}">'
                if feed else "")
    menu = "".join(f'<a href="{root}{p}">{t(name)}</a>' for p, name in (("jobs/", "Jobs"), ("market/", "Market"), ("layoffs/", "Layoffs"), ("company/", "Companies")))
    head = f'''{feed_tag}<link rel="stylesheet" href="{root}{CSS_ADDRESS}"></head><body>
<header><a class="brand" href="{root or './'}">Hire Quake</a><a href="{root or './'}">{t("Map")}</a>{menu}@</header>
<main>{body}</main>'''
    languages = other = ""
    if russian():
        head = _leave_russian(head, path, paths)
        other = f'<a href="{root}../{path}" hreflang="en">English</a>'
    elif path in paths:
        other = f'<a href="{root}ru/{path}" hreflang="ru">По-русски</a>'
    if other:
        languages = "".join(f'<link rel="alternate" hreflang="{lang}" href="{_t(site_url())}/{prefix}{path}">'
                            for lang, prefix in (("en", ""), ("ru", "ru/"), ("x-default", "")))
    before, _, after = head.partition("@</header>")
    head = f"{before}{other}</header>{after}"
    about = t("Openings come from the companies' own job boards and the public job services of Sweden and Czechia, jobs.ge and jobsearch.az, US layoffs from official WARN notices, those in Quebec from its ministry of labour, European ones from Eurofound's European Restructuring Monitor. All are announcements of planned job losses; the final number can differ. Collected automatically, updated {when} UTC.",
              when=f"{datetime.utcnow():%Y-%m-%d %H:%M}")
    return Response(media_type="text/html", content=f"""<!doctype html>
<html lang="{"ru" if russian() else "en"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_t(title)} | Hire Quake</title><meta name="description" content="{_t(description)}">
<link rel="canonical" href="{_t(canonical)}">{languages}<link rel="icon" type="image/svg+xml" href="{root}{"../" if russian() else ""}favicon.svg">
<meta property="og:title" content="{_t(title)}"><meta property="og:description" content="{_t(description)}">
<meta property="og:url" content="{_t(canonical)}"><meta property="og:image" content="{_t(site_url())}/og-image.png">
{head}
<footer>{about} <a href="{root}methods/">{t("How it is counted")}</a></footer>
</body></html>""")


def _place(e):
    """
    "Paris, TX" or "Toronto, Canada". Job boards already write the country or
    several places into the city field; adding to those gave "Taipei, Taiwan, TW".
    """
    town = (e.city or "").strip()
    wider = e.region if e.country == "US" else country_name(e.country)
    if not town:
        out = wider or e.country or ""
    elif not wider or "," in town or " or " in town or town.upper() in ("US", "USA") or wider.lower() in town.lower():
        out = town
    else:
        out = f"{town}, {wider}"
    return in_words(out, e.country)


def _places(ads):
    """Where one job is open: "Berlin, Germany; Paris, France and 4 more"."""
    names = list(dict.fromkeys(_place(e) for e in ads))
    return "; ".join(names[:3]) + (" " + t("and {n} more", n=len(names) - 3) if len(names) > 3 else "")


def _notice_table(rows, pages, root, with_company=True):
    if not rows:
        return f'<p class="dim">{t("No notices on record.")}</p>'
    out = []
    for e in rows:
        cell = ""
        if with_company:
            slug = pages.get(e.company)
            name = f'<a href="{root}company/{slug}/">{_t(e.company)}</a>' if slug else _t(e.company)
            cell = f"{name}<br>"
        out.append(f'<tr><td class="d">{_day(e.event_date)}</td><td>{cell}<span class="{"dim" if cell else ""}">{_t(_place(e))}</span></td>'
                   f'<td class="n">{num(e.headcount) if e.headcount else t("not stated")}</td>'
                   f'<td class="src">{_link(e.source_url, t("source")) if e.source_url else ""}</td></tr>')
    head = f'<th>{t("Date")}</th><th>{t("Company" if with_company else "Place")}</th><th style="text-align:right">{t("People")}</th><th class="src"></th>'
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(out)}</tbody></table></div>'


def _feed(title, path, rows, page):
    """Atom. Ids come from the dedupe key, so a rebuilt database does not
    announce every old notice to subscribers again."""
    base = site_url()
    newest = max((e.event_date for e in rows if e.event_date), default=datetime(2020, 1, 1))
    entries = []
    for e in rows:
        people = f"{e.headcount:,} people" if e.headcount else "number not stated"
        what = f"{e.company}: {people}, {_place(e)}" if e.kind == "layoff" else f"{e.company}: {e.title}, {_place(e)}"
        link = e.source_url if e.source_url and re.match(r"https?://", e.source_url) else f"{base}/{page}"
        uid = hashlib.sha256((e.dedupe_key or str(e.id)).encode()).hexdigest()[:32]
        entries.append(f"<entry><id>urn:pulsemap:{uid}</id><title>{_t(what)}</title>"
                       f'<link href="{_t(link)}"/><updated>{e.event_date or newest:%Y-%m-%dT%H:%M:%SZ}</updated>'
                       f"<summary>{_t(e.title)}</summary></entry>")
    xml = (f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
           f"<title>{_t(title)}</title><id>{_t(base)}/{path}</id><author><name>Hire Quake</name></author>"
           f'<link rel="self" href="{_t(base)}/{path}"/><link href="{_t(base)}/{page}"/>'
           f"<updated>{newest:%Y-%m-%dT%H:%M:%SZ}</updated>{''.join(entries)}</feed>")
    # XML 1.0 forbids control characters even when escaped.
    return Response(media_type="application/atom+xml", content=re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xml))


def _table(head, rows, text=()):
    """Numbers stand on the right; `text` names the other columns that hold words."""
    right = [bool(i) and i not in text for i in range(len(head))]
    cells = "".join(f'<th{" style=text-align:right" if r else ""}>{h}</th>' for h, r in zip(head, right))
    body = "".join("<tr>" + "".join(f'<td{" class=n" if r else ""}>{c}</td>' for c, r in zip(row, right)) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>'


def _people(notices):
    return sum(e.headcount or 0 for e in notices)


def _roles_cell(roles, most=3):
    """"Software engineering 306 (senior 230, staff 41)", one line for each kind of work."""
    lines = []
    for role, n, levels in roles[:most]:
        named = ", ".join(f"{t(LEVEL_TEXT[x])} {num(k)}" for x, k in levels.most_common() if x != "mid")
        lines.append(f'{t(ROLE_PAGES[role][1] if role in ROLE_PAGES else "Other")} <b>{num(n)}</b>' + (f' <span class="dim">{named}</span>' if named else ""))
    if len(roles) > most:
        lines.append(f'<span class="dim">{t("and {n} more", n=num(sum(n for _, n, _ in roles[most:])))}</span>')
    return "<br>".join(lines)


def _offices(db, jobs, notices, since=None, moves=None):
    """The table that answers "what is this company looking for in Munich?". `moves`: jobs then and now, see changes.py."""
    from .job_pages import known_board     # it builds on this module
    # The same ads as on the page of the city, which has to show the same number.
    oldest = datetime.utcnow() - timedelta(days=OLD_DAYS)
    current = [ads for ads in jobs if ads[0].event_date is None or ads[0].event_date >= oldest]
    cities, nowhere = offices(current, notices)
    if not cities:
        return ""
    b = known_board(db)
    shown = cities[:OFFICES]
    columns = [(t("City"), []), (t("Open jobs"), []), (t("Looking for"), [])]
    change, cut = [], []
    for o in shown:
        slug = b and b.city_at.get(o.at)
        # A US city also needs its state: there is a Portland in Oregon and in Maine.
        wider = state_of(o.ads, o.at) or country(o.at[2])
        name = (city(o.name) if country_name(o.at[2]) == o.name else f"{city(o.name)}, {wider}") if o.name else _place(o.ads[0])
        columns[0][1].append(f'<a href="../../jobs/tech/{slug}/">{_t(name)}</a>' if slug and ("tech", slug) in b.pages else _t(name))
        columns[1][1].append(num(o.jobs))
        columns[2][1].append(_roles_cell(o.roles))
        then, now = (moves or {}).get(o.at, (0, 0))
        change.append(signed(now - then))
        cut.append(f'{count(_people(o.cuts), "person")}<br><span class="dim">{t("last {day}", day=_day(o.cuts[0].event_date))}</span>' if o.cuts else "")
    if since:
        columns.insert(2, (t("Change since {day}", day=_day(since)), change))
    ages = [measure([[e] for e in o.ads]) for o in shown]
    if any(enough(m, FEWEST_IN_CITY) for m in ages):
        columns.insert(2, (t("Median age, days"), [num(m.median) if enough(m, FEWEST_IN_CITY) else "" for m in ages]))
    looking = [h for h, _ in columns].index(t("Looking for"))
    if any(cut):
        columns.append((t("Layoffs, two years"), cut))
    notes = [t("A job open in several cities is counted in each.")]
    if len(current) < len(jobs):
        notes.append(t("Jobs advertised for more than six months are left out: {n}.", n=num(len(jobs) - len(current))))
    if len(cities) > OFFICES:
        notes.append(t("More cities that are not shown: {n}.", n=num(len(cities) - OFFICES)))
    if nowhere:
        notes.append(t("Jobs that name no city, only a country, a state or remote work: {n}.", n=num(nowhere)))
    return (f'<h2>{t("By city")}</h2><p class="dim">{" ".join(notes)}</p>'
            + _table([h for h, _ in columns], list(zip(*(cells for _, cells in columns))), text=(looking,)))


def _ad_ages(db, name, jobs):
    """How long the ads of a company have been up, with every part of the score."""
    m = measure(jobs)
    more = f'<a href="../../methods/">{t("How this is counted")}</a>'
    if not enough(m):
        if any(e.source_name in UNDATED for ads in jobs for e in ads):
            return f'<h2>{t("Age of the ads")}</h2><p class="dim">{t("Not known: its job board does not tell when each ad was published.")} {more}</p>'
        return ""
    returned = reposts(db, name).get(name)
    rate = repost_rate(returned)
    facts = [(f"{score(m, returned)}/100", t("freshness")), (num(m.median), t("days, median age")),
             (f"{m.over60 / m.known * 100:.0f}%", t("older than 60 days")), (f"{m.over90 / m.known * 100:.0f}%", t("older than 90 days"))]
    if rate is not None:
        facts.append((f"{rate * 100:.0f}%", t("of {n} closed ads came back with the same text", n=num(returned[1]))))
    note = t("Of {n} jobs. An old ad is not proof of a fake one: some positions are hard to fill, and some are open all year.", n=num(m.known))
    cells = "".join(f'<div class="fact"><b>{_t(value)}</b>{_t(text)}</div>' for value, text in facts)
    return f'<h2>{t("Age of the ads")}</h2><div class="facts">{cells}</div><p class="dim">{note} {more}</p>'


def _area_name(code, state):
    return (STATES.get(state) if russian() else None) or STATE_NAMES[state] if state else country(code)


def _area_links(areas, of_states):
    return "".join(f'<li><a href="{slug}/">{_t(_area_name(code, state))} {num(n)}</a></li>'
                   for slug, (_, code, state, n) in areas.items() if bool(state) == of_states)


@router.get("/layoffs/")
def layoffs(db: Session = Depends(get_db)):
    rows = _notices(db).limit(LATEST).all()
    since = datetime.utcnow() - timedelta(days=30)
    month = _notices(db).order_by(None).filter(Event.event_date >= since)
    people = month.with_entities(func.coalesce(func.sum(Event.headcount), 0)).scalar()
    areas = area_index(db)
    body = f"""<h1>{t("Latest layoffs")}</h1>
<p class="lead">{t("Official layoff notices in the US and large job cuts announced in the EU and Norway, newest first.")}</p>
<div class="facts"><div class="fact red"><b>{num(month.count())}</b>{t("announcements in 30 days")}</div><div class="fact red"><b>{num(people)}</b>{t("people affected")}</div></div>
<p><a class="btn" href="feed.xml">{t("Follow by RSS")}</a><a class="btn" href="../?hiring=0">{t("See them on the map")}</a></p>
<h2>{t("By country")}</h2><p class="dim">{t("Coverage differs, so do not compare countries: a small number means few cases were collected there, not few layoffs.")}</p><ul class="tags">{_area_links(areas, False)}</ul>
<h2>{t("US states")}</h2><ul class="tags">{_area_links(areas, True)}</ul>
<h2>{t("Newest")}</h2>{_notice_table(rows, company_slugs(db), "../")}"""
    return _page(t("Latest layoffs in the US and Europe"), t("US WARN notices and large job cuts in the EU and Norway, updated automatically: company, place and number of people affected."),
                 "layoffs/", body, "feed.xml", russian_paths(db))


@router.get("/layoffs/feed.xml")
def layoffs_feed(db: Session = Depends(get_db)):
    return _feed("Layoffs in the US and Europe", "layoffs/feed.xml", _notices(db).limit(FEED_ITEMS).all(), "layoffs/")


def _area(db, slug):
    """(name, state or None, query) of a country or state, or 404."""
    if slug not in (areas := area_index(db)):
        raise HTTPException(404, "No layoffs on record there")
    name, country, state, _ = areas[slug]
    query = _notices(db).filter(Event.country == country)
    return name, state, query.filter(Event.region == state) if state else query


@router.get("/layoffs/{area}/")
def layoffs_area(area: str, db: Session = Depends(get_db)):
    _, _, query = _area(db, area)
    _, code, state, _ = area_index(db)[area]
    name = _area_name(code, state)
    total, rows = query.count(), query.limit(PER_STATE).all()
    shown = t("Showing the newest {n} of {all}.", n=PER_STATE, all=num(total)) if total > PER_STATE else t("{n} on record.", n=num(total))
    title = t("Layoffs in {place}", place=name)
    body = f"""<h1>{_t(title)}</h1>
<p class="lead">{shown}</p>
<p><a class="btn" href="feed.xml">{_t(t("Follow {place} by RSS", place=name))}</a><a class="btn" href="../">{t("All countries and states")}</a></p>
{_notice_table(rows, company_slugs(db), "../../")}"""
    return _page(title, t("{n} layoffs in {place} with the company, the place, the number of people affected and the source.", n=num(total), place=name),
                 f"layoffs/{area}/", body, "feed.xml", russian_paths(db))


@router.get("/layoffs/{area}/feed.xml")
def layoffs_area_feed(area: str, db: Session = Depends(get_db)):
    name, _, query = _area(db, area)
    return _feed(f"Layoffs in {name}", f"layoffs/{area}/feed.xml", query.limit(FEED_ITEMS).all(), f"layoffs/{area}/")


@router.get("/company/")
def companies_page(db: Session = Depends(get_db)):
    rows = _real(db).filter(is_live(db), Event.kind == "hiring").with_entities(
        Event.company, func.count(func.distinct(JOB))).group_by(Event.company).order_by(
        func.count(func.distinct(JOB)).desc(), Event.company).all()
    slugs = company_slugs(db)
    items = "".join(f'<tr><td><a href="{slugs[c]}/">{_t(c)}</a></td><td class="n">{num(n)}</td></tr>' for c, n in rows if c in slugs)
    body = f"""<h1>{t("Companies hiring in tech")}</h1><p class="lead">{t("Open tech jobs on each company's own job board.")}</p>
<div class="scroll"><table><thead><tr><th>{t("Company")}</th><th style="text-align:right">{t("Open jobs")}</th></tr></thead><tbody>{items}</tbody></table></div>"""
    return _page(t("Companies hiring in tech"), t("Open tech jobs at {n} companies, taken from their own job boards.", n=num(len(rows))), "company/", body, paths=russian_paths(db))


def _company_or_404(db, slug):
    name = company_index(db).get(slug)
    if not name:
        raise HTTPException(404, "No page for this company")
    return name


def _newest_first(rows):
    return sorted(rows, key=lambda e: (e.event_date or datetime.min, e.id), reverse=True)


@router.get("/company/{slug}/")
def company_page(slug: str, db: Session = Depends(get_db)):
    name = _company_or_404(db, slug)
    live = _real(db).filter(Event.company == name, is_live(db))
    jobs = live.filter(Event.kind == "hiring")
    # Sorted here: asked for the order, SQLite walked through every event by date
    # and a page took 0.7 seconds.
    ads = _newest_first(jobs.with_entities(
        Event.id, Event.job_key, Event.title, Event.source_url, Event.city, Event.region, Event.country, Event.event_date,
        Event.lat, Event.lon, Event.location_precision, Event.source_name))
    by_job = {}
    for e in ads:
        by_job.setdefault(e.job_key or e.id, []).append(e)
    open_now = len(by_job)
    notices = _newest_first(_notices(db).order_by(None).filter(Event.company == name))
    people = sum(e.headcount or 0 for e in notices)
    facts = f'<div class="fact green"><b>{num(open_now)}</b>{t("open tech jobs")}</div>'
    since = since_when(db, name)
    moves = {}
    if since:
        rows = rows_since(_real(db).filter(Event.company == name), db, since)
        found = movements(rows, since, lambda e: [None, *points(e)])
        moves = {at: (m.then, m.now) for at, m in found.items()}
        then, now = moves.get(None, (0, 0))
        facts += f'<div class="fact {"red" if now < then else "green"}"><b>{signed(now - then)}</b>{t("jobs since {day}", day=_day(since))}</div>'
    if notices:
        facts += f'<div class="fact red"><b>{num(len(notices))}</b>{t("layoff notices")}</div>'
        if people:
            facts += f'<div class="fact red"><b>{num(people)}</b>{t("people in those notices")}</div>'
    title = t("{company}: hiring and layoffs", company=name)
    moved = ""
    if since and None in found:
        told = [t("Since {day}: {opened} jobs opened, {closed} taken down.", day=_day(since), opened=num(found[None].opened), closed=num(found[None].closed))]
        week = since_when(db, name, days=7)
        if week and (week - since).days >= 3:
            m = movements(rows, week, lambda e: [None])[None]
            told.append(t("In the last 7 days: {opened} opened, {closed} taken down.", opened=num(m.opened), closed=num(m.closed)))
        lately = [e for e in notices if e.event_date and e.event_date >= since]
        if lately:
            told.append(t("Layoff notices in that time: {n}, people in them: {people}. They are not part of the change.", n=num(len(lately)), people=num(_people(lately))))
        moved = f'<p class="dim">{" ".join(told)} <a href="../../methods/">{t("How this is counted")}</a></p>'
    parts = [f"<h1>{_t(title)}</h1>", f'<div class="facts">{facts}</div>', moved,
             f'<p><a class="btn" href="feed.xml">{t("Follow by RSS")}</a>'
             f'<a class="btn" href="../../?company={_t(_query(name))}">{t("See on the map")}</a></p>']
    if open_now:
        parts.append(_offices(db, by_job.values(), notices, since, moves))
        parts.append(_ad_ages(db, name, list(by_job.values())))
    else:
        parts.append(f'<p class="dim">{t("No open jobs are held here for this company. Its career site may not be among the sources, so this does not mean that it is not hiring.")}</p>')
    if notices:
        parts.append(f"<h2>{t('Layoff notices')}</h2>" + _notice_table(notices, {}, "../../", with_company=False))
    if open_now:
        items = "".join(f"<tr><td>{_link(same[0].source_url, same[0].title or t('Open job'))}</td><td>{_t(_places(same))}</td></tr>"
                        for same in list(by_job.values())[:OPENINGS])
        more = f' <span class="dim">{t("(newest {n} of {all})", n=OPENINGS, all=num(open_now))}</span>' if open_now > OPENINGS else ""
        parts.append(f'<h2>{t("Open tech jobs")}{more}</h2><div class="scroll"><table><thead><tr><th>{t("Job")}</th><th>{t("Place")}</th>'
                     f"</tr></thead><tbody>{items}</tbody></table></div>")
    summary = (t("{company}: {n} open tech jobs and {notices} official layoff notices.", company=name, n=num(open_now), notices=num(len(notices))) if notices
               else t("{company}: {n} open tech jobs.", company=name, n=num(open_now)))
    return _page(title, summary, f"company/{slug}/", "".join(parts), "feed.xml", russian_paths(db))


def _query(value):
    from urllib.parse import quote
    return quote(value, safe="")


@router.get("/company/{slug}/feed.xml")
def company_feed(slug: str, db: Session = Depends(get_db)):
    name = _company_or_404(db, slug)
    rows = (_real(db).filter(Event.company == name, is_live(db), Event.event_date.isnot(None))
            .order_by(Event.event_date.desc(), Event.id.desc()).limit(FEED_ITEMS).all())
    return _feed(f"{name}: hiring and layoffs", f"company/{slug}/feed.xml", rows, f"company/{slug}/")


def page_paths(db):
    """Every page and feed, for the sitemap and the static export."""
    pages = ["layoffs/", "company/", "methods/"]
    pages += [f"layoffs/{slug}/" for slug in area_index(db)]
    pages += [f"company/{slug}/" for slug in company_index(db)]
    from .job_pages import job_paths     # it builds on this module
    job_pages, job_feeds = job_paths(db)
    feeds = [f"{p}feed.xml" for p in pages if p not in ("company/", "methods/")] + job_feeds
    pages += job_pages
    spoken = russian_paths(db, build=True)
    return pages + [f"ru/{p}" for p in pages if p in spoken], feeds


METHODS = (
    ("Where the numbers come from", (
        "Every job is read from the employer's own job board or a public job service, every layoff from an official notice or the European Restructuring Monitor. Each links to its source.",
        "Not every employer is covered. Nothing is read where a site forbids it, which is why Google, Amazon, Apple and Meta are missing. Almost half of the jobs are in the US. So compare shares and changes, not totals.",
        "Ads of one company with the same title and skills are one job, in however many cities they appear.")),
    ("What grew and what shrank", (
        "Net change = jobs opened minus jobs taken down, over 7 or 30 days. An employer is counted only if it was followed for the whole time with all of its job boards: a newly added source is not growth.",
        "If a job board does not answer, its jobs are neither open nor closed until it does. Nothing is shown before a week of unbroken collection.",
        "People in layoff notices are shown next to the change and are not subtracted. A notice covers every line of work, may name another place than the one where people worked, and is filed weeks or months ahead.",
        "A job that is taken down was filled, cancelled or moved. The source does not say which.")),
    ("Age of the ads", (
        "The age is counted from the day the employer published the ad. Workday tells no more than 30 days, SuccessFactors and HRMOS no date at all for older ads. Personio and Breezy give dates that differ from those on their own pages. Employers with more than a fifth of their jobs on these five get no number: the few dates that are known would mislead.",
        "The dates of 80 random old ads were compared with their pages. On the other job boards 45 pages showed a date, and 44 of them agreed with ours within a day.",
        "Freshness is 100 minus half of the percentage older than 60 days minus half of the percentage older than 90 days. 100 means that nothing is older than 60 days, 0 that everything is older than 90. The limits are conventions, not findings.",
        "Once at least 10 ads of an employer were taken down, the score also counts how many came back within 90 days as a new ad with the same text in the same place. It takes off up to half of the score.",
        "This does not show that a job is fake. Hard searches take long, some jobs are open all year, and jobs that are filled fast are seen less often among the open ones. Half of all tech jobs here have been open for about two months or longer.")),
    ("What is guessed", (
        "The kind of work and the seniority are read from the job title. In a check of 300 jobs by hand, about 5% were not tech jobs, 4% had the wrong kind of work and 3% the wrong seniority; the rules were corrected after that.",
        "Skills are the technologies that the ad names. It may name some that the job does not require.")),
)


@router.get("/methods/")
def methods(db: Session = Depends(get_db)):
    title = t("How it is counted")
    body = "".join(f"<h2>{t(head)}</h2>" + "".join(f"<p>{t(text)}</p>" for text in texts) for head, texts in METHODS)
    return _page(title, t("Where the numbers come from, what they leave out and how sure they are."), "methods/", f"<h1>{title}</h1>{body}", paths=russian_paths(db))


@router.get("/sitemap.xml")
def sitemap(db: Session = Depends(get_db)):
    pages, _ = page_paths(db)
    today = datetime.utcnow().strftime("%Y-%m-%d")
    urls = "".join(f"<url><loc>{_t(site_url())}/{_t(p)}</loc><lastmod>{today}</lastmod></url>" for p in ["", *pages])
    return Response(media_type="application/xml", content='<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')


@router.get("/robots.txt")
def robots():
    return Response(media_type="text/plain", content=f"User-agent: *\nAllow: /\nSitemap: {site_url()}/sitemap.xml\n")


def add_russian(app):
    """Every page again under /ru/, in Russian. Feeds, the map and the rest stay as they are."""
    from .job_pages import router as jobs
    pages = APIRouter(prefix="/ru", include_in_schema=False, dependencies=[Depends(speak_russian)])
    for route in [*router.routes, *jobs.routes]:
        if route.path.endswith("/") and "GET" in route.methods:
            pages.add_api_route(route.path, route.endpoint)
    app.include_router(pages)
