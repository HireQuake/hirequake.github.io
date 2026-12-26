"""
Tech jobs in Russia, Georgia and Azerbaijan.

The large job sites there (hh, Habr Career, getmatch, GeekJob, DOU, devkg,
staff.am, rabota.md, enbek.kz, boss.az, Astana Hub) forbid copying or automated reading, so
they are not used. What remains:

- career sites where an employer lists its own vacancies openly:
  Sber, VK, MTS, Kaspersky, Selectel and some on huntflow.io (source "career_site"),
- jobs.ge, the IT section (robots.txt: one page in 5 seconds),
- jobsearch.az, whose site map lists the vacancies as schema.org/JobPosting.

    python -m ingestion.cis_fetcher
"""
import hashlib
import html
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import cyrillic  # noqa: E402
from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.skills import extract, plain_text  # noqa: E402
from ingestion import boards, geo_report  # noqa: E402
from ingestion.close_stale import close_stale  # noqa: E402
from ingestion.details import salary  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402

CAREER_SITE = "career_site"
PAUSE = 0.3
_MONTHS = {name: i for i, name in enumerate(
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(), 1)}
_ENGLISH = {name: i for i, name in enumerate(
    "January February March April May June July August September October November December".split(), 1)}


def _get(url):
    for wait in (3, 15, None):
        time.sleep(PAUSE)
        try:
            response = boards.get(url)
            break
        except requests.RequestException as error:
            # These servers fail for a moment now and then; "not found" is an answer.
            status = getattr(error.response, "status_code", 500)
            if wait is None or status < 500:
                raise
            time.sleep(wait)
    response.encoding = "utf-8"
    return response


def _text(piece):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", piece or "")).split())


def russian_workplace(text):
    text = (text or "").lower()
    for word, rule in (("hybrid", r"гибрид|комбинир"), ("remote", r"удал[её]н|дистанц"), ("onsite", r"офис")):
        if re.search(rule, text):
            return word
    return None


def _day(iso):
    """The day of an ISO time, as naive UTC. None without one: the ad then counts from when it was first seen."""
    if not iso:
        return None
    moment = datetime.fromisoformat(re.sub(r"\.\d+", "", iso).replace("Z", "+00:00"))
    return moment.astimezone(timezone.utc).replace(tzinfo=None) if moment.tzinfo else moment


def _event(source, company, number, title, town, url, published, country="RU", now=None, **more):
    place = geo_report.locate(town, country) if town else None
    place = place or geo_report.locate(None, country) or geo_report.locate(country, country)
    if not place:
        return None
    return {"kind": "hiring", "company": canonicalize_company(company), "title": title, "city": town, **place,
            "event_date": published or now or datetime.utcnow(), "source_name": source, "source_url": url, "confidence": "high",
            "raw_snippet": None, "dedupe_key": hashlib.sha256(f"{source}:{url if number is None else f'{company}:{number}'}".encode()).hexdigest(), **more}


def _complete(events, total, name):
    """An answer that is cut short must not close the rest."""
    if events < total * 0.95:
        raise RuntimeError(f"{name} said {total} vacancies and sent {events}")


# --- Sber ---------------------------------------------------------------

SBER = "https://rabota.sber.ru/public/app-candidate-public-api-gateway/api/v1/publications?skip={}&take=100"
# Regions whose towns the place names list in Ukraine; the rest is Russia.
_NOT_RUSSIA = re.compile(r"Народная|Крым|Севастополь|Запорожская|Херсонская", re.I)


def parse_sber(job):
    title = " ".join((job.get("title") or "").split())
    if not title or not is_tech(title):
        return None
    region, town = job.get("region") or "", job.get("city") or ""
    low, high = job.get("salary_min"), job.get("salary_max")
    text = plain_text(" ".join(filter(None, (job.get(k) for k in ("introduction", "duties", "requirements", "conditions")))))
    return _event(CAREER_SITE, "Sber", job["internalId"], title, re.sub(r"^г\.? ", "", town) or None,
                  f"https://rabota.sber.ru/search/vacancy-{job['internalId']}/", _day(job.get("publicationDate")),
                  country=None if _NOT_RUSSIA.search(region) else "RU", skills=extract(title, text), text=text,
                  **(salary(low or high, high or low, "RUB", "month") if low or high else {}))


def fetch_sber():
    jobs, total = {}, 1
    while len(jobs) < total:
        data = _get(SBER.format(len(jobs))).json()["data"]
        before, total = len(jobs), data["total"]
        jobs.update((job["internalId"], job) for job in data["vacancies"])
        if len(jobs) == before:
            break
    _complete(len(jobs), total, "Sber")
    return [e for e in map(parse_sber, jobs.values()) if e]


# --- VK -----------------------------------------------------------------

VK = "https://team.vk.company/career/api/v2/vacancies/?limit=50&offset={}"


def parse_vk(job, page):
    published = re.search(r'itemprop="datePosted" content="([\d-]+)"', page)
    text = plain_text(page.partition('itemprop="description"')[2].partition("</section>")[0][:30000])
    return _event(CAREER_SITE, "VK", job["id"], job["title"].strip(), (job.get("town") or {}).get("name"),
                  f"https://team.vk.company/vacancy/{job['id']}/", _day(published and published[1]),
                  skills=extract(job["title"], text), text=text or None,
                  workplace="remote" if job.get("remote") else russian_workplace(job.get("work_format")))


def fetch_vk():
    jobs, total = {}, 1
    while len(jobs) < total:
        data = _get(VK.format(len(jobs))).json()
        before, total = len(jobs), data["count"]
        jobs.update((job["id"], job) for job in data["results"])
        if len(jobs) == before:
            break
    _complete(len(jobs), total, "VK")
    wanted = [job for job in jobs.values() if is_tech(job["title"])]

    def read(job):
        try:
            return parse_vk(job, _get(f"https://team.vk.company/vacancy/{job['id']}/").text)
        except requests.RequestException:
            return parse_vk(job, "")        # it is on the list; only the date and the skills are unknown

    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(read, wanted))


# --- MTS ----------------------------------------------------------------

MTS = "https://job.mts.ru/vacancies?cat=rabota-v-it&page={}"


def parse_mts(page):
    out = []
    for number, card in re.findall(r'<a href="/vacancy/(\d+)" class="vacancy-card"(.*?)</a>', page, re.S):
        day = re.search(r"(\d{1,2}) (\w+) (\d{4})", _text((re.search(r"vacancy-card__date[^>]*>([^<]*)", card) or ["", ""])[1]))
        title = _text((re.search(r"vacancy-card__title[^>]*>([^<]*)", card) or ["", ""])[1])
        labels = [_text(x) for x in re.findall(r'class="vacancy-card__label__item"[^>]*>([^<]*)', card)]
        info = " ".join(_text(x) for x in re.findall(r"vacancy-card__info__item[^>]*>([^<]*)", card))
        town = next((x for x in labels if not re.search(r"\d|опыт|лет", x)), None)
        if title:
            out.append((number, title, town, datetime(int(day[3]), _MONTHS[day[2]], int(day[1])) if day and day[2] in _MONTHS else None,
                        russian_workplace(f"{info} {' '.join(labels)}")))
    return out


def fetch_mts():
    found = {}
    for page in range(1, 100):
        try:
            text = _get(MTS.format(page)).text
        except requests.HTTPError as error:
            if page > 1 and error.response.status_code == 404:
                break       # after the last page
            raise
        rows = [row for row in parse_mts(text) if row[0] not in found]
        if not rows:
            break
        found.update((row[0], row) for row in rows)
    if not found:
        raise RuntimeError("MTS shows no vacancies: the page has changed")
    # The section is "work in IT", but also has buyers and managers.
    return [_event(CAREER_SITE, "MTS", number, title, town, f"https://job.mts.ru/vacancy/{number}", day, workplace=work, skills=extract(title))
            for number, title, town, day, work in found.values() if is_tech(title)]


# --- Kaspersky ----------------------------------------------------------

KASPERSKY = "https://careers.kaspersky.ru/vacancies?page={}"


def parse_kaspersky(page):
    """[(number, title, city, skills)] from the data inside the page."""
    data, jobs = page.replace('\\"', '"'), []
    for piece in data.split('{"jobReqId":"')[1:]:
        title = re.search(r'"title":"(.*?)","locale"', piece)
        towns = re.search(r'"cities":\[(.*?)\]', piece)
        names = re.findall(r'"engName":"(.*?)"', towns[1]) if towns else []
        skills = re.search(r'"skills":\[(.*?)\]', piece)
        if title:
            jobs.append((piece.split('"')[0], html.unescape(re.sub(r"\\+u([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), title[1])).strip(), names[0] if names else None,
                         " ; ".join(re.findall(r'"name":"(.*?)"', skills[1])) if skills else ""))
    return jobs


def fetch_kaspersky():
    # Up to an empty page: the total it states includes ads it does not show.
    found = {}
    for page in range(1, 60):
        new = [job for job in parse_kaspersky(_get(KASPERSKY.format(page)).text) if job[0] not in found]
        if not new:
            break
        found.update((job[0], job) for job in new)
    if not found:
        raise RuntimeError("Kaspersky shows no vacancies: the page has changed")
    return [e for e in (_event(CAREER_SITE, "Kaspersky", number, title, town, f"https://careers.kaspersky.ru/vacancy/{number}", None, country=None,
                               skills=extract(title, skills)) for number, title, town, skills in found.values() if town and is_tech(title)) if e]


# --- Selectel -----------------------------------------------------------

def parse_selectel(page):
    out = {}
    for card in page.split('class="card card--border')[1:]:
        number = re.search(r'href="/careers/all/vacancy/(\d+)/"', card)
        title = re.search(r"<h4[^>]*>(.*?)</h4>", card, re.S)
        if number and title:
            place = _text((re.search(r'card-footer__price-value"[^>]*>(.*?)</div>', card, re.S) or ["", ""])[1])
            day = re.search(rf',{number[1]},(?:false,|true,)?"(20\d\d-\d\d-\d\dT[^"]+)"', page)
            towns = [t.strip() for t in place.split("/") if t.strip()]
            out[number[1]] = (_text(title[1]), next((t for t in towns if not russian_workplace(t)), None), russian_workplace(place), _day(day and day[1]))
    return out


def fetch_selectel():
    found = parse_selectel(_get("https://selectel.ru/careers/all/").text)
    if not found:
        raise RuntimeError("Selectel shows no vacancies: the page has changed")
    return [_event(CAREER_SITE, "Selectel", number, title, town, f"https://selectel.ru/careers/all/vacancy/{number}/", day, workplace=work,
                   skills=extract(title)) for number, (title, town, work, day) in found.items() if is_tech(title)]


# --- Huntflow -----------------------------------------------------------

# Career sites made with one recruiting service. All its companies looked at are Russian unless a town says otherwise.
HUNTFLOW = {"yclients": "YCLIENTS", "cian": "Cian", "banki": "Banki.ru", "flowwow": "Flowwow", "tripster": "Tripster", "holyweb": "Holyweb",
            "rocketdata": "RocketData", "ingos": "Ingosstrakh", "itoolabs": "ITooLabs", "querifylabs": "Querify Labs", "timeweb": "Timeweb", "ideco": "Ideco"}


def parse_huntflow(page, slug):
    """The ads inside the page's data, a list whose objects refer to other items by number."""
    data = re.search(r"__NUXT_DATA__[^>]*>(.*?)</script>", page, re.S)
    if not data:
        raise RuntimeError(f"{slug}.huntflow.io has no data in the page: it has changed")
    items, out = json.loads(data[1]), []
    for item in items:
        if isinstance(item, dict) and {"slug", "position", "city", "archived_at"} <= item.keys():
            address, title, town, closed = (items[item[k]] for k in ("slug", "position", "city", "archived_at"))
            if closed or not title or not is_tech(title):
                continue
            # "Тула (удаленная работа)", "Тула, Санкт-Петербург"
            first = re.split(r"[,(/;]", town or "")[0].strip()
            first = None if not first or russian_workplace(first) else first
            known = geo_report.locate(first) if first and cyrillic.has(first) else None
            out.append(_event(CAREER_SITE, HUNTFLOW[slug], items[item["id"]], title.strip(), first, f"https://{slug}.huntflow.io/vacancy/{address}", None,
                              country=known["country"] if known else "RU", workplace=russian_workplace(town), skills=extract(title)))
    return [e for e in out if e]


def fetch_huntflow(slug):
    return parse_huntflow(_get(f"https://{slug}.huntflow.io/").text, slug)


EMPLOYERS = {"Sber": fetch_sber, "VK": fetch_vk, "MTS": fetch_mts, "Kaspersky": fetch_kaspersky, "Selectel": fetch_selectel,
             **{name: (lambda slug=slug: fetch_huntflow(slug)) for slug, name in HUNTFLOW.items()}}


def run_employers():
    db = SessionLocal()
    try:
        return boards.ingest(db, [(CAREER_SITE, list(EMPLOYERS), lambda name: [e for e in EMPLOYERS[name]() if e])], name_of=lambda _, name: canonicalize_company(name))
    finally:
        db.close()


# --- jobs.ge ------------------------------------------------------------

JOBS_GE = "https://jobs.ge/en/?page=1&q=&cid=6&lid={}&jid="      # section 6: IT and programming
GEORGIA = {"1": "Tbilisi", "14": "Batumi", "8": "Kutaisi", "17": None, "": None}     # their number of a region: its main city
JOBS_GE_PAUSE = 5


def parse_jobs_ge(page, now=None):
    """[(number, title, company, day)]. The day comes without a year."""
    now, out = now or datetime.utcnow(), []
    for row in page.split("<tr>")[1:]:
        link = re.search(r'<a href="/en/\?view=jobs&(?:amp;)?id=(\d+)"[^>]*class="vip"[^>]*>(.*?)</a>', row, re.S)
        company = next(filter(None, map(_text, re.findall(r'<a href="/en/\?view=client[^"]*"[^>]*>(.*?)</a>', row, re.S))), None)     # the first may be a logo
        cells = [_text(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        dates = [m for m in (re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]+)", cell) for cell in cells) if m and m[2] in _ENGLISH]
        name = company or (cells[3] if len(cells) > 3 else "")
        if link and name and dates:
            day = datetime(now.year, _ENGLISH[dates[0][2]], int(dates[0][1]))
            out.append((link[1], _text(link[2]), name, day if day <= now + timedelta(days=1) else day.replace(year=now.year - 1)))
    return out


def fetch_jobs_ge():
    found = {}
    # The whole section last: it repeats the ads whose town is known by then.
    for region, town in GEORGIA.items():
        if found:
            time.sleep(JOBS_GE_PAUSE)
        for number, title, company, day in parse_jobs_ge(boards.get(JOBS_GE.format(region)).text):
            if number not in found and is_tech(title):
                found[number] = _event("jobs_ge", company, None, title, town, f"https://jobs.ge/en/?view=jobs&id={number}", day, country="GE",
                                       workplace="remote" if region == "17" else None, skills=extract(title))
    if not found:
        raise RuntimeError("jobs.ge shows no IT vacancies: the page has changed")
    return [e for e in found.values() if e]


# --- jobsearch.az -------------------------------------------------------

JOBSEARCH = "https://jobsearch.az/sitemap.xml"
_AZERI = re.compile(r"\b(proqram|sebeke|kiber|melumat|sistem|devops|informasiya)\w*")
_SHOP = re.compile(r"\badministrator\w*\b", re.I)


def worth_reading(slug):
    """The address holds the company and the title without Azerbaijani letters."""
    words = slug.replace("-", " ")
    return bool(_AZERI.search(words)) or is_tech(_SHOP.sub("", words))


def parse_jobsearch(page, url, now=None):
    for block in re.findall(r"application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            job = json.loads(block)
        except ValueError:
            continue
        if not isinstance(job, dict) or job.get("@type") != "JobPosting":
            continue
        title, company = _text(job.get("title")), _text((job.get("hiringOrganization") or {}).get("name"))
        until = _day(job.get("validThrough"))
        # "Administrator" alone runs a shop or a gym.
        if not title or not company or not is_tech(_SHOP.sub("", title) if not re.search(r"sist?em|system|network|şəbəkə|server|\bIT\b|databa", title, re.I) else title):
            return None
        if until and until < (now or datetime.utcnow()):
            return None
        address = (job.get("jobLocation") or {}).get("address") or {}
        text = plain_text(job.get("description") or "")
        return _event("jobsearch_az", company, None, title, address.get("addressLocality"), url, _day(job.get("datePosted")), country="AZ",
                      skills=extract(title, text), text=text)
    return None


def fetch_jobsearch():
    urls = [u for u in re.findall(r"<loc>(https://jobsearch\.az/vacancies/([^<]+))</loc>", _get(JOBSEARCH).text) if worth_reading(u[1])]
    if not urls:
        raise RuntimeError("the site map of jobsearch.az lists no IT vacancies: it has changed")
    events, failed = [], 0
    for url, _ in urls:
        try:
            events.append(parse_jobsearch(_get(url).text, url))
        except Exception:       # taken down since the site map was made
            failed += 1
    if failed > len(urls) / 5:
        raise RuntimeError(f"jobsearch.az did not answer for {failed} of {len(urls)} vacancies")
    return [e for e in events if e]


def _store(source, fetch):
    started = datetime.utcnow()
    geo_report.reset()
    events = fetch()
    db = SessionLocal()
    try:
        inserted, known = upsert_events(db, events, seen_at=started)
        close_stale(db, [source], started)
        db.commit()
    finally:
        db.close()
    print(f"{source}: {inserted} new ads, {known} updated.")
    return inserted, known


def run_jobs_ge():
    return _store("jobs_ge", fetch_jobs_ge)


def run_jobsearch():
    return _store("jobsearch_az", fetch_jobsearch)


if __name__ == "__main__":
    for task in (run_employers, run_jobs_ge, run_jobsearch):
        task()
