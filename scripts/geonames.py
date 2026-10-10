"""GeoNames (https://www.geonames.org), the second data source for the locations.

Uses the free data dumps (no account needed), cached in data/raw/geonames/:
  cities500.zip          every populated place with more than 500 inhabitants
  countryInfo.txt        countries: ISO code, name, population, GeoNames id
  admin1CodesASCII.txt   first-level divisions (states, districts, provinces)
plus the Portuguese name of each country, from Wikidata (by ISO code).

A location is linked to GeoNames by, in order:
  "geonames id"  its Wikidata item has a GeoNames ID (P1566) that is in cities500
  "nearest"      the closest place to its coordinates, if within MAX_KM (in the location's
                 Wikidata country, when that is a present-day one: near a border the closest
                 town can be across it)
  "name"         one part of its free-text name ("Sapucai, Paraguai") matches a place name
"""

import io
import json
import unicodedata
import zipfile

import numpy as np

from collect import RAW_DIR, cache_read, cache_write, get_json, log, session

DUMP = "https://download.geonames.org/export/dump/"
GN_DIR = RAW_DIR / "geonames"
WDQS = "https://query.wikidata.org/sparql"
MAX_KM = 50  # farther than this from any town (e.g. at sea): no match


def download(name):
    path = GN_DIR / name
    if not path.exists():
        GN_DIR.mkdir(parents=True, exist_ok=True)
        log(f"Downloading GeoNames {name}")
        r = session.get(DUMP + name, timeout=300)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path


def fold(text):
    """Case- and accent-insensitive form of a name."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def haversine(lat, lon, lats, lons):
    lat, lon, lats, lons = map(np.radians, (lat, lon, lats, lons))
    a = np.sin((lats - lat) / 2) ** 2 + np.cos(lat) * np.cos(lats) * np.sin((lons - lon) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


class GeoNames:
    def __init__(self):
        self.places, self.by_id, self.by_name = [], {}, {}
        with zipfile.ZipFile(download("cities500.zip")) as z:
            with z.open("cities500.txt") as f:
                for line in io.TextIOWrapper(f, encoding="utf-8"):
                    c = line.rstrip("\n").split("\t")
                    place = {
                        "geonameid": int(c[0]), "name": c[1], "feature_code": c[7],
                        "country_code": c[8], "admin1_code": c[10], "population": int(c[14] or 0),
                        "coordinates": [float(c[4]), float(c[5])],
                    }
                    self.by_id[place["geonameid"]] = len(self.places)
                    for n in {c[1], c[2], *c[3].split(",")}:
                        if n:
                            self.by_name.setdefault(fold(n), []).append(len(self.places))
                    self.places.append(place)
        self.lats = np.array([p["coordinates"][0] for p in self.places])
        self.lons = np.array([p["coordinates"][1] for p in self.places])
        # neighbourhoods ("Intendente" for a point in Lisbon) are not used for "nearest"
        self.not_section = np.array([p["feature_code"] != "PPLX" for p in self.places])
        self.codes = np.array([p["country_code"] for p in self.places])

        self.countries = {}
        for line in download("countryInfo.txt").read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                c = line.split("\t")
                self.countries[c[0]] = {"name": c[4], "population": int(c[7] or 0), "geonameid": int(c[16] or 0)}
        self.admin1 = {}
        for line in download("admin1CodesASCII.txt").read_text(encoding="utf-8").splitlines():
            code, name = line.split("\t")[:2]
            self.admin1[code] = name
        self.names_pt = country_names_pt()
        log(f"GeoNames: {len(self.places)} places, {len(self.countries)} countries")

    def country_name(self, code):
        """Portuguese name of a country (English GeoNames name if Wikidata has none)."""
        return self.names_pt.get(code) or self.countries.get(code, {}).get("name")

    def country_code(self, name):
        """ISO code of a country name, Portuguese or English ('Paraguai' -> 'PY')."""
        name = fold(name)
        for code in self.countries:
            if name in (fold(self.names_pt.get(code, "")), fold(self.countries[code]["name"])):
                return code
        return None

    def record(self, i, match, distance=None):
        p = self.places[i]
        return {
            **{k: v for k, v in p.items() if k != "admin1_code"},
            "admin1": self.admin1.get(f"{p['country_code']}.{p['admin1_code']}"),
            "distance_km": None if distance is None else round(float(distance), 1),
            "match": match,
        }

    def by_geonames_id(self, gid):
        i = self.by_id.get(int(gid))
        return None if i is None else self.record(i, "geonames id")

    def nearest(self, lat, lon, country_code=None):
        """Closest place within MAX_KM (in `country_code`, when given)."""
        ok = self.not_section if not country_code else self.not_section & (self.codes == country_code)
        d = np.where(ok, haversine(lat, lon, self.lats, self.lons), np.inf)
        i = int(d.argmin())
        return self.record(i, "nearest", d[i]) if d[i] <= MAX_KM else None

    def by_place_name(self, name, country_code=None):
        """Most populated place called `name` in `country_code`; without a country, only a
        name that a single place has ("laguna" is in many countries)."""
        ids = [i for i in self.by_name.get(fold(name), [])
               if not country_code or self.places[i]["country_code"] == country_code]
        if not ids or (not country_code and len(ids) > 1):
            return None
        return self.record(max(ids, key=lambda i: self.places[i]["population"]), "name")

    def country_record(self, code):
        c = self.countries.get(code)
        if not c:
            return None
        return {"geonameid": c["geonameid"], "name": c["name"], "feature_code": "PCLI",
                "country_code": code, "population": c["population"], "coordinates": None,
                "admin1": None, "distance_km": None, "match": "country code"}


def country_names_pt():
    """ISO 3166-1 alpha-2 code -> Portuguese country name, from Wikidata (present-day states)."""
    cache = GN_DIR / "country_names_pt.json"
    data = cache_read(cache)
    if data is None:
        query = """
            SELECT ?code ?name WHERE {
              ?c wdt:P297 ?code; rdfs:label ?name .
              FILTER(lang(?name) = "pt")
              FILTER NOT EXISTS { ?c wdt:P576 [] }
            }"""
        data = get_json(WDQS, {"query": query, "format": "json"})
        cache_write(cache, data)
    return {b["code"]["value"]: b["name"]["value"] for b in data["results"]["bindings"]}


if __name__ == "__main__":
    gn = GeoNames()
    print(json.dumps(gn.nearest(38.7223, -9.1393), ensure_ascii=False))
    print(gn.country_code("Paraguai"), gn.country_name("PY"))
