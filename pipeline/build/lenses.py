"""lenses.json: per-hex values for every lens, with legend ramp, domain, unit and source.

Every value sits on a Saudi land hex (world.json owner >= 0); other hexes are null.

Groups: people (census 2022 by region and governorate, modelled population), cities (built-up surface, night lights),
climate (NASA POWER), land (relief and land cover), reach (distance to roads, rail and cities).
"""

from __future__ import annotations

import math
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web

REQUIRES = ["_world", "_grids", "_units", "states.json", "counties.json", "sa_osm_transport", "sa_ghsl_pop",
            "sa_ghsl_built", "sa_nightlights", "sa_climate", "sa_stats_census", "sa_census_places", "sa_osm_wells"]
PRODUCES = ["lenses.json"]

GROUPS = [
    {"id": "people", "name": "People"},
    {"id": "cities", "name": "Cities"},
    {"id": "climate", "name": "Climate"},
    {"id": "land", "name": "Land"},
    {"id": "reach", "name": "Reach"},
    {"id": "energy", "name": "Energy"},
]

R = {  # ramps, dark to light
    "plum": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
    "teal": ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"],
    "mako": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"],
    "violet": ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"],
    "fire": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"],
    "built": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
    "heat": ["#2a1b5c", "#2f5aa5", "#6fb0a0", "#e8d36a", "#e8823a", "#b3262e"],
    "cold": ["#b3262e", "#e8823a", "#e8d36a", "#6fb0a0", "#2f5aa5", "#2a1b5c"],
    "rain": ["#2b1d0e", "#6e4a1a", "#b58a3a", "#9cc27a", "#3a9a8a", "#16508a"],
    "relief": ["#4b3a26", "#8a6a3a", "#c4a461", "#e4d6a0", "#bfc9c4", "#f4f4f2"],
    "forest": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
    "farm": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
    "sand": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
    "night": ["#05060f", "#1a1f4a", "#3a3f9a", "#8a6fd8", "#f0c860", "#fffbe0"],
    "reach": ["#fff3a8", "#f9b24a", "#e0645e", "#9a3b8a", "#4b2377", "#1b1035"],
}
DOMAIN_NOTE = "Colours span the 2nd to 98th percentile of hexes; values beyond are drawn at the end colours."  # Almanac only
DEG = "\u00b0C"


# lens id -> (legend text: what the colours mean, legend caveat or None). Sources and methods stay in `method`.
MEANING = {
    "density": ("People per km2 of land, 2020.", None),
    "pop_growth": ("Change in residents from 2000 to 2020. Blank: very few people in 2000.", None),
    "region_density": ("People per km2 in each region, census 2022.", "Per region."),
    "region_growth": ("Change in residents of each region from the 2010 census to the 2022 census.", "Per region."),
    "median_age": ("Median age of each region's residents, census 2022.", "Per region."),
    "male_share": ("Men as a share of residents in each region, census 2022.", "Per region."),
    "gov_density": ("People per km2 in each governorate, census 2022.", "Per governorate."),
    "built": ("Share of land covered by buildings, 2020.", None),
    "built_growth": ("Land newly built over between 2000 and 2020, in km2.", None),
    "lights": ("Night-time brightness per km2, 2024.", "Gas flares and oil fields glow as well as towns."),
    "lights_growth": ("Change in night-time brightness from 2014 to 2024. Blank: almost no light in 2014.", None),
    "tmean": ("Average temperature over the year.", None),
    "tmax": ("Average daytime high of the hottest month.", None),
    "tmin": ("Average night-time low of the coldest month.", None),
    "rain": ("Rainfall per year.", None),
    "elevation": ("Average height above sea level.", None),
    "peak": ("Height of the highest point in the hex.", None),
    "farmland": ("Share of land under crops: oases, date groves and irrigation circles.", None),
    "greenery": ("Share of land with trees, scrub, grass or wetland.", None),
    "desert": ("Share of land that is bare sand, gravel or rock.", None),
    "oil_wells": ("Oil wells traced on the map.", None),
    "road_distance": ("Straight-line distance to the nearest motorway or trunk road.", None),
    "rail_distance": ("Straight-line distance to the nearest railway line.", None),
    "city_distance": ("Straight-line distance to the nearest city of 100,000 people or more.", None),
}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


class Segments:
    """Nearest distance (km) from a point to a set of polylines, with a coarse bucket index."""

    B = 50.0

    def __init__(self, lines_xy):
        self.b: dict[tuple[int, int], list] = {}
        for pts in lines_xy:
            for p, q in zip(pts, pts[1:]):
                for bx in range(int(min(p[0], q[0]) // self.B), int(max(p[0], q[0]) // self.B) + 1):
                    for by in range(int(min(p[1], q[1]) // self.B), int(max(p[1], q[1]) // self.B) + 1):
                        self.b.setdefault((bx, by), []).append((p, q))

    @staticmethod
    def _d(pt, p, q):
        (px, py), (ax, ay), (bx, by) = pt, p, q
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if not L2 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        return math.hypot(px - ax - t * dx, py - ay - t * dy)

    def nearest(self, pt, max_km=400.0):
        r = 0
        best = None
        cx, cy = int(pt[0] // self.B), int(pt[1] // self.B)
        while r * self.B <= max_km:
            for bx in range(cx - r, cx + r + 1):
                for by in range(cy - r, cy + r + 1):
                    if max(abs(bx - cx), abs(by - cy)) != r:
                        continue
                    for p, q in self.b.get((bx, by), ()):
                        d = self._d(pt, p, q)
                        if best is None or d < best:
                            best = d
            if best is not None and best <= r * self.B:
                return best
            r += 1
        return best


def build() -> None:
    world = load_interim("_world")
    grids = load_interim("_grids")
    units = load_interim("_units")
    grid = HexGrid(**world["grid"])
    p = world["projection"]
    proj = MapProjection(p["min_x"], p["max_y"], p["margin"])
    owner, county = world["owner"], world["county"]
    land = [i for i in range(grid.size) if owner[i] >= 0]
    hex_area = 1.5 * math.sqrt(3) * grid.radius ** 2
    samples = world["county_samples"]
    land_km2 = {}
    for i in land:
        smp = samples[i]
        share = (sum(1 for k in smp if k >= 0) / len(smp)) if smp else 1.0
        land_km2[i] = hex_area * max(share, 1 / 7)

    import json  # noqa: PLC0415

    web = Path(__file__).resolve().parents[2] / "web" / "data"
    states = json.loads((web / "states.json").read_text())
    govs = json.loads((web / "counties.json").read_text())
    world_json = json.loads((web / "world.json").read_text())
    elev, elev_max = world_json["elev"], world_json["elev_max"]
    pct = world["pct"]

    def per_hex(fn, digits=2):
        out = [None] * grid.size
        for i in land:
            v = fn(i)
            out[i] = None if v is None else round(v, digits)
        return out

    S = grids["series"]
    pop, built, ntl = S["pop"], S["built"], S["ntl"]
    lenses = []

    def add(lid, group, name, values, *, unit, fmt, ramp, scale="linear", source, desc, icon=None, emoji=None,
            note=None, short=None, domain=None, higher="neutral"):
        lens = {"id": lid, "group": group, "name": name, "unit": unit, "format": fmt, "scale": scale, "ramp": R[ramp],
                "higher_is": higher, "source": source, "description": desc, "values": values}
        if icon:
            lens["icon"] = icon
        if emoji:
            lens["emoji"] = emoji
        if note:
            lens["note"] = note
        if short:
            lens["short_name"] = short
        if domain:
            lens["domain"] = domain
        if not any(v is not None for v in values):
            print(f"    lens {lid}: no data")
            return
        lenses.append(lens)

    # --- people -----------------------------------------------------------------------------------------------------
    add("density", "people", "Density", per_hex(lambda i: pop["2020"][i] / land_km2[i], 1), unit="people / km2",
        fmt="float", ramp="plum", scale="log", source="sa_ghsl_pop", icon="l-density", emoji="\U0001F465",
        desc="Residents per km2 of the hex's land in 2020 (GHSL GHS-POP R2023A, 1 km, modelled).",
        note="Modelled from census figures and built-up surface, not counted.", domain=[0.1, 500])
    add("pop_growth", "people", "Change 2000-2020", per_hex(
        lambda i: (pop["2020"][i] / pop["2000"][i] - 1) if pop["2000"][i] >= 300 else None, 3),
        unit="population change", fmt="pct", ramp="teal", source="sa_ghsl_pop", icon="l-growth", emoji="\U0001F4C8",
        desc="Modelled residents in 2020 divided by those in 2000, minus 1 (GHSL GHS-POP R2023A). Blank: under 300 "
        "people in 2000.", note="Modelled from census figures and built-up surface, not counted. Both years follow the "
        "national totals.", domain=[-0.2, 3.0])

    region_of = owner

    def state_value(key):
        def f(i):
            v = states[region_of[i]].get(key)
            return v
        return f

    add("region_density", "people", "Region density 2022", per_hex(state_value("density"), 1), unit="people / km2",
        fmt="float", ramp="plum", scale="log", source="sa_stats_census", icon="l-density", emoji="\U0001F465",
        desc="Census population of the region on 2022-05-10 (GASTAT) divided by the area of the governorate "
        "outlines GASTAT lists under the region.",
        note="Per region.", short="Region density")
    add("region_growth", "people", "Region change 2010-2022", per_hex(state_value("growth"), 3), unit="population change",
        fmt="pct", ramp="teal", source="sa_census_places", icon="l-growth", emoji="\U0001F4C8",
        desc="Census population of the region on 2022-05-10 divided by the census population of 2010-04-28, minus 1 "
        "(GASTAT). Both counts include Saudi and non-Saudi residents.", note="Per region.", short="Region change")
    add("median_age", "people", "Median age", per_hex(state_value("median_age"), 1), unit="years", fmt="years",
        ramp="mako", source="sa_stats_census", icon="l-age", emoji="\U0001F382",
        desc="Median age of the region's residents at the 2022 census, worked out from the five-year age groups by "
        "linear interpolation inside the group that holds the middle resident.", note="Per region.")

    def male_share(i):
        s = states[region_of[i]]
        return s["male"] / (s["male"] + s["female"])

    add("male_share", "people", "Share of men", per_hex(male_share, 3), unit="share of residents", fmt="pct", ramp="violet",
        source="sa_stats_census", icon="l-foreign-born", emoji="\U0001F468",
        desc="Men as a share of all residents at the 2022 census (GASTAT; Saudi and non-Saudi together). The "
        "differences between regions follow the number of working-age men who live in the kingdom for work.",
        note="Per region.")
    gpop = units["population"]
    garea = units["area_km2"]

    def gov_density(i):
        k = county[i]
        if k < 0 or not gpop[k] or not garea[k]:
            return None
        return gpop[k] / garea[k]

    add("gov_density", "people", "Governorate density", per_hex(gov_density, 1), unit="people / km2", fmt="float",
        ramp="plum", scale="log", source="sa_census_places", icon="l-density", emoji="\U0001F465",
        desc="Census population of the governorate on 2022-05-10 divided by the area of its drawn outline. Blank: "
        "no census figure could be placed on the outline.", note="Per governorate.", short="Governorate density",
        domain=[0.2, 400])

    # --- cities -----------------------------------------------------------------------------------------------------
    add("built", "cities", "Built-up land", per_hex(lambda i: min(1.0, built["2020"][i] / (land_km2[i] * 1e6)), 4),
        unit="share of land", fmt="pct", ramp="built", scale="log", source="sa_ghsl_built", icon="l-developed",
        emoji="\U0001F3D9", desc="Building footprint as a share of the hex's land in 2020 (GHSL GHS-BUILT-S R2023A, 1 km).",
        domain=[0.0005, 0.12])

    def built_gain(i):
        return max(0.0, (built["2020"][i] - built["2000"][i]) / 1e6)

    add("built_growth", "cities", "Built-up growth 2000-2020", per_hex(built_gain, 2), unit="km2 added", fmt="float",
        ramp="fire", scale="log", source="sa_ghsl_built", icon="l-growth", emoji="\U0001F3D7",
        desc="Building footprint added between 2000 and 2020 in km2 (GHSL GHS-BUILT-S R2023A).",
        note="Blank: no built-up land was added.", domain=[0.01, 20])
    add("lights", "cities", "Night lights", per_hex(lambda i: ntl["2024"][i] / land_km2[i], 3), unit="brightness per km2",
        fmt="float", ramp="night", scale="log", source="sa_nightlights", emoji="\U0001F303",
        desc="Sum of night-light digital numbers above 7 per km2 in 2024 (harmonised DMSP and VIIRS composites).",
        note="Gas flares and oil fields glow as well as towns.", domain=[0.1, 40])

    def lights_growth(i):
        a, b = ntl["2014"][i], ntl["2024"][i]
        return (b / a - 1) if a >= 30 else None

    add("lights_growth", "cities", "Light growth 2014-2024", per_hex(lights_growth, 3), unit="change", fmt="pct",
        ramp="teal", source="sa_nightlights", icon="l-growth", emoji="\U0001F4A1",
        desc="Night-light sum in 2024 divided by the sum in 2014, minus 1 (harmonised composites; both years on the "
        "VIIRS-like scale). Blank: almost no light in 2014.", domain=[-0.4, 3.0])

    # --- climate ----------------------------------------------------------------------------------------------------
    C = grids["climate"] or {k: [None] * grid.size for k in ("tmean", "tmax_warm", "tmin_cold", "rain")}
    add("tmean", "climate", "Mean temperature", C["tmean"], unit=DEG, fmt="float", ramp="heat", source="sa_climate",
        emoji="\U0001F321", desc="Annual mean temperature, 2001-2025 average (NASA POWER, MERRA-2 grid of 0.5 by 0.625 degrees).",
        note=None, short="Mean temperature")
    add("tmax", "climate", "Hottest month", C["tmax_warm"], unit=DEG, fmt="float", ramp="heat", source="sa_climate",
        emoji="\U0001F525", desc="Mean daily maximum of the warmest month, 2001-2025 average (NASA POWER).",
        note=None)
    add("tmin", "climate", "Coldest month", C["tmin_cold"], unit=DEG, fmt="float", ramp="cold", source="sa_climate",
        emoji="\u2744", desc="Mean daily minimum of the coldest month, 2001-2025 average (NASA POWER).",
        note=None)
    add("rain", "climate", "Rainfall", C["rain"], unit="mm per year", fmt="int", ramp="rain", scale="log",
        source="sa_climate", emoji="\U0001F327", desc="Annual rainfall, 2001-2025 average (NASA POWER).",
        note=None, domain=[20, 400])

    # --- land -------------------------------------------------------------------------------------------------------
    add("elevation", "land", "Elevation", per_hex(lambda i: max(elev[i], 0), 0), unit="m", fmt="int", ramp="relief",
        source="sa_geo_etopo", emoji="\u26f0", desc="Mean height of the hex above sea level (NOAA ETOPO 2022, 60 arc-second).",
        domain=[0, 2000])
    add("peak", "land", "Highest point", per_hex(lambda i: elev_max[i], 0), unit="m", fmt="int", ramp="relief",
        source="sa_geo_etopo", emoji="\U0001F3D4", desc="Height of the highest ETOPO 2022 sample in the hex.",
        domain=[0, 2800])

    def share(keys):
        return lambda i: sum(pct[k][i] for k in keys) / 100 if world["cover"][i] else None

    add("farmland", "land", "Farmland", per_hex(share(["crop"]), 2), unit="share of land", fmt="pct", ramp="farm",
        scale="log", source="sa_geo_worldcover", icon="l-farmland", emoji="\U0001F69C",
        desc="Share of the hex's land in cropland (ESA WorldCover 2021): oases, date groves and irrigation circles.",
        domain=[0.005, 0.4])
    add("greenery", "land", "Trees, scrub and grass", per_hex(share(["forest", "shrub", "pasture", "grass", "wetland"]), 2),
        unit="share of land", fmt="pct", ramp="forest", scale="log", source="sa_geo_worldcover", icon="l-forest",
        emoji="\U0001F333", desc="Share of the hex's land with tree cover, shrubland, grassland or wetland (ESA "
        "WorldCover 2021).", domain=[0.01, 0.7])
    add("desert", "land", "Bare desert", per_hex(share(["barren"]), 2), unit="share of land", fmt="pct", ramp="sand",
        source="sa_geo_worldcover", emoji="\U0001F3DC",
        desc="Share of the hex's land that is bare or sparsely vegetated: sand, gravel, rock and lava (ESA WorldCover "
        "2021).", domain=[0.3, 1.0])

    # --- energy -----------------------------------------------------------------------------------------------------
    wells = load_interim("sa_osm_wells")["wells"]
    count = [0] * grid.size
    for wl in wells:
        x, y = proj(wl["lon"], wl["lat"])
        c = grid.cell_at(x, y)
        if c >= 0 and owner[c] >= 0:
            count[c] += 1
    add("oil_wells", "energy", "Mapped oil wells", per_hex(lambda i: count[i], 0), unit="wells", fmt="int",
        ramp="fire", scale="log", source="sa_osm_wells", emoji="\U0001F6E2",
        desc="Wells tagged as petroleum wells in OpenStreetMap on 2026-10-12, counted per hex.",
        note="Counts what mappers have traced, not every well.", domain=[1, 60])

    # --- reach ------------------------------------------------------------------------------------------------------
    osm = load_interim("sa_osm_transport")

    def to_xy(line):
        return [proj(lon, lat) for lon, lat in line]

    roads = Segments(to_xy(r["line"]) for r in osm["roads"])
    rail = Segments(to_xy(r["line"]) for r in osm["rail"])
    cities = [(proj(c["lon"], c["lat"]), c["census"][3]) for c in units["cities"] if (c["census"][3] or 0) >= 100000]
    centers = {i: grid.center(*grid.col_row(i)) for i in land}
    add("road_distance", "reach", "Distance to a motorway or trunk road", per_hex(
        lambda i: roads.nearest(centers[i]), 0), unit="km", fmt="int", ramp="reach", scale="log", source="sa_osm_transport",
        emoji="\U0001F6E3", desc="Straight-line distance from the hex centre to the nearest mapped motorway or trunk road "
        "(OpenStreetMap, 12 October 2026).", short="Distance to a road", domain=[1, 250], higher="bad")
    add("rail_distance", "reach", "Distance to a railway", per_hex(lambda i: rail.nearest(centers[i], 800), 0), unit="km",
        fmt="int", ramp="reach", scale="log", source="sa_osm_transport", emoji="\U0001F686",
        desc="Straight-line distance from the hex centre to the nearest mapped railway line (OpenStreetMap, 12 October "
        "2026).", short="Distance to rail", domain=[2, 600], higher="bad")
    add("city_distance", "reach", "Distance to a city of 100,000", per_hex(
        lambda i: min(math.dist(centers[i], xy) for xy, _ in cities), 0), unit="km", fmt="int", ramp="reach", scale="log",
        source="sa_census_places", emoji="\U0001F3D9",
        desc="Straight-line distance from the hex centre to the nearest city with 100,000 or more residents at the 2022 "
        "census.", short="Distance to a city", domain=[10, 500], higher="bad")

    # The legend shows what the colours mean (description, note); sources and methods go to the Almanac (method).
    for lens in lenses:
        meaning, note = MEANING[lens["id"]]
        lens["method"] = " ".join(x for x in (lens["description"], lens.get("note")) if x)
        lens["description"] = meaning
        if note:
            lens["note"] = note
        else:
            lens.pop("note", None)
    for lens in lenses:
        if "domain" not in lens:
            lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["scale_note"] = DOMAIN_NOTE
    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    vint = ("GASTAT census 2022-05-10; GHSL R2023A (population 2000-2020, built-up 1975-2020); night lights 2014-2024; "
            "NASA POWER climatology 2001-2025; ESA WorldCover 2021; ETOPO 2022; OpenStreetMap 2026-10-12")
    write_web("lenses.json", {"vintage": vint, "groups": groups, "lenses": lenses})
    print(f"    {len(lenses)} lenses: " + ", ".join(l["id"] for l in lenses))


def check(web_dir) -> list[tuple[str, str]]:
    """Lens shape, units and coverage (pipeline.check validates the general contract)."""
    import json

    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json missing")]
    doc = json.loads(path.read_text())
    out = []
    lenses = doc.get("lenses", [])
    for lens in lenses:
        for key in ("id", "group", "name", "unit", "format", "scale", "ramp", "domain", "source", "description", "values"):
            if key not in lens:
                out.append(("FAIL", f"lens {lens.get('id')}: missing {key}"))
        vals = [v for v in lens.get("values") or [] if v is not None]
        if vals:
            vals.sort()
            out.append(("PASS", f"lens {lens['id']}: {len(vals)} hexes, median {vals[len(vals) // 2]}"))
        else:
            out.append(("FAIL", f"lens {lens.get('id')}: no values"))
    if len(lenses) < 20:
        out.append(("WARN", f"{len(lenses)} lenses (target 20)"))
    return out
