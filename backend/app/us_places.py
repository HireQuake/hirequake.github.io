"""
Offline US gazetteer: every place of 500+ people and every county.

WARN filings come from Midland, Laredo and Waxahachie far more often than
from tech hubs. The hub table in geocode.py matches by *substring* and knows
nothing about states, which on Texas's real export put Paris, TX in France,
Athens, TX in Greece and Arlington, TX in Virginia, and dropped more than
half of the rest onto the centre of the state.

Here the state is always known, so lookups are exact: (state, place) ->
coordinates. No network, no rate limit, no API key.

Data: GeoNames (CC BY 4.0) for places, US Census via us-atlas for counties.
"""
import gzip
import json
import os
import re
import unicodedata
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(__file__), "us_places.json.gz")

_ABBREVIATIONS = {"ft": "fort", "st": "saint", "ste": "sainte", "mt": "mount",
                  "n": "north", "s": "south", "e": "east", "w": "west"}

# Spellings that real filings use and no gazetteer lists.
_ALIASES = {
    ("TX", "dfw airport"): "dallas fort worth international airport",
    ("TX", "corpus ch"): "corpus christi",
    ("CA", "la"): "los angeles",
    ("CA", "sf"): "san francisco",
    ("CA", "south sf"): "south san francisco",
    ("NY", "nyc"): "new york city",
    ("NY", "new york"): "new york city",
}
_EXTRA = {("TX", "dallas fort worth international airport"): (32.8998, -97.0403)}


@lru_cache(maxsize=1)
def _data():
    with gzip.open(_PATH, "rt", encoding="utf-8") as f:
        return json.load(f)


def normalise_place(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name or "")).lower()
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\(.*?\)", " ", text).replace("'", "")
    words = re.sub(r"[^a-z0-9]+", " ", text).split()
    return " ".join(_ABBREVIATIONS.get(w, w) for w in words)


def locate(place: str, state: str):
    """(lat, lon, "city" | "county") for a place in a known state, or None."""
    state = (state or "").strip().upper()
    raw = normalise_place(place)
    if not raw or not state:
        return None

    is_county = bool(re.search(r"\b(county|parish|borough)$", raw))
    counties = _data()["counties"].get(state, {})
    if is_county:
        hit = counties.get(re.sub(r"\s+(county|parish|borough)$", "", raw))
        return (hit[0], hit[1], "county") if hit else None

    key = _ALIASES.get((state, raw), raw)
    hit = _EXTRA.get((state, key)) or _data()["places"].get(state, {}).get(key)
    if hit:
        return hit[0], hit[1], "city"
    return None


def locate_county(county: str, state: str):
    """Same, for a value that came from a column that means "county"."""
    key = re.sub(r"\s+(county|parish|borough)$", "", normalise_place(county))
    hit = _data()["counties"].get((state or "").strip().upper(), {}).get(key)
    return (hit[0], hit[1], "county") if hit else None
