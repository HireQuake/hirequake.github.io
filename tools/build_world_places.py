"""Rebuild backend/app/world_places.json.gz.

    pip install geonamescache
    python tools/build_world_places.py countries.json

countries.json maps ISO numeric codes to [lat, lon]: the middle of the largest
piece of land of each country, from the `world-atlas` npm package.
"""
import gzip, json, os, sys
import geonamescache
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from app.us_places import normalise_place  # noqa: E402

gc = geonamescache.GeonamesCache(min_city_population=15000)
centres = json.load(open(sys.argv[1]))
countries = {}
for code, c in gc.get_countries().items():
    centre = centres.get(str(c["isonumeric"]).zfill(3))
    countries[code] = [c["name"], c["iso3"], *(centre or [None, None])]
cities, names = [], {}
for c in sorted(gc.get_cities().values(), key=lambda c: -c["population"]):
    i = len(cities)
    cc = c["countrycode"]
    cities.append([round(c["latitude"], 3), round(c["longitude"], 3), cc,
                   c["admin1code"] if cc in ("US", "CA") else "", c["population"]])
    main = normalise_place(c["name"])
    names.setdefault(main, []).append(i)
    if c["population"] >= 100000:
        for alt in c["alternatenames"]:
            # Other scripts normalise to nothing; three letters are airport codes.
            key = normalise_place(alt)
            if len(key) > 3 and key != main and len(alt) == len(alt.encode("ascii", "ignore")) + sum(ord(ch) > 127 for ch in alt):
                bucket = names.setdefault(key, [])
                if i not in bucket and -i - 1 not in bucket:
                    bucket.append(-i - 1)            # negative: not the main name
out = os.path.join(ROOT, "backend", "app", "world_places.json.gz")
with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
    f.write(json.dumps({"countries": countries, "cities": cities, "names": names}, separators=(",", ":"), sort_keys=True).encode())
print(len(cities), "cities,", len(names), "names,", len(countries), "countries,", os.path.getsize(out), "bytes; no centre:", [k for k, v in countries.items() if v[2] is None])
