"""
Career sites of employers in Japan on HRMOS and HERP.

Greenhouse and Workday show Japan mostly through foreign companies. HRMOS and
HERP are what Japanese ones use: large employers the first, start-ups the second.

HERP lists the titles only. Date, address and text are on the ad's own page,
which is read once, see KNOWN.

HRMOS lists the title and the address of the workplace, but does not say when
a job was posted. The jobs of a company that is read for
the first time therefore get no date: today's would present years-old ads as
new. A job that appears later is dated by the day it was first seen.
"""
import html
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import japanese  # noqa: E402
from app.places import Place  # noqa: E402
from app.skills import extract  # noqa: E402
from ingestion import boards, geo_report  # noqa: E402
from ingestion.ats_fetcher import _dedupe_key, _parse_date  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402

HERP = "https://herp.careers"
LIST = "https://hrmos.co/pages/{slug}/jobs?page={page}"
PER_PAGE = 100
# Filled in by enterprise_fetcher.run:
SEEN = set()        # HRMOS companies read before
KNOWN = {}          # dedupe key -> what is stored of a HERP ad whose page has been read

_CARD = re.compile(r'<li class="pg-list-cassette[^>]*>\s*<a href="https://hrmos\.co/pages/[\w-]+/jobs/([\w-]+)"(.*?)</a>\s*</li>', re.S)


def _text(pattern, markup):
    found = re.search(pattern, markup, re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", found[1]))).strip() if found else ""


# Companies known abroad under a name in Latin letters.
IN_LATIN = {
    "canon": "Canon", "toshiba": "Toshiba", "mhi": "Mitsubishi Heavy Industries", "tel": "Tokyo Electron", "capcom": "Capcom", "gamefreak": "Game Freak",
    "bandainamcostudios": "Bandai Namco Studios", "cygames": "Cygames", "cyberagent-group": "CyberAgent", "moneyforward": "Money Forward", "sharp": "Sharp",
    "panasonic": "Panasonic", "horiba": "HORIBA", "advantest": "Advantest", "kmi-career": "Konica Minolta", "toyota-tsusho-grp": "Toyota Tsusho",
    "asahi-kasei": "Asahi Kasei", "shiseido": "Shiseido", "fujielectric": "Fuji Electric", "kubota-group": "Kubota", "aisincareer": "Aisin", "huawei": "Huawei Japan",
    "fpt-japan": "FPT Japan", "nesic": "NEC Networks & System Integration", "nec-fielding": "NEC Fielding", "nttd-group": "NTT DATA", "nttdmse": "NTT DATA MSE",
    "nttcom0033": "NTT Docomo Business", "mesw": "Mitsubishi Electric Software", "ogis-ri": "OGIS-RI", "jgc": "JGC", "kakakucom": "Kakaku.com", "raksul": "Raksul",
    "gmo": "GMO Internet Group", "goinc": "GO", "timee": "Timee", "dwango": "Dwango", "smaregi": "Smaregi", "pkshatech": "PKSHA Technology", "andpad": "ANDPAD",
    "misumi": "MISUMI", "densotechno": "Denso Techno", "wealthnavi": "WealthNavi", "brainpad": "BrainPad", "dg-group": "Digital Garage", "medley": "Medley",
    "nscareer": "Nintendo Systems", "digitalsaiyo": "Digital Agency of Japan", "denacareer": "DeNA", "tier4": "TIER IV", "istellartech": "Interstellar Technologies",
    "arkedgespace": "ArkEdge Space", "govtechtokyo": "GovTech Tokyo", "gifteegroup": "giftee", "nikkei": "Nikkei", "findy": "Findy", "powerx": "PowerX", "bitkeyinc": "Bitkey",
    "aktskgames": "Akatsuki Games", "jera": "JERA", "line-works": "LINE WORKS", "unext": "U-NEXT", "u-nextholdings": "U-NEXT HOLDINGS", "ablic": "ABLIC", "visional": "Visional",
}


def tidy(name, slug):
    """"ＴＩＳＩ" in wide letters is TISI; "NTTデータ国内グループ 採用事務局" is not the hiring office."""
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"\s*(?:株式会社|有限会社|合同会社|\(株\))\s*", " ", name)
    name = re.sub(r"\s*(?:\(.*\)?|(?:合同)?(?:キャリア)?採用(?:事務局|サイト|情報|ページ)|の全ての.*)\s*$", "", name)
    return IN_LATIN.get(slug) or name.strip()


def company_name(page):
    """"エイブリック株式会社" without the legal form."""
    name = _text(r'<h1 class="sg-corporate-name">(.*?)</h1>', page) or _text(r"<title>(.*?) の全ての求人一覧", page)
    name = re.sub(r"\s*(?:すべての)?(?:求人|募集)(?:情報)?一覧$", "", name)
    return re.sub(r"\s*(?:株式会社|有限会社|合同会社|\(株\)|（株）)\s*", " ", name).strip()


def cards(page):
    """[(id, title, address)]"""
    return [(job, _text(r"<h2>(.*?)</h2>", card), _text(r'sg-tag-location">(.*?)</li>', card)) for job, card in _CARD.findall(page)]


def _where(address, title):
    """(wording, place). An ad without an address often names the city in its title: "【福岡】...", "..._東京"."""
    for text in (address, title):
        found = japanese.locate(text)
        if found:
            name, lat, lon, precision = found
            return name, geo_report.found(Place(lat, lon, None, "JP", precision))
    for text in (address, *re.findall(r"【([^】]{2,8})】|[_/／]\s*(\w{2,4})\s*$", title)):
        text = "".join(text).strip()
        place = geo_report.locate(text, "JP") if text else None
        if place and place["location_precision"] == "city":
            return text, place
    return "Japan", geo_report.locate("Japan")


def parse_hrmos(jobs, slug, now=None):
    out = []
    for job, title, address in jobs:
        if not is_tech(title):
            continue
        city, place = _where(address, title)
        out.append({
            "kind": "hiring", "company": boards.display_name("hrmos", slug), "title": title[:300], "city": city, **place,
            "event_date": (now or datetime.now(timezone.utc)) if slug in SEEN else None,
            "source_name": "hrmos", "source_url": f"https://hrmos.co/pages/{slug}/jobs/{job}", "confidence": "high",
            "raw_snippet": address[:300] or city,
            "workplace": "remote" if re.search(r"フルリモート|完全在宅|フル在宅", title) else None,
            "skills": extract(title) or None, "dedupe_key": _dedupe_key("hrmos", f"{slug}:{job}"),
        })
    return out


def fetch_hrmos(slug):
    jobs, page = {}, 1
    while True:
        found = cards(boards.get(LIST.format(slug=slug, page=page)).text)
        fresh = {job[0]: job for job in found if job[0] not in jobs}
        jobs.update(fresh)
        if len(found) < PER_PAGE or not fresh:
            return parse_hrmos(jobs.values(), slug)
        page += 1


def herp_titles(page, slug):
    """{address of the ad: title}"""
    links = re.findall(rf'<a[^>]*href="(/v1/{re.escape(slug)}/[\w-]{{12}})"[^>]*>(.*?)</a>', page, re.S)
    return {address: title for address, title in ((a, _text("(.*)", markup)) for a, markup in links) if is_tech(title)}


def read_herp(page):
    """(date, place wording, place, skills, workplace, text) of an ad."""
    ad = json.loads(re.search(r'<script[^>]*ld\+json[^>]*>(.*?)</script>', page, re.S)[1])
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(ad.get("description") or "")))
    # The part about the workplace; an address elsewhere can be of a customer.
    at = text.find("勤務地")
    city, place = _where(text[at:at + 400] if at >= 0 else "", ad.get("title") or "")
    remote = "remote" if re.search(r"フルリモート(?!不可)", text) else None
    return _parse_date(ad.get("datePosted")), city, place, extract(ad.get("title") or "", text), remote, text


def fetch_herp(slug):
    out = []
    for address, title in herp_titles(boards.get(f"{HERP}/v1/{slug}").text, slug).items():
        key = _dedupe_key("herp", address)
        if key not in KNOWN:
            date, city, place, skills, workplace, text = read_herp(boards.get(HERP + address).text)
            KNOWN[key] = {"event_date": date, "city": city, **place, "skills": skills, "workplace": workplace, "text": text}
        out.append({"kind": "hiring", "company": boards.display_name("herp", slug), "title": title[:300], "source_name": "herp",
                    "source_url": HERP + address, "confidence": "high", "raw_snippet": KNOWN[key]["city"], "dedupe_key": key, **KNOWN[key]})
    return out
