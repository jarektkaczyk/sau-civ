"""cities.json, states.json, nation.json and counties.json: the units the map names and the census figures they carry.

Cities are the census cities of 2022 (GASTAT). States are the 13 regions. Counties are the governorates.
Figures: the kingdom total is the newest GASTAT population estimate (mid-2024), which GASTAT publishes for the kingdom
only. Regions, governorates and cities carry census 2022 (region population by sex and age: COD-PS; cities and
governorates: citypopulation.de compilation of GASTAT; census history 1992-2022 of the regions and cities), so the
regions add up to the census total, not to the estimate.
"""

from __future__ import annotations

import math
import unicodedata
from collections import Counter

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "_units", "_grids", "sa_census_places", "sa_stats_census", "sa_stats_estimates", "sa_admin_regions"]
PRODUCES = ["cities.json", "states.json", "nation.json", "counties.json"]

# Region capitals by Wikidata id (names differ between sources).
CAPITALS = {"SA01": "Q3692", "SA02": "Q5806", "SA03": "Q35484", "SA04": "Q160320", "SA05": "Q259253", "SA06": "Q675568",
            "SA07": "Q244232", "SA08": "Q626199", "SA09": "Q27660", "SA10": "Q27174", "SA11": "Q27176", "SA12": "Q27469",
            "SA14": "Q190948"}  # Wikidata ids of the region capitals
SPILL_BUILT = 0.03  # share of a hex covered by buildings (GHSL) that makes it part of a city
SPILL_POP = 8000  # modelled people (GHSL) a hex needs to join a city
CENSUS_DATES = ["1992-09-27", "2004-09-15", "2010-04-28", "2022-05-10"]


def ascii_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.replace("-", " ").replace(chr(0x2018), "'").replace(chr(0x2019), "'").strip()


# Official English spellings (GASTAT and the Saudi government) for names whose sources spell them differently.
OFFICIAL_NAMES = {
    "Mecca": "Makkah", "Medina": "Madinah", "Burayda": "Buraydah", "Ta'if": "Taif", "Ha'il": "Hail",
    "Khobar": "Al Khobar", "Jizan": "Jazan", "Hofuf": "Al Hofuf", "Al-Ula": "AlUla", "Al Ula": "AlUla",
    "Sakakah": "Sakaka", "Unaizah": "Unayzah", "Khafji": "Al Khafji", "Safwa City": "Safwa", "Shaqraa": "Shaqra",
    "Turaifah": "Turaif", "Zahran al Janub": "Dhahran Al Janub", "Riyad al Khabra": "Riyadh Al Khabra", "Bish": "Baish",
    "Al Leith": "Al Lith", "Baqa": "Baqaa",
}
# Census places whose Wikidata item carries another name: the census counts the town of Rahimah, which Wikidata files
# under Ras Tanura (the port and the governorate), and one locality of Al Hofuf and Al Mubarraz together.
PLACE_NAMES = {"Q27222": "Rahimah", "Q27136": "Al Hofuf and Al Mubarraz"}


def official_name(name: str) -> str:
    """One official spelling: no apostrophes, no hyphen after Al, and the table above for the larger cities."""
    if name in OFFICIAL_NAMES:
        return OFFICIAL_NAMES[name]
    name = name.replace("-", " ").replace("'", "").replace(chr(96), "").replace(chr(0x2018), "").replace(chr(0x2019), "")
    name = " ".join(name.split())
    return OFFICIAL_NAMES.get(name, name)


def city_name(c: dict) -> str:
    if c.get("qid") in PLACE_NAMES:
        return PLACE_NAMES[c["qid"]]
    lab = c.get("label_en")
    if lab and "governorate" not in lab.lower() and "center" not in lab.lower():
        return official_name(lab)
    return official_name(ascii_name(c["name"].split("[")[0]))


def median_age(bands: dict[str, int]) -> float | None:
    """Median age by linear interpolation inside the five-year group that holds the middle resident."""
    items = []
    for k, v in bands.items():
        if k.endswith("Plus"):
            lo, hi = int(k[:-4]), int(k[:-4]) + 5
        else:
            lo, hi = int(k.split("_")[0]), int(k.split("_")[1]) + 1
        items.append((lo, hi, v))
    items.sort()
    total = sum(v for _, _, v in items)
    half, acc = total / 2, 0
    for lo, hi, v in items:
        if acc + v >= half and v:
            return round(lo + (hi - lo) * (half - acc) / v, 1)
        acc += v
    return None


def build() -> None:
    world = load_interim("_world")
    units = load_interim("_units")
    cen = load_interim("sa_census_places")
    stats = load_interim("sa_stats_census")
    reg_in = load_interim("sa_admin_regions")["regions"]
    grid = HexGrid(**world["grid"])
    proj = MapProjection(world["projection"]["min_x"], world["projection"]["max_y"], world["projection"]["margin"])
    owner, water = world["owner"], world["water"]
    codes = world["states"]
    abbr = {r["code"]: None for r in reg_in}
    from .world import ABBR  # noqa: PLC0415

    # --- cities ---------------------------------------------------------------------------------------------------
    cities = []
    for c in units["cities"]:
        pops = c["census"]
        pop = pops[3]
        if not pop:
            continue
        x, y = proj(c["lon"], c["lat"])
        cities.append({"c": c, "pop": pop, "x": x, "y": y, "name": city_name(c)})
    cities.sort(key=lambda r: -r["pop"])
    used: set[int] = set()
    out_cities = []
    for rank, r in enumerate(cities, start=1):
        c = r["c"]
        pops = c["census"]
        cell = grid.cell_at(r["x"], r["y"])
        reg = c["region"]
        ri = codes.index(reg) if reg in codes else -1

        def ok(i):
            return i >= 0 and owner[i] >= 0 and i not in used

        if not ok(cell):
            ring = [cell] if cell >= 0 else []
            seen = set(ring)
            best = None
            for _ in range(3):
                nxt = []
                for i in ring:
                    nxt += [j for j in grid.neighbours(i) if j not in seen]
                    seen.update(nxt)
                cand = [j for j in nxt if ok(j) and (ri < 0 or owner[j] == ri)] or [j for j in nxt if ok(j)]
                if cand:
                    best = min(cand, key=lambda j: math.dist(grid.center(*grid.col_row(j)), (r["x"], r["y"])))
                    break
                ring = nxt
            cell = best if best is not None else -1
        if cell >= 0:
            used.add(cell)
        series = {d[:4]: v for d, v in zip(CENSUS_DATES, pops) if v}
        growth = round(pops[3] / pops[2] - 1, 4) if pops[2] and pops[3] else None
        if growth is not None and abs(growth) > 2.0:
            growth = None
        full = f"{r['name']}, {next(s['name'] for s in world_states(reg_in) if s['code'] == reg)}"
        out_cities.append({
            "id": c["qid"], "name": r["name"], "name_ar": c.get("name_ar"), "full": full,
            "states": [ABBR[reg]], "region": reg, "kind": "city", "city_view": False, "metro": False,
            "capital": r["name"] == "Riyadh", "x": round(r["x"], 1), "y": round(r["y"], 1), "cell": cell,
            "population": r["pop"], "growth": growth, "growth_years": [2010, 2022] if growth is not None else None,
            "pop_series": series, "scope": "city", "footprint": [cell] if cell >= 0 else [],
            "ranks": {"population": rank}, "peers": [], "position_source": c["pos_source"],
        })
    out_cities = [c for c in out_cities if c["cell"] >= 0]
    # Built-up hexes around each city: the city tile spreads over the hexes that GHSL shows as built-up and populated.
    grids = load_interim("_grids")["series"]
    pop20, built20 = grids["pop"]["2020"], grids["built"]["2020"]
    hex_area = 1.5 * math.sqrt(3) * grid.radius ** 2
    taken = {c["cell"] for c in out_cities}
    for c in out_cities:
        pop = c["population"]
        rings = 6 if pop >= 5e6 else 4 if pop >= 2e6 else 3 if pop >= 1e6 else 2 if pop >= 4e5 else 1 if pop >= 1e5 else 0
        seen, frontier, spill = {c["cell"]}, [c["cell"]], []
        for _ in range(rings):
            nxt = []
            for i in frontier:
                for j in grid.neighbours(i):
                    if j in seen:
                        continue
                    seen.add(j)
                    share = built20[j] / (hex_area * 1e6)
                    if owner[j] >= 0 and water[j] == 0 and j not in taken and share >= SPILL_BUILT and pop20[j] >= SPILL_POP:
                        spill.append([j, int(pop20[j])])
                        nxt.append(j)
            frontier = nxt
        for j, _ in spill:
            taken.add(j)
        c["spill"] = spill
    print(f"    spill hexes: Riyadh {len(next(c for c in out_cities if c['name'] == 'Riyadh')['spill'])}, total {sum(len(c['spill']) for c in out_cities)}")
    write_web("cities.json", out_cities)
    city_by_id = {c["id"]: c for c in out_cities}

    # --- states ---------------------------------------------------------------------------------------------------
    # Area of a region: the governorate outlines GASTAT lists under it (the hexes it owns on the map). COD-AB region
    # outlines put Tabuk, Haql and Sharurah governorates in a neighbouring region, so their areas are not used.
    area_by_code = {r["code"]: 0 for r in reg_in}
    for k, code in enumerate(world["county_region"]):
        area_by_code[code] += units["area_km2"][k] or 0
    for r in reg_in:
        area_by_code[r["code"]] = area_by_code[r["code"]] or r["area_km2"]
    cen_regions = {REGION_BY_ABBR[v["abbr"]]: v for v in cen["regions"].values()}
    cells_by = Counter(o for o in owner if o >= 0)
    pct, cover = world["pct"], world["cover"]
    land_by: dict[int, dict] = {}
    for k in range(len(codes)):
        cells = [i for i, o in enumerate(owner) if o == k and cover[i]]
        land_by[k] = ({key: round(sum(pct[key][i] for i in cells) / len(cells) / 100, 3) for key in pct}
                      if cells else None)
    states = []
    total_pop = sum(stats["regions"][code]["population"] for code in codes)
    for k, code in enumerate(codes):
        sr = stats["regions"][code]
        hist = cen_regions[code]["census"]
        pop = sr["population"]
        # One vintage: the 2022 point is the official GASTAT region total (COD-PS); earlier censuses come from the
        # census history page. The 2022 total of that page differs for two regions, so it is not used.
        series = {d[:4]: v for d, v in zip(CENSUS_DATES[:3], hist[:3]) if v}
        series["2022"] = pop
        growth = round(pop / hist[2] - 1, 4) if hist[2] else None
        cap = city_by_id.get(CAPITALS[code])
        rname = next(r["name"] for r in reg_in if r["code"] == code)
        states.append({
            "fips": code, "abbr": ABBR[code], "name": rname, "name_ar": next(r["name_ar"] for r in reg_in if r["code"] == code),
            "capitals": [{"gmina": cap["id"], "name": cap["name"], "role": "capital"}] if cap else [],
            "population": pop, "growth": growth, "growth_years": [2010, 2022], "pop_series": series,
            "male": sr["male"], "female": sr["female"], "median_age": median_age(sr["ages"]),
            "area_km2": area_by_code[code], "density": round(pop / area_by_code[code], 1),
            "share_of_nation": round(pop / total_pop, 4), "cells": cells_by.get(k, 0), "land": land_by[k],
            "ranks": {"population": 0},
        })
    for rank, s in enumerate(sorted(states, key=lambda s: -s["population"]), start=1):
        s["ranks"]["population"] = rank
    write_web("states.json", states)

    # --- nation ---------------------------------------------------------------------------------------------------
    # The kingdom shows the newest GASTAT estimate (mid-year); its census figures stay in "census" for the comparisons
    # with the regions, which only have census figures.
    nat_hist = [sum(cen_regions[c]["census"][i] or 0 for c in codes) for i in range(3)] + [total_pop]
    ages: Counter = Counter()
    for code in codes:
        ages.update(stats["regions"][code]["ages"])
    male = sum(stats["regions"][c]["male"] for c in codes)
    census_nat = {
        "population": total_pop, "date": CENSUS_DATES[3], "growth": round(total_pop / nat_hist[2] - 1, 4),
        "growth_years": [2010, 2022], "median_age": median_age(dict(ages)), "male": male, "female": total_pop - male,
    }
    est = load_interim("sa_stats_estimates")
    year = est["last_year"]
    cur = est["years"][str(year)]
    series = {d[:4]: v for d, v in zip(CENSUS_DATES, nat_hist)}
    series.update({y: r["population"] for y, r in est["years"].items() if int(y) > 2022})
    write_web("nation.json", {
        "vintage": f"GASTAT population estimate for mid-{year} (the kingdom); census 2022-05-10 for the regions "
        "(COD-PS), governorates and cities (citypopulation.de compilation)",
        "year": year, "population_date": f"{year}-{est['reference_day']}",
        "years": {"population": year, "census": 2022, "population_2010": 2010},
        "nation": {
            "population": cur["population"], "growth": round(cur["population"] / total_pop - 1, 4),
            "growth_years": [2022, year], "pop_series": series, "median_age": median_age(cur["ages"]),
            "male": cur["male"], "female": cur["female"], "census": census_nat,
        },
        "yields": [], "industries": {},
    })

    # --- counties (governorates) -----------------------------------------------------------------------------------
    govs = load_interim("sa_admin_governorates")["governorates"]
    rows = []
    cell_of = {}
    for i, k in enumerate(world["county"]):
        if k >= 0 and k not in cell_of:
            cell_of[k] = i
    for k, g in enumerate(govs):
        pop = units["population"][k]
        area = units["area_km2"][k]
        names_ar = [m for m in units["matched"][k]]
        rows.append([g["id"], g["name"], ABBR[world["county_region"][k]], pop, area,
                     round(pop / area, 1) if pop and area else None, cell_of.get(k)])
    write_web("counties.json", {
        "vintage": "GASTAT census 2022-05-10 by governorate (citypopulation.de compilation); outlines geoBoundaries 2021",
        "fields": [
            {"key": "population", "label": "Population", "format": "int", "unit": "people", "higher_is": "neutral",
             "source": "sa_census_places", "description": "Residents on census day 2022-05-10.", "level": "gmina",
             "group": "people"},
            {"key": "density", "label": "Density", "format": "float", "unit": "people / km2", "higher_is": "neutral",
             "source": "sa_census_places", "description": "Residents per km2 of the drawn outline.", "level": "gmina",
             "group": "people"},
        ],
        "columns": ["geoid", "name", "state", "population", "area_km2", "density", "cell"],
        "rows": rows,
    })
    print(f"    {len(out_cities)} cities, {len(states)} regions, {len(rows)} governorates; census {total_pop:,}, "
          f"estimate {year} {cur['population']:,}")


def world_states(reg_in):
    return reg_in


from .units import REGION_BY_ABBR  # noqa: E402
