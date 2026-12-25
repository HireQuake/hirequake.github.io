"""Rebuild backend/app/us_places.json.gz.

    pip install geonamescache
    python tools/build_us_places.py counties.json

counties.json maps county FIPS -> [name, lat, lon]; the centroids come from
the `us-atlas` npm package (counties-10m.json) via topojson + d3.geoCentroid.
"""
import gzip, json, os, sys
import geonamescache
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
from app.us_places import normalise_place  # noqa: E402

gc = geonamescache.GeonamesCache(min_city_population=500)
places, pop = {}, {}
for c in gc.get_cities().values():
    if c["countrycode"] not in ("US", "PR"):
        continue
    st = "PR" if c["countrycode"] == "PR" else c["admin1code"]
    k = normalise_place(c["name"])
    if c["population"] >= pop.get((st, k), -1):       # biggest namesake wins
        pop[st, k] = c["population"]
        places.setdefault(st, {})[k] = [round(c["latitude"], 3), round(c["longitude"], 3)]
centroids = json.load(open(sys.argv[1]))
counties = {}
for c in gc.get_us_counties():
    if c["fips"] in centroids:
        k = normalise_place(c["name"]).rsplit(" ", 1)
        k = k[0] if len(k) == 2 and k[1] in ("county", "parish", "borough") else " ".join(k)
        counties.setdefault(c["state"], {})[k] = centroids[c["fips"]][1:]
out = os.path.join(ROOT, "backend", "app", "us_places.json.gz")
with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
    f.write(json.dumps({"places": places, "counties": counties}, separators=(",", ":"), sort_keys=True).encode())
print(sum(map(len, places.values())), "places,", sum(map(len, counties.values())), "counties,", os.path.getsize(out), "bytes")
