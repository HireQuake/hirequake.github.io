"""
Collective dismissals in Quebec, Canada: what WARN notices are for the US.

An employer dismissing ten or more people there must tell the ministry of
labour, which publishes the notices once a month as a PDF. No other province
publishes them by employer.

    python -m ingestion.quebec_fetcher
"""
import hashlib
import io
import os
import re
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.places import resolve  # noqa: E402
from ingestion import boards  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402

PAGE = "https://www.quebec.ca/gouvernement/ministere/emploi-solidarite-sociale/publications"
SOURCE = "quebec_notices"
_LIST = re.compile(r'href="([^"]*LI_licenciement-collectif_(\d{4}-\d{2})[^"]*\.pdf)"')
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
_REGION = re.compile(r"(\d{2})-\D")
_NOT_ROWS = re.compile(r"Nombre d['’]avis|Liste des avis|Avis de licenciement re|Nbre de|Employeurs|Date du")
# The main town of each region, for an address whose town is not known.
REGIONS = {"01": "Rimouski", "02": "Saguenay", "03": "Québec", "04": "Trois-Rivières", "05": "Sherbrooke", "06": "Montréal",
           "07": "Gatineau", "08": "Rouyn-Noranda", "09": "Sept-Îles", "10": "Chibougamau", "11": "Gaspé", "12": "Lévis",
           "13": "Laval", "14": "Joliette", "15": "Saint-Jérôme", "16": "Longueuil", "17": "Drummondville"}


def _lines(words):
    """Words of a page as lines, from top to bottom."""
    lines = []
    for word in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(lines[-1][0]["top"] - word["top"]) < 4:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def rows(pages):
    """
    {employer, date, people, region} per notice, from the words of each page.

    The first column holds name, register number and address, over several
    lines. A line with two dates begins a notice.
    """
    region, current = None, None
    for words in pages:
        current = None      # a notice is never continued on the next page
        for line in _lines(words):
            text = " ".join(w["text"] for w in line)
            dates = [w for w in line if _DATE.match(w["text"])]
            if _REGION.match(text) and not dates:
                region, current = text[:2], None
            elif _NOT_ROWS.search(text):
                current = None
            elif len(dates) >= 2 and dates[0]["x0"] > 200:
                people = next((w["text"] for w in line if w["x0"] > dates[1]["x1"] and w["text"].isdigit()), None)
                current = {"employer": "", "date": dates[0]["text"], "people": int(people) if people else None, "region": region,
                           "edge": dates[0]["x0"]}
                yield current
            if current:
                part = " ".join(w["text"] for w in line if w["x1"] < current["edge"] - 1)
                current["employer"] = f"{current['employer']} {part}".strip()


def _in_quebec(name):
    # "Québec" alone is the province.
    place = resolve("Québec City, Quebec" if name == "Québec" else f"{name.replace('St-', 'Saint-').replace('Ste-', 'Sainte-')}, Quebec", "CA")
    return place if place and place.country == "CA" and place.as_event()["location_precision"] == "city" else None


def locate(address, region):
    """The town ends the address: "1400 Rue Manouane Chicoutimi"."""
    words = address.split()
    best = None
    for n in range(1, min(4, len(words) - 1) + 1):
        name = " ".join(words[-n:])
        place = _in_quebec(name) if name[0].isupper() and not re.search(r"\d", name) else None
        # "Est Montréal" is found too, and is no more than "Montréal".
        if place and (not best or (place.lat, place.lon) != (best[1].lat, best[1].lon)):
            best = name, place
    if best:
        return best[0], best[1].as_event()
    town = REGIONS.get(region)
    place = town and _in_quebec(town)
    if place:
        return town, {**place.as_event(), "location_precision": "county"}
    place = resolve("Quebec", "CA")
    return (None, place.as_event()) if place else (None, None)


def parse(row, url):
    # The number of the business register stands between name and address.
    parts = re.split(r"\s\d{10,11}\s", row["employer"] + " ", maxsplit=1)
    if len(parts) < 2:      # sometimes it is missing: then at the number of the house
        parts = re.split(r"\s(?=\d+[,\s])", row["employer"], maxsplit=1)
    if len(parts) < 2:
        return None
    # "(Québec Linge)" is another name of the same company.
    company = canonicalize_company(re.sub(r"\s*\([^)]*\)\s*$", "", parts[0]).strip())
    town, place = locate(parts[1].strip(), row["region"])
    if not company or not place:
        return None
    key = f"{SOURCE}:{company}:{row['date']}:{row['people']}:{parts[1].strip()}"
    return {
        "kind": "layoff", "company": company, "headcount": row["people"],
        "title": f"Collective dismissal notice: {row['people']} employees" if row["people"] else "Collective dismissal notice",
        "city": f"{town}, Quebec" if town else "Quebec", **place, "event_date": datetime.strptime(row["date"], "%Y-%m-%d"),
        "source_name": SOURCE, "source_url": url, "confidence": "high", "raw_snippet": None,
        "dedupe_key": hashlib.sha256(key.encode()).hexdigest(),
    }


def read_pdf(content):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return list(rows([page.extract_words() for page in pdf.pages]))


def run():
    lists = {month: url for url, month in _LIST.findall(boards.get(PAGE).text)}
    if not lists:
        raise RuntimeError("no lists on the page of the ministry: its layout has probably changed")
    events, notices = [], 0
    for month, url in sorted(lists.items(), reverse=True)[:13]:
        found = read_pdf(boards.get(url, timeout=60).content)
        if not found:
            raise RuntimeError(f"no notices in the list of {month}: its layout has probably changed")
        notices += len(found)
        events += [e for e in (parse(row, url) for row in found) if e]
        time.sleep(0.5)
    db = SessionLocal()
    try:
        inserted, skipped = upsert_events(db, events)
        db.commit()
    finally:
        db.close()
    print(f"Quebec: {inserted} new notices, {skipped} known; {notices - len(events)} of {notices} could not be read.")
    return inserted, skipped


if __name__ == "__main__":
    run()
