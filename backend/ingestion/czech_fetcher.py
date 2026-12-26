"""
Tech jobs in Czechia, from the public employment service.

The Labour Office publishes every vacancy reported to it as open data, one
JSON file a day, free of any rights
(data.mpsv.cz/web/data/podminky-uziti). Jobs are taken by their occupation
code (CZ-ISCO), so a title in any language counts.

The file is 180 MB and also names contact persons. It is read as a stream,
and nothing of those persons is kept.

    python -m ingestion.czech_fetcher
"""
import codecs
import hashlib
import json
import os
import re
import sys
from datetime import datetime

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import canonicalize_company  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.skills import extract  # noqa: E402
from ingestion import boards, geo_report  # noqa: E402
from ingestion.close_stale import close_stale  # noqa: E402
from ingestion.details import salary  # noqa: E402
from ingestion.upsert import upsert_events  # noqa: E402

FILES = "https://data.mpsv.cz/od/soubory"
JOBS, TOWNS = f"{FILES}/volna-mista/volna-mista.json", f"{FILES}/ciselniky/obce.json"
AD = "https://up.gov.cz/volna-mista-v-cr#/volna-mista-detail/{id}"
SOURCE = "mpsv_cz"
# ICT specialists, ICT technicians, heads of ICT.
OCCUPATIONS = ("25", "351", "133")
AT_LEAST = 10_000       # vacancies of every trade in a complete file


def items(chunks):
    """The objects of {"polozky": [...]}, one at a time, from pieces of the file."""
    decode, parse = codecs.getincrementaldecoder("utf-8-sig")().decode, json.JSONDecoder().raw_decode
    text, inside = "", False
    for chunk in chunks:
        text += decode(chunk)
        if not inside:
            start = text.find("[")
            if start < 0:
                continue
            text, inside = text[start + 1:], True
        at = 0
        while True:
            while at < len(text) and text[at] in " \r\n\t,":
                at += 1
            if text[at:at + 1] == "]":
                return
            try:
                item, at = parse(text, at)
            except ValueError:      # the rest of it is in the next piece
                break
            yield item
        text = text[at:]
    raise RuntimeError("the Czech file ends in the middle")


_LEGAL = re.compile(r"[\s,]*(?:\((?:Czech Republic|Czech|CZ|ČR)\)|\b(?:Czech Republic|CZ|ČR)(?=[\s,]*$)|\b(?:spol\. s ?r\. ?o\.|s\. ?r\. ?o\.|a\. ?s\.|"
                    r"k\. ?s\.|v\. ?o\. ?s\.|z\. ?s\.|o\. ?p\. ?s\.|s\. ?p\.|SE)|(?:[-–] )?(?:odštěpný závod|organizační složka|\bo\. ?z\.).*)[\s,]*$", re.I)


def employer(name):
    """"SAP ČR, spol. s r.o." is the SAP of the other boards."""
    short = None
    while short != name:
        short, name = name, _LEGAL.sub("", name).strip(" ,-–") or name
    return canonicalize_company(name)


def is_it(item):
    return str((item.get("profeseCzIsco") or {}).get("id")).split("/")[-1].startswith(OCCUPATIONS)


def _town(item, towns):
    at = item.get("mistoVykonuPrace") or {}
    place = at.get("obec") or next((((p or {}).get("adresa") or {}).get("obec") for p in at.get("pracoviste") or []), None)
    return towns.get((place or {}).get("id"))


def parse(item, towns):
    title = ((item.get("pozadovanaProfese") or {}).get("cs") or "").strip()
    company = employer((item.get("zamestnavatel") or {}).get("nazev") or "")
    if not title or not company:
        return None
    town = _town(item, towns)
    place = geo_report.locate(town, "CZ") if town else None
    place = place or geo_report.locate("Czechia", "CZ")
    if not place:
        return None
    text = (item.get("upresnujiciInformace") or {}).get("cs") or ""
    monthly = (item.get("typMzdy") or {}).get("id") == "TypMzdy/mesic"
    low, high = item.get("mesicniMzdaOd"), item.get("mesicniMzdaDo")
    return {
        "kind": "hiring", "company": company, "title": title, "city": town, **place,
        "event_date": datetime.fromisoformat(item["datumVlozeni"][:19]), "source_name": SOURCE,
        "source_url": AD.format(id=item["portalId"]), "confidence": "high", "raw_snippet": None,
        "skills": extract(title, text),
        # Not its "text": it often names the contact person with a telephone number.
        "dedupe_key": hashlib.sha256(f"{SOURCE}:{item['portalId']}".encode()).hexdigest(),
        **(salary(low, high or low, "CZK", "month") if monthly and low else {}),
    }


def fetch_all(get=requests.get):
    headers = {"User-Agent": boards.AGENT}
    answer = get(TOWNS, headers=headers, timeout=60)
    answer.raise_for_status()
    towns = {t["id"]: t["nazev"]["cs"] for t in answer.json()["polozky"]}
    answer = get(JOBS, headers=headers, timeout=120, stream=True)
    answer.raise_for_status()
    seen, found = 0, []
    for item in items(answer.iter_content(1 << 20)):
        seen += 1
        if is_it(item):
            found.append(item)
    if seen < AT_LEAST:
        raise RuntimeError(f"only {seen} Czech vacancies of every trade: the file is not complete")
    return found, towns


def run():
    started = datetime.utcnow()
    geo_report.reset()
    found, towns = fetch_all()
    db = SessionLocal()
    try:
        inserted, skipped = upsert_events(db, [e for e in (parse(i, towns) for i in found) if e], seen_at=started)
        close_stale(db, [SOURCE], started)
        db.commit()
    finally:
        db.close()
    geo_report.print_summary()
    print(f"Czechia: {inserted} new ads, {skipped} updated.")
    return inserted, skipped


if __name__ == "__main__":
    run()
