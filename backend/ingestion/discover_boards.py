"""
Find companies that publish jobs on a readable job board, and add them to boards.csv.

    python -m ingestion.discover_boards --find       # names from Common Crawl
    python -m ingestion.discover_boards --check      # ask every new board, keep those with tech jobs

Common Crawl is an open archive of the web. Its index lists every address it has
seen, and a job board's address contains the company's name on that board
(job-boards.greenhouse.io/<name>). Lever does not let Common Crawl in, so its
companies are still added by hand in companies.py.

The index is one sorted list cut into compressed blocks. The right blocks are
found by bisection over HTTP range requests, a few megabytes in all, without
the public search server, which is often overloaded.

A name alone proves nothing, so each board is asked for its jobs. Only boards
with at least MIN_JOBS tech jobs at places we can find are kept.
"""
import argparse
import csv
import gzip
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ElementTree
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import unquote

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import places  # noqa: E402
from app.places import resolve  # noqa: E402
from ingestion import ats_fetcher, boards, enterprise_fetcher, greenhouse_fetcher, japan_fetcher  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402

# Not in git: the names to check, and the answers so far, so that an
# interrupted check continues where it stopped.
FOUND = Path(__file__).with_name("boards_found.json")
CHECKED = Path(__file__).with_name("boards_checked.jsonl")
DATA = "https://data.commoncrawl.org"
MIN_JOBS = 1
AGENT = {"User-Agent": "pulsemap/0.1 (job board discovery)"}

# (vendor, start of the sorted address, where the name is)
HOSTS = (
    ("greenhouse", "io,greenhouse,boards)/", "path"),
    ("greenhouse", "io,greenhouse,job-boards)/", "path"),
    ("greenhouse", "io,greenhouse,eu,job-boards)/", "path"),
    ("ashby", "com,ashbyhq,jobs)/", "path"),
    ("recruitee", "com,recruitee,", "host"),
    ("personio", "de,personio,jobs,", "host"),
    ("personio", "com,personio,jobs,", "host"),
    ("workable", "com,workable,apply)/", "path"),
    ("teamtailor", "com,teamtailor,", "host"),
    ("bamboohr", "com,bamboohr,", "host"),
    ("breezy", "hr,breezy,", "host"),
    ("gupy", "io,gupy,", "host"),
    ("workday", "com,myworkdayjobs,", "workday"),
    ("oracle", "com,oraclecloud,", "oracle"),
    ("eightfold", "ai,eightfold,", "eightfold"),
    ("hrmos", "co,hrmos)/pages/", "hrmos"),
    ("herp", "careers,herp)/v1/", "path2"),
)
_NOT_NAMES = {"", "embed", "robots.txt", "favicon.ico", "sitemap.xml", "www", "api", "app", "assets", "static", "users", "jobs", "_next"}


def _range(session, url, start, end):
    for attempt in range(5):
        try:
            r = session.get(url, headers={"Range": f"bytes={start}-{end}"}, timeout=60)
            if r.status_code == 206:
                return r.content
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError(f"{url}: no answer")


def _blocks(session, crawl, prefix):
    """(file, offset, length) of every index block that can hold the prefix."""
    url = f"{DATA}/cc-index/collections/{crawl}/indexes/cluster.idx"
    size = int(session.head(url, timeout=60).headers["Content-Length"])
    low, high, step = 0, size, 1 << 16
    while high - low > step:
        middle = (low + high) // 2
        line = _range(session, url, middle, middle + 4000).split(b"\n")[1]
        low, high = (middle, high) if line.split(b" ")[0].decode() < prefix else (low, middle)
    out, tail, position, previous = [], b"", max(0, low - step), None
    began_inside = position > 0
    while position < size:
        chunk = tail + _range(session, url, position, min(size, position + (1 << 20)) - 1)
        position += 1 << 20
        lines = chunk.split(b"\n")
        tail = lines.pop()
        if began_inside:
            lines, began_inside = lines[1:], False      # the first line is cut
        for line in lines:
            parts = line.decode("utf8", "replace").split("\t")
            if len(parts) < 4:
                continue
            key, block = parts[0].split(" ")[0], (parts[1], int(parts[2]), int(parts[3]))
            if key >= prefix and previous and not out:
                out.append(previous)        # the prefix can begin inside the block before
            if key.startswith(prefix):
                out.append(block)
            elif key > prefix:
                return out
            previous = block
    return out


def names_in(text, prefix, where):
    """Board names in index lines: "io,greenhouse,job-boards)/acme/jobs/1 2026... {...}"."""
    names = set()
    for line in text.splitlines():
        if not line.startswith(prefix):
            continue
        rest = line[len(prefix):].split(" ")[0]
        if where == "workday":      # acme.wd5.myworkdayjobs.com/en-US/Careers/job/...
            board = re.search(r'"url": "https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/+(?:[a-z]{2}-[A-Z]{2}/+)?([\w-]+)', line)
            if board and board[3].lower() not in _NOT_NAMES | {"wday", "job", "login", "search", "robots", "sitemap"}:
                names.add("/".join(board.groups()))
            continue
        if where == "oracle":       # eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/7
            board = re.search(r'"url": "https?://([\w.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[\w-]+/sites/([\w-]+)', line, re.I)
            # "-test" and "-dev3" are copies made for trying things out.
            if board and not re.search(r"-(?:test|dev)\d*\b", board[1], re.I):
                names.add(f"{board[1].lower()}/{board[2]}")
            continue
        if where == "eightfold":    # the search wants the employer's domain, nearly always this one
            board = re.search(r'"url": "https?://([\w-]+)\.eightfold\.ai/careers', line, re.I)
            if board and "sandbox" not in board[1].lower():
                names.add(f"{board[1].lower()}/{board[1].lower()}.com")
            continue
        if where == "path2":        # herp.careers/v1/acme/...
            board = re.match(r"[\w-]+", rest)
            if board:
                names.add(board[0])
            continue
        if where == "hrmos":
            board = re.search(r'"url": "https?://hrmos\.co/pages/([\w-]+)', line)
            if board:
                names.add(board[1])
            continue
        if where == "host":
            name = re.match(r"[\w-]+", rest)
        else:
            # The sorted key is in lower case; Ashby names keep their case in the address.
            address = re.search(r'"url": "https?://[^/]+/+([^/?#"]*)', line)
            name = re.match(r"[\w.%-]+$", address[1]) if address else None
            embedded = re.search(r"[?&]for=([\w-]+)", line)
            if embedded:
                names.add(embedded[1].lower())
        if name:
            names.add(name[0])
    return {n for n in names if n.lower() not in _NOT_NAMES}


def find(crawls, hosts=HOSTS):
    session = requests.Session()
    session.headers.update(AGENT)
    found = {vendor: set() for vendor, *_ in hosts}

    def read(crawl, vendor, prefix, where, block):
        name, offset, length = block
        raw = _range(session, f"{DATA}/cc-index/collections/{crawl}/indexes/{name}", offset, offset + length - 1)
        return vendor, names_in(gzip.decompress(raw).decode("utf8", "replace"), prefix, where)

    with ThreadPoolExecutor(6) as pool:
        located = {pool.submit(_blocks, session, crawl, host[1]): (crawl, *host) for crawl in crawls for host in hosts}
        reads = []
        for done in as_completed(located):
            crawl, vendor, prefix, where = located[done]
            blocks = done.result()
            print(f"{crawl} {prefix} {len(blocks)} blocks", flush=True)
            reads += [pool.submit(read, crawl, vendor, prefix, where, b) for b in blocks]
        for done in as_completed(reads):
            vendor, names = done.result()
            found[vendor] |= names
    return {vendor: sorted(names) for vendor, names in found.items()}


def latest_crawls(n):
    return [c["id"] for c in requests.get("https://index.commoncrawl.org/collinfo.json", headers=AGENT, timeout=60).json()[:n]]


# Boards that are not one employer's: agencies and investors repost jobs of
# others, and internal or test boards repeat a company's own.
_NOT_EMPLOYERS = re.compile(r"sandbox\b|\btest\b|testboard|\bdemo\b|\btemplate\b|do not use|\binternal\b|wrapping|third[- ]?party|marketplace|"
                            r"jobgether|\bstaffing\b|\brecruit(?:ing|ment|ers)\b|\btalent (?:network|pool|community)\b|\btalents?$|\bjob board\b|"
                            r"recruit(?:go|ment)|\b(?:executive )?search (?:and|&) |executive search|\bbemanning\b|staff(?:ing)? agency|\btalent (?:group|solutions)\b|"
                            r"\bconsultoria em rh\b", re.I)
# The same, seen from their ads and not from the name: AI training gigs, "co-founder"
# offers copied into a hundred cities, and jobs at an investor's or agency's clients.
_LEFT_OUT = {("greenhouse", "agency"), ("greenhouse", "ewor"), ("ashby", "10xteam"), ("ashby", "anyone-ai"), ("ashby", "clera"),
             ("workable", "afg"), ("teamtailor", "eworgmbh"), ("teamtailor", "infotreeglobalsolutions"), ("teamtailor", "sperton"),
             ("bamboohr", "dstaffing"), ("ashby", "pear-vc"), ("ashby", "pragmatike"), ("ashby", "signalfire"),
             # Their jobs are read from Workday or Greenhouse already.
             *(("eightfold", f"{name}/{name}.com") for name in ("nvidia", "micron", "caci", "hp", "paypal", "globalfoundries", "twilio", "albemarle"))}
_EIGHTFOLD_NAMES = {"bcg/bcg.com": "BCG", "citi/citi.com": "Citi", "mm-group/mm-group.com": "MM Group", "lgcns/lgcns.com": "LG CNS", "whirlpool/whirlpool.com": "Whirlpool",
                    "bms/bms.com": "Bristol Myers Squibb", "mercadolibre/mercadolibre.com": "Mercado Libre", "telekom-growthhub/telekom-growthhub.com": "Deutsche Telekom",
                    "libertymutual/libertymutual.com": "Liberty Mutual", "corteva/corteva.com": "Corteva"}

_BEFORE_NAME = (r"^(?:(?:open |current )?jobs? (?:at|bei|en|chez)|careers? at|(?:deine |ihre )?karriere bei|trabajos en|work at|join|"
                r"(?:novas )?oportunidades(?: n[ao])?|vagas(?: grupo)?|carreiras?|trabalhe conosco|trabalhe n[ao])(?:\s+|$)")
_AFTER_NAME = (r"[\s,|:–-]*\b(?:(?:open|current) )?(?:jobs?|careers?(?: (?:page|site|opportunities))?|karriere|job board|vacancies|openings|"
               r"hiring|early careers?\b.*|campus recruiting|university recruiting|carreiras|vagas(?: tech)?)\s*$|\s*\(production\)$")
# Many Brazilian pages are headed by an invitation: "Vem pra Vivo!".
_SLOGAN = re.compile(r"[!#|]|https?:|\b(?:vem|venha|juntos|futuro|página|portal de vagas|carreira médica)\b", re.I)
# Legal forms are not part of the name people use.
_LEGAL = r"[\s,]+(?:g?mbh(?: & co\.? kg(?:aa)?)?|ag|se|b\.?v\.?|s\.?[al]\.?s?\.?|sp\.? z o\.? ?o\.?|ug|ltd\.?|limited|llc|inc\.?)$"


def clean_name(text):
    """"Jobs at Acme GmbH", "Acme Careers" and "Acme Jobs" are all Acme."""
    name, before = html.unescape(re.sub(r"\s+", " ", text or "")).strip(), None
    while name != before:
        before = name
        name = re.split(r"\s+[|–—-]\s+(?=.*\b(?:jobs?|careers?|karriere|stellen\w*|board)\b)", name, flags=re.I)[0]
        for rule in (_BEFORE_NAME, _AFTER_NAME, _LEGAL):
            name = re.sub(rule, "", name, flags=re.I).strip(" -–|,")
    return name


def _title(url):
    match = re.search(r"<title[^>]*>(.*?)</title>", boards.get(url).text, re.S)
    return match[1] if match else ""


def _greenhouse(slug):
    jobs = boards.get(greenhouse_fetcher.GREENHOUSE_URL.format(slug=slug, content="false")).json()["jobs"]
    located = [j for j in jobs if is_tech(j["title"]) and resolve((j.get("location") or {}).get("name", ""))]
    return len(located), next((j["company_name"] for j in jobs if j.get("company_name")), "")


def _recruitee(slug):
    payload = boards.get(ats_fetcher.RECRUITEE_URL.format(slug=slug)).json()
    return len(ats_fetcher.parse_recruitee(payload, slug)), next((j.get("company_name") for j in payload["offers"]), "")


def _by_page(fetch, address):
    """These boards do not name the company in their data, only on their page."""
    def ask(slug):
        jobs = len(fetch(slug))
        return jobs, _title(address.format(slug=slug)) if jobs >= MIN_JOBS else ""
    return ask


def _workable(slug):
    payload = boards.get(ats_fetcher.WORKABLE_URL.format(slug=slug).replace("?details=true", "")).json()
    return len(ats_fetcher.parse_workable(payload, slug)), payload.get("name") or ""


def _teamtailor(slug):
    xml = boards.get(ats_fetcher.TEAMTAILOR_URL.format(slug=slug)).content
    return len(ats_fetcher.parse_teamtailor(xml, slug)), ElementTree.fromstring(xml).findtext("channel/title") or ""


def _breezy(slug):
    jobs = boards.get(ats_fetcher.BREEZY_URL.format(slug=slug)).json()
    return len(ats_fetcher.parse_breezy(jobs, slug)), next((j["company"]["name"] for j in jobs if j.get("company")), "")


def _no_ad(_):
    return None, ""


def _bamboohr(slug):
    jobs = len(ats_fetcher.parse_bamboohr(boards.get(ats_fetcher.BAMBOOHR_URL.format(slug=slug)).json(), slug, _no_ad))
    return jobs, boards.get(f"https://{slug}.bamboohr.com/careers/company-info").json()["result"].get("name") or "" if jobs else ""


def _gupy(slug):
    page = ats_fetcher.gupy_page(ats_fetcher.GUPY_URL.format(slug=slug))
    return len(ats_fetcher.parse_gupy(page, slug, _no_ad)), (page.get("careerPage") or {}).get("publicationName") or ""


_COUNTRIES = {name.lower() for name, *_ in places._data()["countries"].values()} | {"uk", "usa", "deutschland", "brasil", "méxico", "españa"}
_UNIT = re.compile(r"[\s,]+(?:\([^)]*\)|(?:pvt|pte|pty|private|limited|ltd|llp|llc|l\.l\.c|n\.a|inc|corp|co|plc|gmbh|ag|srl|s\.r\.l|s\.a|sa|sas|bv|b\.v|ab|"
                   r"oy|as|glbl|kk|k\.k|s\. de r\.l\. de c\.v|s\.a\. de c\.v|international|usa|us|uk|u\.s|emea|apac|global services|holdings?|"
                   r"management company|operating company)\.?)$", re.I)


def unit_name(text):
    """"Arctic Wolf Networks India Private Limited" is Arctic Wolf Networks."""
    name, before = clean_name(re.sub(r"^(?=\S*\d)[A-Z\d_.-]+\s+(?:-\s+)?", "", text or "")), None
    while name != before:
        before = name
        name = _UNIT.sub("", name).strip(" ,-") or name
        words = name.split()
        for n in (3, 2, 1):     # a country at the end is a branch
            if len(" ".join(words[:-n])) > 3 and " ".join(words[-n:]).lower() in _COUNTRIES:
                name = " ".join(words[:-n]).strip(" ,-")
                break
    return name


def _workday_name(tenant, base, postings):
    """
    The employer, from the ads: a page of Workday does not name it. An ad names
    the legal unit ("103 Southern Energy Homes Inc."), which is accepted when it
    resembles the address, or when the ads agree.
    """
    names = []
    for posting in postings[:3]:
        unit = (boards.get(base + posting["externalPath"]).json().get("hiringOrganization") or {}).get("name") or ""
        name = unit_name(unit)
        names.append("" if name.lower() in _COUNTRIES or "default company" in name.lower() else name)
    # What the units have in common: "Cisco Internetworking" and "Cisco Systems" are Cisco.
    common = os.path.commonprefix([n.lower().split() for n in names])
    if len(names) == 3 and common and len(" ".join(common)) > 2 and common != ["the"]:
        names.insert(0, " ".join(names[0].split()[:len(common)]).strip(" ,-&"))
    plain = re.sub(r"\W|_", "", tenant.lower())
    for name in names:
        words = re.findall(r"\w+", name.lower())
        if words and ("".join(words).startswith(plain[:5]) or (len(words[0]) > 3 and words[0] in plain) or
                      (len(words) > 2 and plain.startswith("".join(w[0] for w in words)))):
            return name
    return names[1] if len(names) == 4 and len(set(names)) == 1 else ""


def _workday(slug):
    """Tech jobs are estimated from the first page; reading a shop chain to the end would take hundreds."""
    tenant, server, site = slug.split("/")
    base = f"https://{tenant}.{server}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"
    page = boards.get(f"{base}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}).json()
    postings, total = page.get("jobPostings") or [], page.get("total") or 0
    tech = sum(is_tech(p.get("title")) for p in postings)
    # Of at least one ad in seven, or a small board: the rest costs more requests than it gives jobs.
    if tech < 1 or (total > 60 and tech / len(postings) < 0.15):
        return 0, ""
    name = _workday_name(tenant, base, [p for p in postings if p.get("externalPath")])
    return (round(total * tech / len(postings)), name) if name else (0, "")


def _worth_reading(jobs, total, page):
    """Tech jobs expected, or 0 where they are so rare that reading the list costs more than it gives."""
    if not jobs or (total > page > 50 and jobs < 3) or (page < 50 and total > 5000 and jobs < 4):
        return 0
    return jobs if total <= page else round(total * jobs / page)


_ORACLE_DOORS = {"cx", "jobsearch"}
# Many sites are called "Candidate Experience site", the name Oracle gives a new one.
# These employers were recognised by the text of their ads; others without a name are left out.
_ORACLE_NAMES = {
    "edel": "Fortinet", "hccz": "Pearson", "ejis": "Mount Sinai", "egvv": "Office Depot", "fa-evjm-saasfaprod1": "Ali & Sons", "edyo": "UGS",
    "fa-exdu-saasfaprod1": "Daimler Truck", "eevd": "Hearst", "elij": "Spire Healthcare", "fa-eoic-saasfaprod1": "Hermès", "ebet": "Compare the Market",
    "eoja": "Hansen Technologies", "fa-emad-saasfaprod1": "Majesco", "ekcm": "Indiana University Health", "ekpl": "Glaukos", "ebhu": "Cetera Financial Group",
    "fa-eqwz-saasfaprod1": "Grupo Coppel", "ehpv": "DP World", "eigx": "Sally Beauty", "fa-euwp-saasfaprod1": "Mayo Clinic", "elhe": "Idaho National Laboratory",
    "efds": "Ford", "fa-epuh-saasfaprod1": "Yanfeng", "fa-espx-saasfaprod1": "Cummins", "epuc": "Petronas", "ebqb": "BDO USA", "ehaa": "Canadian Natural Resources",
    "ekbq": "Schroders", "ejia": "S&C Electric", "egmk": "Calderys", "epej": "The Church of Jesus Christ of Latter-day Saints", "fa-epjs-saasfaprod1": "JPMorgan Chase",
    "fa-evwi-saasfaprod1": "Virgin Media O2", "ehif": "Wood", "etyy": "Kulicke & Soffa", "fa-etvl-saasfaprod1": "Zensar", "ehjd": "First Abu Dhabi Bank",
    "fa-emdc-saasfaprod1": "Sodiaal", "fa-epmr-saasfaprod1": "Sodiaal", "ecge": "Blue Shield of California", "fa-ewca-saasfaprod1": "University of Maine System",
    "fa-etnf-saasfaprod1": "UChicago Medicine", "fa-euud-saasfaprod1": "Management & Training Corporation", "ehik": "Arqiva", "epvw": "Interbank", "iaheme": "Ascendion",
    "edzz": "University of Birmingham", "eicl": "Carnival", "ekif": "Gulf Drilling International", "ekmu": "Fife Council",
    "ekov": "Historic Environment Scotland", "ekze": "DePaul University", "emer": "Universidad Europea", "enpk": "Miral Experiences",
    "eoce": "Suffolk County Council", "eoko": "Entertainment Partners", "ewal": "Texas Woman's University", "fa-elhu-saasfaprod1": "Polyglass",
    "fa-eqec-saasfaprod1": "St. Peter's Health", "fa-eqid-saasfaprod1": "Marks & Spencer", "fa-esmz-saasfaprod1": "Silver Fern Farms", "fa-eurt-saasfaprod1": "Heirs Energies",
    "fa-evup-saasfaprod1": "Howden", "fa-ewjt-saasfaprod1": "EXL", "fa-ewmy-saasfaprod1": "Verisk", "fa-exrr-saasfaprod1": "Structure Tone",
    "hcib": "Hill International", "hckd": "Molina Healthcare", "hcmn": "MUFG Pension & Market Services", "hcnh": "Motherson",
    "hcrw": "Chartwell", "hctz": "onsemi", "hcug": "Curia", "hcwt": "DENSO",
    "hdhy": "Aperam", "hdpc": "Goldman Sachs", "iabeey": "Ajman University", "iacrgs": "Aeroporti di Roma",
    "icbpjb": "Lazard",
}
_ORACLE_SITE = re.compile(
    r"(?:^|[\s,:|–-]+)(?:\(?\b(?:external|internal|candidate(?: experience)?(?: site)?|career(?:s)?(?: (?:site|sites|section|portal|website|center|page|opportunities))?|"
    r"job (?:opportunities|listings?|portal|board|search)(?: - global)?|recruitment(?: team)?|temp|new|human resources|all functions|all jobs|campus|interns?(?:hip)?|site|"
    r"experienced hires|staff positions|employment|en|us|u\.s\.|usa|global|ground staff|transitional|minimal|minimal template|all|main|version)\)?)\s*$|®\s*$", re.I)
_NO_NAME = re.compile(r"^(?:page not found|search jobs?|jobs?|careers?|experienced professionals|our|global|external|schools|church|ms|llp|dc|new|home|default|generic|plus|enterprise wide|"
                      r"apac/emea|students?|professionals?|.{0,1})$", re.I)


def oracle_name(title, slug):
    known = _ORACLE_NAMES.get(slug.split(".")[0])
    if known:
        return known
    # The title is written for a script: "Cozen O\\'Connor", "Texas Woman\\u2019s".
    title = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), title or "").replace("\\", "").replace("_", " ")
    name, before = clean_name(re.sub(r"^\s*(?:careers? \||job search \||job listings at|check out|jobs @|trabaja en|sitio de oportunidades(?: empleo)?|portal de empleo\W*)\s*", "", title, flags=re.I)), None
    while name != before:
        before = name
        name = clean_name(_ORACLE_SITE.sub("", name))
    return "" if _NO_NAME.match(name) else name


def _oracle(slug):
    first, total = enterprise_fetcher.oracle_page(slug)
    jobs = 0 if total > 10_000 else _worth_reading(len(enterprise_fetcher.parse_oracle(first, slug)), total, enterprise_fetcher.ORACLE_PAGE)
    host, site = slug.split("/")
    return jobs, _title(f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}") if jobs else ""


def _eightfold(slug):
    tenant, _ = slug.split("/")
    if not enterprise_fetcher.eightfold_open(tenant):
        return 0, ""
    page = enterprise_fetcher.eightfold_search(slug)
    first, total = page(0)
    if total > 20:      # ten jobs are few to judge by
        first = first + page(total // 20 * 10)[0]
    jobs = _worth_reading(len(enterprise_fetcher.parse_eightfold(first, slug)), total, max(10, len(first)))
    return jobs, _title(f"https://{tenant}.eightfold.ai/careers") if jobs else ""


def _hrmos(slug):
    page = boards.get(japan_fetcher.LIST.format(slug=slug, page=1)).text
    return len(japan_fetcher.parse_hrmos(japan_fetcher.cards(page), slug)), japan_fetcher.company_name(page)


def _herp(slug):
    page = boards.get(f"{japan_fetcher.HERP}/v1/{slug}").text
    return len(japan_fetcher.herp_titles(page, slug)), japan_fetcher.company_name(page)


# vendor -> slug -> (tech jobs, company name)
ASK = {
    "greenhouse": _greenhouse, "recruitee": _recruitee, "workable": _workable, "teamtailor": _teamtailor, "breezy": _breezy,
    "bamboohr": _bamboohr, "gupy": _gupy, "workday": _workday, "oracle": _oracle, "eightfold": _eightfold, "hrmos": _hrmos, "herp": _herp,
    "ashby": _by_page(ats_fetcher.fetch_ashby, "https://jobs.ashbyhq.com/{slug}"),
    "personio": _by_page(ats_fetcher.fetch_personio, "https://{slug}.jobs.personio.de/"),
}


def check(found):
    """[(vendor, slug, name, jobs)] of the boards worth reading, and how the rest answered."""
    chosen = {(vendor, slug.lower()) for vendor in boards.CHOSEN for slug in boards.slugs_of(vendor)}
    answers = {}
    if CHECKED.is_file():
        for line in CHECKED.read_text(encoding="utf8").splitlines():
            try:
                vendor, slug, jobs, name = json.loads(line)
            except ValueError:      # two checks wrote at once: that board is asked again
                continue
            answers[vendor, slug] = jobs, name
    asked = {(vendor, slug.lower()) for vendor, slug in answers} | chosen
    ask = []
    for vendor, slugs in found.items():
        # "Acme" and "acme" are one board.
        unique = {slug.lower(): slug for slug in slugs}
        if vendor == "oracle":      # "CX" and "jobsearch" lead to an employer's main site, which has a number or a name
            named = {low.split("/")[0] for low in unique if low.split("/")[1] not in _ORACLE_DOORS}
            unique = {low: slug for low, slug in unique.items() if low.split("/")[1] not in _ORACLE_DOORS or low.split("/")[0] not in named}
        ask.append((vendor, [s for low, s in unique.items() if (vendor, low) not in asked], ASK[vendor]))
    with CHECKED.open("a", encoding="utf8", buffering=1) as log:
        for n, (vendor, slug, answer, error) in enumerate(boards.read_all(ask), 1):
            status = getattr(getattr(error, "response", None), "status_code", type(error).__name__)
            jobs, name = answers[vendor, slug] = (f"HTTP {status}", "") if error else answer
            if not error or status in (403, 404, 410):      # others may answer next time
                log.write(json.dumps([vendor, slug, jobs, name]) + "\n")
            if n % 1000 == 0:
                print(f"{time.strftime('%X')} {n} asked", flush=True)
    good, rest = [], Counter()
    for (vendor, slug), (jobs, name) in answers.items():
        name = oracle_name(name, slug) if vendor == "oracle" else _EIGHTFOLD_NAMES.get(slug) or clean_name(name)
        if vendor in ("hrmos", "herp"):
            name = japan_fetcher.tidy(name, slug)
        if vendor == "oracle" and not name and jobs:
            rest["oracle: no name"] += 1
            continue
        if not name or len(name) > 80 or (vendor == "gupy" and _SLOGAN.search(name)):
            name = clean_name(unquote(slug).replace("-", " ").title()) or slug
        if isinstance(jobs, str):
            rest[f"{vendor}: {jobs}"] += 1
        elif jobs < MIN_JOBS:
            rest[f"{vendor}: no tech jobs"] += 1
        elif (vendor, slug.lower()) in _LEFT_OUT or _NOT_EMPLOYERS.search(name):
            rest[f"{vendor}: not an employer"] += 1
        else:
            good.append((vendor, slug, name, jobs))
    # A company on HRMOS can have an address with a number as well as one with its name.
    named = {row[2] for row in good if row[0] == "hrmos" and not row[1].isdigit()}
    good = [row for row in good if not (row[0] == "hrmos" and row[1].isdigit() and (row[2] in named or row[1] == "944064884658679809"))]
    # An employer's other sites repeat its jobs: only the largest is read.
    largest = {}
    for row in good:
        if row[0] in ("workday", "oracle"):
            tenant = row[1].split("/")[0]
            largest[tenant] = max(row, largest.get(tenant, row), key=lambda r: r[3])
    good = [row for row in good if row[0] not in ("workday", "oracle") or largest[row[1].split("/")[0]] is row]
    return good, rest


def save(rows):
    """Add to boards.csv. Existing lines stay: a board that is empty today may hire tomorrow."""
    stored = {}
    if boards.BOARDS_FILE.is_file():
        with boards.BOARDS_FILE.open(encoding="utf8", newline="") as file:
            stored = {(r["vendor"], r["slug"]): r["name"] for r in csv.DictReader(file)}
    stored.update({(vendor, slug): name for vendor, slug, name, _ in rows})
    with boards.BOARDS_FILE.open("w", encoding="utf8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("vendor", "slug", "name"))
        writer.writerows((*key, stored[key]) for key in sorted(stored, key=lambda k: (k[0], k[1].lower())))
    return len(stored)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--find", action="store_true")
    parser.add_argument("--crawls", type=int, default=3, help="how many of the latest monthly crawls to read")
    parser.add_argument("--vendors", nargs="+", help="only these")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.find:
        found = find(latest_crawls(args.crawls), [h for h in HOSTS if not args.vendors or h[0] in args.vendors])
        if FOUND.is_file():
            found = {**json.loads(FOUND.read_text(encoding="utf8")), **found}
        FOUND.write_text(json.dumps(found), encoding="utf8")
        print({vendor: len(names) for vendor, names in found.items()})
    if args.check:
        found = json.loads(FOUND.read_text(encoding="utf8"))
        rows, rest = check({v: names for v, names in found.items() if v in (args.vendors or ASK)})
        print(f"{len(rows)} boards with {sum(r[3] for r in rows)} tech jobs, {save(rows)} in the file now")
        for reason, n in rest.most_common():
            print(f"  {n:5}  {reason}")
        print("largest:", ", ".join(f"{r[2]} ({r[3]})" for r in sorted(rows, key=lambda r: -r[3])[:60]))


if __name__ == "__main__":
    main()
