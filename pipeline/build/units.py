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

    region_code_of = {qid: REGION_BY_ABBR[r["abbr"]] for qid, r in census["regions"].items()}
    pop = [None] * len(govs)
    matched = [[] for _ in govs]
    unplaced, outside = [], []
    for rec in census["governorates"]:
        code = region_code_of.get(rec["region_qid"])
        lon, lat, how = position(rec, code)
        if lon is None:
            unplaced.append(rec["name"])
            continue
        k = locate(rings_by_gov, lon, lat)
        if k < 0:
            outside.append(rec["name"])
            continue
        pop[k] = (pop[k] or 0) + (rec["population"] or 0)
        matched[k].append({"name": rec["name"], "population": rec["population"], "how": how})
    total = sum(r["population"] or 0 for r in census["governorates"])
    got = sum(p or 0 for p in pop)
    print(f"    census governorates: {len(census['governorates'])}, population placed on outlines {got:,} of {total:,}; "
          f"{len(unplaced)} unplaced, {len(outside)} outside every outline; "
          f"{sum(1 for p in pop if p is None)} of {len(govs)} outlines without a figure")

    # Cities: census cities with a position. A city belongs to the region whose outline holds its position (the
    # census page lists two Madinah governorate towns under Makkah); the page's own region is the fallback.
    reg_rings = [(r["code"], [[tuple(p) for p in ring] for ring in r["rings"]]) for r in load_interim("sa_admin_regions")["regions"]]

    def region_at(lon, lat):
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
        "population": pop, "area_km2": [round(a) for a in areas], "matched": matched,
        "unplaced": unplaced, "outside": outside, "cities": cities, "regions": regions,
    })
