"""Joins the census figures to the drawn governorates and places the census cities on the map.

A census governorate is placed by its Wikidata position, or, when Wikidata has none, by the OpenStreetMap place with the
same Arabic name in the same region. The drawn governorate (geoBoundaries outline) that holds the position takes its
population; several census governorates in one outline add up. Saves interim "_units".
"""

from __future__ import annotations

import math
import unicodedata

from ..core.geo import Albers, ring_contains
from ..core.store import load_interim, save_interim

REQUIRES = ["_world", "sa_admin_governorates", "sa_admin_regions", "sa_census_places", "sa_osm_places"]
PRODUCES = ["_units"]

# COD-AB region codes by the abbreviations citypopulation.de uses.
REGION_BY_ABBR = {"RYD": "SA01", "MKM": "SA02", "MDM": "SA03", "SHQ": "SA04", "QSM": "SA05", "HAL": "SA06",
                  "TBK": "SA07", "HDS": "SA08", "JAZ": "SA09", "NJR": "SA10", "BAH": "SA11", "JWF": "SA12",
                  "ASI": "SA14"}


def norm_ar(s: str | None) -> str:
    """Arabic name with diacritics, the definite article and spaces removed."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    for a, b in (("\u0623", "\u0627"), ("\u0625", "\u0627"), ("\u0622", "\u0627"), ("\u0629", "\u0647"), ("\u0649", "\u064a")):
        s = s.replace(a, b)
    s = s.replace(" ", "").replace("-", "")
    if s.startswith("\u0627\u0644"):
        s = s[2:]
    return s


# GASTAT region codes (first two digits of a governorate code) as COD-AB region codes.
REGION_BY_GASTAT = {"01": "SA01", "02": "SA02", "03": "SA03", "04": "SA05", "05": "SA04", "06": "SA14", "07": "SA07",
                    "08": "SA06", "09": "SA08", "10": "SA09", "11": "SA10", "12": "SA11", "13": "SA12"}
ARTICLES = {"al", "ar", "as", "ad", "at", "az", "an", "ash", "adh", "ath", "aj"}
DROP_WORDS = {"governorate", "islands", "province"}


def name_key(s: str | None) -> str:
    """ASCII letters of a transliterated name without the article and 'governorate' ('Al-Ahsa Governorate' -> 'ahsa')."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c) and ord(c) < 128).lower()
    words = [w for w in "".join(c if c.isalpha() or c == " " else " " if c in "-_," else "" for c in s).split()
             if w not in DROP_WORDS]
    while len(words) > 1 and words[0] in ARTICLES:
        words = words[1:]
    return "".join(words)


def skeleton(key: str) -> str:
    """Consonants of a name key, doubled letters once: spellings of one Arabic name agree ('rufaydah', 'rafidah')."""
    out = []
    for c in key:
        if c in "aeiouwy":
            continue
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


def census_keys(rec: dict) -> list[str]:
    """Name keys of a census governorate: its transliterated name, its English names and its Wikidata label."""
    keys = []
    for s in (rec.get("name_translit"), rec.get("name"), rec.get("name_wiki"), rec.get("label_en")):
        k = name_key(s)
        if k and k not in keys:
            keys.append(k)
    return keys


def match_outlines(census_govs: list[dict], outline_names: list[str]) -> dict[int, int]:
    """{census governorate index: outline index} for the governorates whose name matches one outline.

    First the name keys, then their consonant skeletons. A name that fits several outlines (or an outline already
    taken by another governorate of that name) is left to the position rule.
    """
    okeys = [name_key(n) for n in outline_names]
    out: dict[int, int] = {}
    taken: set[int] = set()
    for level in (lambda k: k, skeleton):
        index: dict[str, list[int]] = {}
        for j, k in enumerate(okeys):
            index.setdefault(level(k), []).append(j)
        for i, rec in enumerate(census_govs):
            if i in out:
                continue
            hits = []
            for k in census_keys(rec):
                hits = [j for j in index.get(level(k), []) if j not in taken]
                if hits:
                    break
            if len(hits) == 1:
                out[i] = hits[0]
                taken.add(hits[0])
    return out


def locate(rings_by_gov, lon, lat):
    for k, (bbox, rings) in enumerate(rings_by_gov):
        x0, y0, x1, y1 = bbox
        if lon < x0 or lon > x1 or lat < y0 or lat > y1:
            continue
        inside = False
        for r in rings:
            if ring_contains(r, lon, lat):
                inside = not inside
        if inside:
            return k
    return -1


def ring_area_km2(albers, ring) -> float:
    pts = [albers(lon, lat) for lon, lat in ring]
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))


def build() -> None:
    world = load_interim("_world")
    govs = load_interim("sa_admin_governorates")["governorates"]
    census = load_interim("sa_census_places")
    places = load_interim("sa_osm_places")["places"]
    regions = world["states"]
    albers = Albers()
    rings_by_gov = []
    areas = []
    for g in govs:
        rings = [[tuple(p) for p in r] for r in g["rings"]]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        rings_by_gov.append(((min(xs), min(ys), max(xs), max(ys)), rings))
        # even-odd area: outer rings and holes alternate by containment; use signed sum of absolute areas by nesting
        areas.append(sum(abs(ring_area_km2(albers, r)) for r in rings))  # outline areas; islands count, holes rare

    by_ar: dict[str, list[dict]] = {}
    for p in places:
        by_ar.setdefault(norm_ar(p["name_ar"]), []).append(p)

    def position(rec, region_code=None):
        """(lon, lat, how) of a census unit."""
        if rec.get("lon") is not None:
            return rec["lon"], rec["lat"], "wikidata"
        cands = by_ar.get(norm_ar(rec.get("name_ar")), [])
        if region_code:
            cands = [c for c in cands if c["region"] == region_code] or []
        cands = sorted(cands, key=lambda c: {"city": 0, "town": 1, "village": 2}.get(c["place"], 3))
        if cands:
            return cands[0]["lon"], cands[0]["lat"], "osm"
        return None, None, None

    pop = [None] * len(govs)
    matched = [[] for _ in govs]
    unplaced, outside = [], []
    # A census governorate takes the outline of the same name; one without its own outline (newer governorates split
    # from an older one) joins the outline that holds its position.
    by_name = match_outlines(census["governorates"], [g["name"] for g in govs])
    gov_region = [None] * len(govs)  # GASTAT region of each outline, from the census governorates in it
    for i, rec in enumerate(census["governorates"]):
        code = REGION_BY_GASTAT.get(rec.get("region_gastat"))
        if i in by_name:
            k, how = by_name[i], "name"
        else:
            lon, lat, how = position(rec, code)
            if lon is None:
                unplaced.append(rec["name"])
                continue
            k = locate(rings_by_gov, lon, lat)
            if k < 0:
                outside.append(rec["name"])
                continue
        pop[k] = (pop[k] or 0) + (rec["population"] or 0)
        matched[k].append({"name": rec["name"], "code": rec.get("code"), "population": rec["population"], "how": how})
        if how == "name" or gov_region[k] is None:
            gov_region[k] = code
    total = sum(r["population"] or 0 for r in census["governorates"])
    got = sum(p or 0 for p in pop)
    print(f"    census governorates: {len(census['governorates'])}, population placed on outlines {got:,} of {total:,}; "
          f"{len(unplaced)} unplaced, {len(outside)} outside every outline; "
          f"{sum(1 for p in pop if p is None)} of {len(govs)} outlines without a figure")

    # Cities: census cities with a position. A city belongs to the region of the governorate outline that holds its
    # position (the census page lists two Madinah governorate towns under Makkah, and the COD-AB region outlines put
    # Haql in Al Jawf); the region outline, then the page's own region, are the fallbacks.
    reg_rings = [(r["code"], [[tuple(p) for p in ring] for ring in r["rings"]]) for r in load_interim("sa_admin_regions")["regions"]]

    def region_at(lon, lat):
        k = locate(rings_by_gov, lon, lat)
        if k >= 0:
            return world["county_region"][k]
        for code, rings in reg_rings:
            inside = False
            for ring in rings:
                if ring_contains(ring, lon, lat):
                    inside = not inside
            if inside:
                return code
        return None

    cities = []
    miss = []
    for c in census["cities"]:
        code = REGION_BY_ABBR.get(c["region_abbr"])
        lon, lat, how = position(c, code)
        if lon is None:
            miss.append(c["name"])
            continue
        code = region_at(lon, lat) or code
        cities.append({**c, "lon": lon, "lat": lat, "pos_source": how, "region": code})
    print(f"    {len(cities)} census cities placed; without a position: {', '.join(miss) or 'none'}")
    save_interim("_units", {
        "population": pop, "area_km2": [round(a) for a in areas], "matched": matched, "gov_region": gov_region,
        "unplaced": unplaced, "outside": outside, "cities": cities, "regions": regions,
    })
