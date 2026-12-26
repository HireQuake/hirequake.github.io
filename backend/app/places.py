"""
Where is "Remote, Ontario, Canada", or "Tallinn / Riga", or "Cambridge, MA"?

Job boards publish locations as free text. The first version searched that
text for the names of 300 cities, which on 4,326 real postings put every
remote job in the world in Kansas ("Remote Poland" included), Romania in Rome
(it contains "roma") and gave up on any city it had not been told about.

Here the text is taken apart. Every piece can mean a city, a state, a province
or a country; the reading in which the pieces agree with each other wins:

    "Cambridge, MA"          MA is a state, so the Cambridge inside it
    "Remote, Ontario, Canada"  not Ontario, California: Canada contradicts it
    "Remote - India"         no city, so the country, marked as approximate
    "Remote", "EMEA"         no place at all: None, never a guess

Offline, about 34,000 cities of 15,000+ people. Data: GeoNames (CC BY 4.0).
"""
import gzip
import json
import math
import os
import re
from collections import namedtuple
from functools import lru_cache

from . import cyrillic, japanese, us_places
from .geocode import US_STATE_CENTROIDS, US_STATE_NAMES
from .us_places import normalise_place


class Place(namedtuple("Place", "lat lon region country precision")):
    def as_event(self):
        """As the fields an event stores."""
        return {"lat": self.lat, "lon": self.lon, "region": self.region, "country": self.country,
                "location_precision": self.precision}

_PATH = os.path.join(os.path.dirname(__file__), "world_places.json.gz")

_COUNTRY_ALIASES = {
    "usa": "US", "u s": "US", "u s a": "US", "united states of america": "US", "america": "US", "uk": "GB",
    "u k": "GB", "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB", "great britain": "GB",
    "uae": "AE", "emirates": "AE", "ksa": "SA", "korea": "KR", "republic of korea": "KR", "czech republic": "CZ",
    "turkey": "TR", "turkiye": "TR", "holland": "NL", "the netherlands": "NL", "russia": "RU", "vietnam": "VN",
    "viet nam": "VN", "deutschland": "DE", "espana": "ES", "italia": "IT", "polska": "PL", "nederland": "NL", "netherlands": "NL", "france metropolitan": "FR",
    "brasil": "BR", "sverige": "SE", "suisse": "CH", "schweiz": "CH", "osterreich": "AT", "ivory coast": "CI",
    "kazakstan": "KZ", "hong kong sar": "HK", "hong kong": "HK", "macau": "MO", "bosnia": "BA", "macedonia": "MK",
    "etats unis": "US", "estados unidos": "US", "vereinigte staaten": "US", "royaume uni": "GB", "reino unido": "GB",
    "vereinigtes konigreich": "GB", "allemagne": "DE", "alemania": "DE", "alemanha": "DE", "francia": "FR", "frankreich": "FR",
    "espagne": "ES", "spanien": "ES", "italie": "IT", "italien": "IT", "pays bas": "NL", "niederlande": "NL", "belgique": "BE",
    "belgien": "BE", "irlande": "IE", "irland": "IE", "pologne": "PL", "polen": "PL", "inde": "IN", "indien": "IN",
    "japon": "JP", "australie": "AU", "australien": "AU", "palestine": "PS", "swaziland": "SZ", "burma": "MM", "drc": "CD", "tanzania": "TZ", "laos": "LA",
}
_PROVINCES = {
    "ON": ("ontario", 50.0, -86.0), "QC": ("quebec", 52.0, -72.0), "BC": ("british columbia", 53.7, -125.0),
    "AB": ("alberta", 54.5, -115.0), "MB": ("manitoba", 54.9, -97.4), "SK": ("saskatchewan", 54.4, -105.9),
    "NS": ("nova scotia", 45.1, -63.1), "NB": ("new brunswick", 46.5, -66.3), "NL": ("newfoundland and labrador", 53.5, -59.9),
    "PE": ("prince edward island", 46.4, -63.2),
}
_PROVINCE_NAMES = {name: code for code, (name, _, _) in _PROVINCES.items()}
# GeoNames numbers the Canadian provinces.
_CA_ADMIN = {"01": "AB", "02": "BC", "03": "MB", "04": "NB", "05": "NL", "07": "NS", "08": "ON", "09": "PE",
             "10": "QC", "11": "SK"}
# The country and its main city are the same place for a map of the world.
_CITY_STATES = {"SG": "singapore", "HK": "hong kong", "LU": "luxembourg", "MC": "monaco", "MO": "macau"}
_CITY_ALIASES = {
    "nyc": "new york city", "new york": "new york city", "sf": "san francisco", "sf bay area": "san francisco",
    "san francisco bay area": "san francisco", "bay area": "san francisco", "silicon valley": "san jose",
    "tlv": "tel aviv", "blr": "bengaluru", "bangalore": "bengaluru", "la": "los angeles", "dc": "washington",
    "washington d c": "washington", "washington dc": "washington", "cdmx": "mexico city", "sao paulo sp": "sao paulo",
    "songdo": "incheon", "dfw": "dallas", "atl": "atlanta", "tel aviv yafo": "tel aviv", "gurgaon": "gurugram", "ho chi minh": "ho chi minh city",
    "saigon": "ho chi minh city", "seoul teheran ro": "seoul", "ncr": "delhi", "delhi ncr": "delhi", "frankfurt": "frankfurt am main",
}
# Bases, launch sites and towns that the list of US towns lacks, or that begin like a state: "Delaware, OH".
_SITES = {
    ("starbase", "TX"): (25.997, -97.156), ("space coast", "FL"): (28.392, -80.606), ("kennedy space center", "FL"): (28.573, -80.649),
    ("moorestown", "NJ"): (39.969, -74.949), ("mount laurel", "NJ"): (39.934, -74.891), ("eglin afb", "FL"): (30.483, -86.525),
    ("hurlburt field", "FL"): (30.428, -86.689), ("annapolis junction", "MD"): (39.120, -76.777), ("hanover", "MD"): (39.193, -76.724),
    ("patuxent river", "MD"): (38.286, -76.409), ("delaware", "OH"): (40.299, -83.068), ("playa vista", "CA"): (33.973, -118.428),
    ("edwards afb", "CA"): (34.905, -117.884), ("vandenberg", "CA"): (34.742, -120.572), ("briggs", "TX"): (30.887, -97.926),
    ("hill afb", "UT"): (41.124, -111.973), ("moon township", "PA"): (40.517, -80.221), ("crane", "IN"): (38.890, -86.901),
    ("rtp", "NC"): (35.899, -78.864), ("research triangle park", "NC"): (35.899, -78.864), ("pelzer", "SC"): (34.645, -82.461),
    ("wallops island", "VA"): (37.843, -75.478), ("stennis space center", "MS"): (30.363, -89.600), ("upton", "NY"): (40.869, -72.886),
    ("quonset", "RI"): (41.585, -71.413), ("scott afb", "IL"): (38.542, -89.850),
}
# Written alone these mean the smaller of two namesakes on a job board.
_MEANT = {"valencia": "ES", "newcastle": "GB", "merida": "MX", "santa cruz": "US", "santa clara": "US", "brest": "FR", "ede": "NL",
          "georgetown": "US", "linden": "DE", "san carlos": "US"}
# Codes of countries that on job boards nearly always are something else: states of India ("Mumbai, MH")
# and Brazil ("Belo Horizonte, MG"), German states ("Hamburg (SN)"), or just two letters of a title.
# Those countries are found by name and by their cities.
_NOT_A_COUNTRY = {"AI", "AQ", "BB", "BI", "BM", "BV", "BY", "CC", "CD", "CF", "CW", "CX", "GS", "HM", "IO", "KM", "MG", "MH", "MP", "NF", "NI",
                  "PM", "PN", "SH", "SJ", "SL", "SN", "SR", "ST", "TD", "TF", "TG", "TK", "TL", "TV", "UM", "VI", "WF", "YT"}
# Codes of Canadian provinces that are also states elsewhere: "Monterrey, NL" and "Recife, PE".
_NAMESAKES = {"nl": "MX", "pe": "BR"}
_JAPANESE = {"東京": "Tokyo", "大阪": "Osaka", "福岡": "Fukuoka", "札幌": "Sapporo", "横浜": "Yokohama", "名古屋": "Nagoya",
             "京都": "Kyoto", "静岡": "Shizuoka", "ソウル": "Seoul", "서울": "Seoul", "北京": "Beijing", "上海": "Shanghai"}
_FILLER = re.compile(
    r"\b(fully|100|remote|remotely|hybrid|on ?site|in ?office|offices?|hq|headquarters?|friendly|travel|required|home|based|"
    r"flexible|anywhere|within|only|greater|metro(politan)?|area|region|city of|distributed|virtual|wfh|work from|various|"
    r"multiple|locations?|roles?|jobs?|positions?|teams?|any|the|in|us time ?zones?|candidates?|preferred|eligible|open to|or|and)\b")
# Whole pieces that name no place, though some town somewhere is called that.
_NOWHERE = {"international", "global", "worldwide", "world", "central", "east", "west", "north", "south", "eastern",
            "western", "northern", "southern", "northeast", "northwest", "southeast", "southwest", "us east", "us west",
            "us central", "pacific", "mountain", "europe", "emea", "apac", "latam", "asia", "africa", "americas",
            "north america", "south america", "latin america", "middle east", "nordics", "dach", "benelux", "main",
            "engineering", "unavailable", "not specified", "tbd", "other", "country", "states", "independence",
            # US work permit notices are filed as "PERM - N/A". Perm is a city.
            "perm", "na", "n a", "mobil", "mena", "cet", "cca"}
_SPLIT_PLACES = re.compile(r"\s*(?:[;|•\n]|\s/\s|\sl\s|\bor\b|\band\b|\s&\s)\s*", re.I)
_SPLIT_PARTS = re.compile(r"\s*(?:,|\s[-–—]+\s|[-–—]\s|\s[-–—]|[()\[\]/:])\s*")


@lru_cache(maxsize=1)
def _data():
    with gzip.open(_PATH, "rt", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _country_index():
    out = {}
    for code, (name, iso3, _, _) in _data()["countries"].items():
        out[normalise_place(name)] = code
        out[iso3.lower()] = code
    # Three letters that are ordinary words or US usage, not countries.
    for word in ("can", "and", "are", "per", "mar", "som", "bra", "col", "blr", "sgs", "stp", "nam"):
        out.pop(word, None)
    out["can"] = "CA"
    out.update(_COUNTRY_ALIASES)
    return out


def country_name(code):
    row = _data()["countries"].get(code)
    return row[0] if row else code


def country_code(text):
    """The code of a country given by name or code; None for anything else, also for a city."""
    text = (text or "").strip()
    return text.upper() if text.upper() in _data()["countries"] else _country_index().get(normalise_place(text))


def _country_centre(code):
    row = _data()["countries"].get(code)
    return (row[2], row[3]) if row and row[2] is not None else None


class _Part:
    """Everything one piece of the text could mean."""

    def __init__(self, raw):
        self.raw = raw.strip(" .*'\"")
        text = normalise_place(self.raw)
        self.text = text if text in _CITY_ALIASES else " ".join(_FILLER.sub(" ", text).split())
        self.countries, self.states, self.provinces, self.cities = set(), set(), set(), []
        if self.text in _NOWHERE:
            self.text = ""
        if self.raw in ("IN", "OR"):    # Indiana or India, and Oregon; not the words
            self.text = self.raw.lower()
        t = self.text
        if not t:
            return
        code = self.raw if re.fullmatch(r"[A-Za-z]{2}", self.raw) else t if len(t) == 2 else ""
        if code.islower() and code not in ("de", "nl", "la") and re.search(rf"\b{code.upper()}\b", self.raw):
            code = code.upper()         # "GA preferred"
        if code:
            upper = code.upper()
            if upper in _data()["countries"] and upper not in ("TO", "NA", "IT" if code.islower() else "") and upper not in _NOT_A_COUNTRY and not (
                    code.istitle() and upper in US_STATE_CENTROIDS):
                self.countries.add(upper)
            if (code.isupper() or code.istitle()) and upper in US_STATE_CENTROIDS:      # "Herndon, Va"
                self.states.add(upper)
            if code.isupper() and upper in _PROVINCES:
                self.provinces.add(upper)
        if t in _country_index():
            self.countries.add(_country_index()[t])
        if self.raw == "BRA":           # in capitals not the town in Italy
            self.countries.add("BR")
        if t in US_STATE_NAMES:
            self.states.add(US_STATE_NAMES[t])
        if t in _PROVINCE_NAMES:
            self.provinces.add(_PROVINCE_NAMES[t])
        named = {c for c in self.countries if not code}
        if code and t not in _CITY_ALIASES:
            return
        if named:
            t = next((_CITY_STATES[c] for c in named if c in _CITY_STATES), None)
            if not t:
                return           # "Mexico" is the country, not Mexico City
        self.cities = _cities_named(t)
        if (self.states or self.provinces) and self.text != "new york":
            # "Ontario", "Georgia", "Washington": the region. The cities are
            # written "Quebec City" and "Washington, DC".
            self.cities = []

    @property
    def is_area(self):
        return bool(self.countries or self.states or self.provinces)

    def allows(self, city):
        """Can this piece describe the area the given city is in?"""
        _, _, country, admin, _ = city
        return (country in self.countries or (country == "US" and admin in self.states)
                or (country == "CA" and admin in self.provinces)
                or (country == _NAMESAKES.get(self.text) and city[4] >= 100000))


def _cities_named(name):
    data = _data()
    name = _CITY_ALIASES.get(name, name)
    found = []
    for key in (name, f"{name} city", name.removesuffix(" city")):
        for ref in data["names"].get(key, []):
            i = ref if ref >= 0 else -ref - 1
            lat, lon, country, admin, pop = data["cities"][i]
            if country == "CA":
                admin = _CA_ADMIN.get(admin, admin)
            weight = 10 if _MEANT.get(name) == country else 1
            found.append((lat, lon, country, admin, weight * (pop if ref >= 0 else pop * 0.3)))
        if found:
            break
    return found


def _resolve_one(text):
    # "U.S." would read as "u south", and "D.C." belongs to its city.
    text = re.sub(r"\bU\.?\s?S\.?(\s?A\.?)?(?=\W|$)", "US", text) if "." in text else text
    text = re.sub(r"\bwashington\W{1,3}d\.?\s?c\b\.?", "washington dc", text, flags=re.I)
    text = re.sub(r"\bwashington\W{1,3}dist(rict|\.)? of columbia\b", "washington dc", text, flags=re.I)
    text = re.sub(r"\bbay area\W{1,3}offices?\b", "Bay Area", text, flags=re.I)      # "bay" alone is a town in the Philippines
    # "MN-Mankato", "AZ_Mesa_HQ", "FL United States"
    text = re.sub(r"\b([A-Z]{2})[-_](?=(?!Remote)[A-Z][a-zà-ÿ]|[A-Z]{2}[-_])", r"\1, ", text).replace("_", " ")
    text = re.sub(r"(^|\s)([A-Z]{2}) (?=(?:United States|USA?)\b)", r", \2, ", text)
    parts = [p for p in (_Part(x) for x in _SPLIT_PARTS.split(text)) if p.text]
    # "Remote Poland", "Taipei Taiwan": no separator, so try the words too.
    extra = []
    for p in parts:
        words = p.text.split()
        if not p.is_area and not p.cities and 1 < len(words) <= 5:
            for cut in range(1, len(words)):
                if len(words[-1]) < 3 or len(words[0]) < 2:
                    break        # "Teheran-ro" is a street, not Romania
                first = words[0].upper() if len(words[0]) == 2 and p.raw.startswith(words[0].upper()) else words[0]
                left, right = _Part(" ".join([first, *words[1:cut]])), _Part(" ".join(words[cut:]))
                if (left.cities or left.is_area) and (right.cities or right.is_area):
                    extra += [left, right]
                    break
            else:
                # "NYC Privy", "Dubai Marina": a big city with something after it.
                for cut in range(len(words) - 1, 0, -1):
                    left = _Part(" ".join(words[:cut]))
                    if any(c[4] >= 500000 for c in left.cities):
                        extra.append(left)
                        break
    parts += extra
    # "DE-Germany", "CO-Colombia", "CA-Quebec": the code is the country, not Delaware.
    american = any("US" in p.countries for p in parts)      # "USA - CA - Ontario" is in California
    spelled = set().union(*(p.countries | ({"CA"} if p.provinces and not american else set()) for p in parts if len(p.text) > 2))
    for p in parts:
        if len(p.text) == 2 and p.countries & spelled:
            p.states, p.provinces = set(), set()
    areas = [p for p in parts if p.is_area]
    if not areas and not any(p.cities for p in parts):
        return None

    best = None
    for index, part in enumerate(parts):
        candidates = list(part.cities)
        # Small US towns are only worth considering inside a named state.
        for other in areas:
            for state in other.states:
                # "Lebanon, TN" and "Peru, IN" are towns, not countries.
                town = not part.is_area or (part.countries and not part.states and len(part.text) > 2)
                site = _SITES.get((part.text, state))
                hit = (*site, "city") if site and other is not part else other is not part and town and us_places.locate(part.text, state)
                if hit and hit[2] == "city":
                    candidates.append((hit[0], hit[1], "US", state, 1000))
        for city in candidates:
            others = [p for p in areas if p is not part]
            agree = sum(p.allows(city) for p in others)
            against = sum(not p.allows(city) and not p.cities for p in others)
            if index and city[4] < 100000 and not agree and not (parts[0].is_area or parts[0].cities):
                continue         # "Nowhereville, Atlantis" is not Atlantis, South Africa
            score = (-against, agree, -index if not others else 0, math.log10(max(city[4], 1)))
            if best is None or score > best[0]:
                best = (score, city)

    # "Chicago, US-Remote, Canada-Remote": one area agrees, the others are more
    # places. "Tallinn, Spain": nothing agrees, so not Tallinn for sure.
    if best and (best[0][0] == 0 or best[0][1] > 0):
        return _city_place(best[1])

    # "MD" in "DC, MD, VA" is Maryland and no sign of Moldova.
    countries = set().union(*(p.countries for p in areas if not (p.states and len(p.text) == 2))) if areas else set()
    for p in areas:
        for state in sorted(p.states):
            # "GA" alone or "Texas, USA", but not "IN" next to "Delhi".
            if not countries - p.countries or "US" in countries:
                lat, lon = US_STATE_CENTROIDS[state]
                return Place(lat, lon, state, "US", "city" if state == "DC" else "state")
        for code in sorted(p.provinces):
            # "NL - Boxmeer", a town too small to be known: the country stands first, a province last.
            if p is parts[0] and len(parts) > 1 and p.countries and not any("CA" in other.countries for other in areas):
                continue
            if not countries - p.countries or "CA" in countries:
                return Place(*_PROVINCES[code][1:], code, "CA", "state")
    for p in areas:
        for code in sorted(p.countries):
            centre = _country_centre(code)
            if centre:
                return Place(*centre, None, code, "country")
    return _city_place(best[1]) if best else None


def _city_place(city):
    lat, lon, country, admin, _ = city
    return Place(lat, lon, admin if country in ("US", "CA") and admin else None, country, "city")


@lru_cache(maxsize=20000)
def _resolve_text(text):
    """The Place a location text means, or None. The first city named wins."""
    text = (text or "").strip()
    in_japan = japanese.locate(text)
    if in_japan:
        _, lat, lon, precision = in_japan
        return Place(lat, lon, None, "JP", precision)
    text = next((city for name, city in _JAPANESE.items() if name in text), text)
    if not text:
        return None
    if cyrillic.has(text):
        place = _resolve_text(cyrillic.latin(text))
        return place if place and place.country in cyrillic.COUNTRIES else None
    fallback = None
    for piece in [text] if len(text) < 4 else _SPLIT_PLACES.split(text):
        place = _resolve_one(piece) if piece.strip() else None
        if place and place.precision == "city":
            return place
        fallback = fallback or place
    return fallback


def resolve(text, country=None):
    """
    `country` is for sources that state it in a field of its own: a name or a
    code. It overrules the text, so "Valencia" with "ES" is in Spain and
    "Lincoln" with "United States" is not in England.
    """
    place = _resolve_text(text)
    code = (country or "").strip().upper()
    if code in _data()["countries"]:
        # In a country field "DE" is Germany; in free text it may be Delaware.
        country = country_name(code)
        centre = _country_centre(code)
        whole = Place(*centre, None, code, "country") if centre else _resolve_text(country)
    else:
        whole = _resolve_text(country)
    if not whole or (place and place.country == whole.country and place.precision != "country"):
        return place or whole
    inside = _resolve_text(f"{text}, {country}") if text else None
    if inside and inside.country == whole.country:
        return inside
    centre = _country_centre(whole.country)
    return Place(*centre, None, whole.country, "country") if centre else whole


def resolve_office(text):
    """
    A place in the wording of an office list, where the pieces are not told
    apart: "USA-CA San Jose Innovation Drive", "Spring-Texas-United-States-of-America".
    Areas are recognised wherever they are; the city has to be the first of the
    other words, because streets are named after cities too.
    """
    words = [w for w in re.split(r"[\s,._()-]+", text or "") if w]
    areas, rest, i = [], [], 0
    while i < len(words):
        for n in range(min(5, len(words) - i), 0, -1):
            piece = " ".join(words[i:i + n])
            part = _Part(piece)
            # "in" and "or" are words, "1st Street NE" is not Nebraska, and
            # "CA Remote" is two pieces. "New York" is a city as well.
            code = len(piece) == 2
            if (part.is_area and len(part.text.split()) == n and normalise_place(piece) != "new york"
                    and not (code and (not piece.isupper() or any(w[0].isdigit() for w in rest)))):
                areas.append(piece)
                i += n
                break
        else:
            rest.append(words[i])
            i += 1
    # "IN MH MUMBAI": a state of India between the country and the city.
    rest = [w for w in rest if w not in _NOT_A_COUNTRY] or rest
    known = _resolve_text(", ".join(areas)) if areas else None
    # "New York New York": the second one is the state.
    for n in range(min(4, len(rest)), 0, -1):
        city = " ".join(rest[:n])
        place = _resolve_text(", ".join([city, *areas]))
        # Without an area only a name that is written out whole can be trusted.
        if place and place.precision == "city" and (areas or n == len(rest) or n > 1):
            return place
    # "Basic-Fit HQ NL Tilburg": something else first, and the city right behind its country.
    for code, city in zip(words, words[1:]):
        if code in areas and len(code) == 2 and city in rest:
            place = _resolve_text(", ".join([city, *areas]))
            if place and place.precision == "city" and code in (place.country, place.region):
                return place
    # "Colorado Springs Colorado": a city that begins like a state.
    for n in (3, 2):
        place = _resolve_text(", ".join([" ".join(words[:n]), *areas])) if areas and len(words) > n else None
        if place and place.precision == "city":
            return place
    return known
