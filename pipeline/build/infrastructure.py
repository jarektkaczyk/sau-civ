"""Saudi motorways, trunk roads, railways, seaports and airports on the hex map."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection, ring_contains
from .geom import douglas_peucker
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .world import ABBR as STATE_ABBR

REQUIRES = ["_world", "sa_osm_transport", "sa_airports", "sa_osm_pbf"]
PRODUCES = ["infrastructure.json"]

SAMPLE_KM = 4.0
SITE_RINGS = 3

ROAD_CLASSES = [
    {"id": "motorway", "name": "Motorway"},
    {"id": "trunk", "name": "Trunk road"},
]
RAIL_TIERS = [
    {"id": "main", "name": "High-speed line"},
    {"id": "secondary", "name": "Other mapped line"},
]

RULES = {
    "roads": (
        "Every road tagged highway=motorway or highway=trunk in the OpenStreetMap extract of 12 October 2026. Each line "
        "is sampled every 4 km and snapped to neighbouring hex-centre links. A link takes the best class."
    ),
    "rail": (
        "Every railway line (railway=rail) in the OpenStreetMap extract. Lines named for the Haramain High-Speed "
        "Railway use the first tier; the other mapped lines use the second tier. The Riyadh Metro and other urban "
        "rail (subway, light rail, monorail) are the third tier, with their stations."
    ),
    "ports": (
        "Seaports with a name in the OpenStreetMap extract (the HOT sea-ports layer); duplicate terminals of one "
        "port stay as listed. Ports under construction stay out. Ranked by hand-listed importance of the main "
        "commercial ports first, then the rest in alphabetical order; no cargo figures are shown."
    ),
    "airports": (
        "Airports of the OurAirports list with scheduled airline service, large before medium, then by name. No "
        "passenger figures are shown."
    ),
}


def map_projection(config: dict) -> MapProjection:
    """Build the shifted map projection from the shared interim metadata."""
    return MapProjection(**{key: config[key] for key in ("min_x", "max_y", "margin")})


def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Return the cells on the straight hex line from a to b, including both ends."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        cell = _from_axial(grid, rx, rz)
        if cell >= 0 and (not out or out[-1] != cell):
            out.append(cell)
    return out


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]]) -> list[list[int]]:
    """Sample a projected line and return runs of distinct cells."""
    runs, run = [], []

    def add(x: float, y: float) -> None:
        cell = grid.cell_at(x, y)
        if cell >= 0 and (not run or run[-1] != cell):
            run.append(cell)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / SAMPLE_KM))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    if len(run) > 1:
        runs.append(run)
    return runs


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    """Remove corner-clipping detours that make a line zigzag between two rows."""
    out = []
    for cell in run:
        while len(out) >= 2 and cell in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != cell:
            out.append(cell)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    if len(run) < 2:
        return []
    filled = [run[0]]
    for a, b in zip(run, run[1:]):
        filled.extend(hex_walk(grid, a, b)[1:])
    filled = straighten(grid, filled)
    out = []
    for a, b in zip(filled, filled[1:]):
        path = hex_walk(grid, a, b)
        for u, v in zip(path, path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


def _route_key(name: str) -> tuple:
    digits = "".join(ch for ch in (name or "") if ch.isdigit())
    return (int(digits) if digits else 99999, name or "")


def build_roads(grid: HexGrid, proj: MapProjection, owner: list[int], lines: list[dict]) -> list[list]:
    class_of: dict[tuple[int, int], int] = {}
    names: dict[tuple[int, int], Counter] = defaultdict(Counter)
    for feature in lines:
        cls = {"motorway": 0, "trunk": 1}.get(feature.get("class"))
        if cls is None:
            continue
        name = feature.get("ref") or feature.get("name")
        pts = [proj(lon, lat) for lon, lat in feature["line"]]
        for run in sample_cells(grid, pts):
            for pair in links_of(grid, run):
                a, b = pair
                if owner[a] < 0 and owner[b] < 0:
                    continue
                previous = class_of.get(pair, 9)
                if cls < previous:
                    class_of[pair] = cls
                    names[pair].clear()
                if cls == class_of.get(pair) and name:
                    names[pair][name] += 1
    out = []
    for (a, b), cls in sorted(class_of.items()):
        name = min(names[(a, b)], key=_route_key) if names[(a, b)] else None
        out.append([a, b, cls, name])
    return out


def build_rail(grid: HexGrid, proj: MapProjection, owner: list[int], lines: list[dict]) -> list[list]:
    tier_of: dict[tuple[int, int], int] = {}
    for feature in lines:
        label = " ".join(str(feature.get(k) or "") for k in ("name", "name_ar")).lower()
        tier = 0 if ("haramain" in label or "\u0627\u0644\u062d\u0631\u0645\u064a\u0646" in label) else 1
        pts = [proj(lon, lat) for lon, lat in feature["line"]]
        for run in sample_cells(grid, pts):
            for pair in links_of(grid, run):
                a, b = pair
                if owner[a] < 0 and owner[b] < 0:
                    continue
                tier_of[pair] = min(tier, tier_of.get(pair, 9))
    return [[a, b, tier] for (a, b), tier in sorted(tier_of.items())]


class Locator:
    """Place a lon/lat point and attach its Polish administrative codes."""

    def __init__(self, world: dict):
        self.world = world
        self.grid = HexGrid(**world["grid"])
        self.proj = map_projection(world["projection"])
        self.owner = world["owner"]
        self.water = world["water"]
        self.county = world["county"]
        self.gminy = world["counties"]
        self.states = world["states"]

    def nearest_land(self, cell: int, rings: int = SITE_RINGS) -> int:
        if cell < 0:
            return -1
        if self.owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            nxt = []
            for current in frontier:
                for near in self.grid.neighbours(current):
                    if near not in seen:
                        seen.add(near)
                        nxt.append(near)
            land = [near for near in nxt if self.owner[near] >= 0]
            if land:
                x, y = self.grid.center(*self.grid.col_row(cell))
                return min(land, key=lambda near: math.dist(self.grid.center(*self.grid.col_row(near)), (x, y)))
            frontier = nxt
        return -1

    def near_water(self, lon, lat) -> bool:
        """True when the point lies in or next to a water hex (a seaport stands on the coast)."""
        cell = self.grid.cell_at(*self.proj(float(lon), float(lat)))
        if cell < 0:
            return False
        return self.water[cell] != 0 or any(self.water[j] != 0 for j in self.grid.neighbours(cell))

    def place(self, lon, lat, *, keep_water: bool = False, rings: int = SITE_RINGS) -> dict | None:
        if lon is None or lat is None:
            return None
        x, y = self.proj(float(lon), float(lat))
        true_cell = self.grid.cell_at(x, y)
        land_cell = self.nearest_land(true_cell, rings)
        if land_cell < 0:
            return None
        cell = true_cell if keep_water and true_cell >= 0 else land_cell
        state_index = self.owner[land_cell]
        county_index = self.county[land_cell]
        gmina = self.gminy[county_index] if county_index >= 0 else None
        state_code = self.states[state_index] if state_index >= 0 else None
        return {
            "x": round(x, 1), "y": round(y, 1), "cell": cell,
            "gmina": gmina, "county": gmina, "powiat": gmina[:4] if gmina else None,
            "cbsa": None, "state": STATE_ABBR.get(state_code),
        }



PORT_PRIORITY = ["jeddah islamic", "king abdul", "dammam", "jubail", "jubayl", "yanbu", "ras tanura", "jazan", "ras mishab",
                 "ras al ghar", "ras al khair", "ras al-khair", "shuqayq", "qadimah", "farasan"]


def build_ports(locator: "Locator", points: list[dict]) -> list[dict]:
    def prio(p):
        n = (p.get("name") or "").lower()
        for k, key in enumerate(PORT_PRIORITY):
            if key in n or key.replace(" ", "'") in n:
                return k
        return 99

    inland = ("dry port", "saudia cargo")
    named = [p for p in points if p.get("name") and p.get("kind") != "construction" and not any(k in p["name"].lower() for k in inland)]
    named = [p for p in named if locator.near_water(p.get("lon"), p.get("lat"))]
    named.sort(key=lambda p: (prio(p), p["name"]))
    out = []
    for point in named:
        at = locator.place(point.get("lon"), point.get("lat"), keep_water=False)
        if at is None:
            continue
        out.append({"id": f"port:{len(out) + 1}", "name": point["name"], "name_ar": point.get("name_ar"),
                    "type": "seaport", "rank": len(out) + 1, "cargo_kt": None, "year": None, "status": "operating",
                    **at})
    return out


def build_airports(locator: "Locator", points: list[dict]) -> list[dict]:
    pick = [p for p in points if p["scheduled"] and p["type"] in ("large_airport", "medium_airport")]
    pick.sort(key=lambda p: (0 if p["type"] == "large_airport" else 1, p["name"]))
    out = []
    for point in pick:
        at = locator.place(point["lon"], point["lat"])
        if at is None:
            continue
        out.append({"id": f"airport:{point['icao']}", "name": point["name"], "icao": point["icao"], "iata": point["iata"],
                    "rank": len(out) + 1, "passengers": None, "freight_t": None, "year": None, "status": "operating",
                    **at})
    return out


AREA_TOL_KM = 0.015
BOX_PAD_DEG = 0.004


def _flat(proj, pts):
    xy = [proj(lon, lat) for lon, lat in pts]
    xy = douglas_peucker(xy, AREA_TOL_KM)
    return [round(v, 2) for p_ in xy for v in p_]


def _bbox(rings):
    xs = [p_[0] for r in rings for p_ in r]
    ys = [p_[1] for r in rings for p_ in r]
    return min(xs), min(ys), max(xs), max(ys)


def _inside(box, pt, pad=0.0):
    return box[0] - pad <= pt[0] <= box[2] + pad and box[1] - pad <= pt[1] <= box[3] + pad


def build_airport_areas(proj, airport_pts, aero):
    """Per airport: the aerodrome outline, runways, taxiways, aprons and terminals as flat map-km lists."""
    dromes = [a for a in aero if a["kind"] == "aerodrome" and a.get("rings")]
    out = []
    for ap in airport_pts:
        pt = (ap["lon"], ap["lat"])
        hit = None
        for d in dromes:
            ring = d["rings"][0]
            if _inside(_bbox([ring]), pt) and ring_contains([tuple(q) for q in ring], *pt):
                hit = d
                break
        if hit is None:
            near = [(math.hypot(((_bbox(d["rings"])[0] + _bbox(d["rings"])[2]) / 2 - pt[0]) * 0.9, (_bbox(d["rings"])[1] + _bbox(d["rings"])[3]) / 2 - pt[1]), d)
                    for d in dromes]
            near = [x for x in near if x[0] < 0.05]
            hit = min(near, key=lambda x: x[0])[1] if near else None
        if hit is None:
            continue
        box = _bbox(hit["rings"])
        item = {"id": ap["id"], "outline": [_flat(proj, r) for r in hit["rings"] if len(r) >= 4], "runways": [], "taxiways": [],
                "aprons": [], "terminals": []}
        for f in aero:
            if f["kind"] == "aerodrome":
                continue
            pts = [q for r in (f.get("rings") or f.get("lines") or []) for q in r]
            if not pts or not any(_inside(box, q, BOX_PAD_DEG) for q in pts[:: max(1, len(pts) // 12)]):
                continue
            if f.get("lines"):
                lst = [_flat(proj, ln) for ln in f["lines"] if len(ln) >= 2]
                key = "runways" if f["kind"] == "runway" else "taxiways" if f["kind"] == "taxiway" else None
            else:
                lst = [_flat(proj, r) for r in f["rings"] if len(r) >= 4]
                key = "aprons" if f["kind"] == "apron" else "terminals" if f["kind"] == "terminal" else "runways_poly"
                if f["kind"] == "runway":
                    key = "runway_areas"
                if f["kind"] == "taxiway":
                    key = "taxiway_areas"
            if key:
                item.setdefault(key, []).extend(lst)
        out.append(item)
    return out


def build_port_areas(proj, ports_pts, port_areas):
    out = []
    for pt in ports_pts:
        for a in port_areas:
            ring = a["rings"][0]
            if _inside(_bbox([ring]), (pt["lon"], pt["lat"]), 0.012) and (
                    ring_contains([tuple(q) for q in ring], pt["lon"], pt["lat"])
                    or math.hypot(sum(q[0] for q in ring) / len(ring) - pt["lon"], sum(q[1] for q in ring) / len(ring) - pt["lat"]) < 0.02):
                out.append({"name": pt["name"], "rings": [_flat(proj, r) for r in a["rings"] if len(r) >= 4]})
                break
    return out


def build() -> None:
    world = load_interim("_world")
    osm_payload = load_interim_payload("sa_osm_transport")
    air_payload = load_interim_payload("sa_airports")
    osm = osm_payload["data"]
    grid = HexGrid(**world["grid"])
    proj = map_projection(world["projection"])
    roads = build_roads(grid, proj, world["owner"], osm["roads"])
    rail = build_rail(grid, proj, world["owner"], osm["rail"])
    locator = Locator(world)
    pbf = load_interim("sa_osm_pbf")
    pbf_ports = []
    for pp in pbf["ports"]:
        if pp["name"] and len(pp["ring"]) >= 4:
            lon = sum(q[0] for q in pp["ring"]) / len(pp["ring"])
            lat = sum(q[1] for q in pp["ring"]) / len(pp["ring"])
            pbf_ports.append({"name": pp["name"], "name_ar": pp.get("name_ar"), "kind": "port", "lon": lon, "lat": lat, "ring": pp["ring"]})
    have = {p_["name"].lower() for p_ in osm["ports"] if p_.get("name")}
    extra = [p_ for p_ in pbf_ports if p_["name"].lower() not in have and "king abdullah" in p_["name"].lower()]
    ports = build_ports(locator, osm["ports"] + extra)
    airports = build_airports(locator, air_payload["data"]["airports"])
    def km(lines):
        tot = 0.0
        for ln in lines:
            for (x0, y0), (x1, y1) in zip(ln, ln[1:]):
                a, b = proj(x0, y0), proj(x1, y1)
                tot += math.dist(a, b)
        return round(tot)

    network = {
        "motorway_km": km(r["line"] for r in osm["roads"] if r["class"] == "motorway"),
        "trunk_km": km(r["line"] for r in osm["roads"] if r["class"] == "trunk"),
        "rail_km": km(r["line"] for r in osm["rail"]),
        "note": "Lengths of the mapped lines in OpenStreetMap; a dual carriageway counts once per carriageway.",
    }
    air_pts = [{"id": x["id"], "lon": p_["lon"], "lat": p_["lat"]} for x in airports for p_ in air_payload["data"]["airports"]
               if f"airport:{p_['icao']}" == x["id"]]
    airport_areas = build_airport_areas(proj, air_pts, osm["aero"])
    port_pts = [{"name": o["name"], "lon": p_["lon"], "lat": p_["lat"]} for o in ports for p_ in osm["ports"] if p_["name"] == o["name"]]
    port_areas = build_port_areas(proj, port_pts, osm["port_areas"])
    kept = {o["name"] for o in ports}
    for p_ in pbf_ports:
        if p_["name"] in kept and "king abdullah" in p_["name"].lower():
            port_areas.append({"name": p_["name"], "rings": [_flat(proj, p_["ring"])]})

    def thin(lines, tol):
        out = []
        for ln in lines:
            xy = douglas_peucker([proj(lon, lat) for lon, lat in ln], tol)
            if len(xy) >= 2:
                out.append(xy)
        return out

    def flat(xy):
        return [round(v, 2) for p_ in xy for v in p_]

    road_lines = []
    for cls, name in ((0, "motorway"), (1, "trunk")):
        for xy in thin([r["line"] for r in osm["roads"] if r["class"] == name], 0.08):
            road_lines.append({"cls": cls, "pts": flat(xy)})
    rail_lines = []
    for ln in osm["rail"]:
        label = " ".join(str(ln.get(k) or "") for k in ("name", "name_ar")).lower()
        tier = 0 if ("haramain" in label or "\u0627\u0644\u062d\u0631\u0645\u064a\u0646" in label) else 1
        for xy in thin([ln["line"]], 0.08):
            rail_lines.append({"tier": tier, "pts": flat(xy)})
    for ln in pbf["rail"]:
        for xy in thin([ln["line"]], 0.05):
            rail_lines.append({"tier": 2, "name": ln.get("name"), "pts": flat(xy)})
    stations = []
    for st in pbf["stations"]:
        x, y = proj(st["lon"], st["lat"])
        stations.append({"name": st["name"], "x": round(x, 2), "y": round(y, 2)})
    write_web("infrastructure.json", {
        "version": 1,
        "vintage": {"roads": osm_payload.get("vintage"), "rail": osm_payload.get("vintage"),
                    "ports": osm_payload.get("vintage"), "airports": air_payload.get("vintage")},
        "sources": ["sa_osm_transport", "sa_airports"],
        "rules": RULES, "road_classes": ROAD_CLASSES, "rail_tiers": RAIL_TIERS,
        "roads": roads, "rail": rail, "ports": ports, "airports": airports, "totals": {"network": network}, "airport_areas": airport_areas, "port_areas": port_areas,
        "road_lines": road_lines, "rail_lines": rail_lines, "stations": stations,
    })
    print(f"    {len(roads)} road links, {len(rail)} rail links, {len(ports)} ports, {len(airports)} airports; "
          f"{len(airport_areas)} airport areas, {len(port_areas)} port areas")



def check(web_dir) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    path = web_dir / "infrastructure.json"
    if not path.exists():
        return [("NOTE", "infrastructure.json not built")]
    out = []
    fail = lambda message: out.append(("FAIL", f"infrastructure.json: {message}"))
    try:
        doc = json.loads(path.read_text())
        world = json.loads((web_dir / "world.json").read_text())
    except (OSError, ValueError) as exc:
        return [("FAIL", f"infrastructure.json: cannot read output: {exc}")]
    size = int(world["grid"]["cols"]) * int(world["grid"]["rows"])
    grid = HexGrid(**world["grid"])
    for key in ("version", "vintage", "sources", "rules", "roads", "rail", "ports", "airports"):
        if key not in doc:
            fail(f"missing key {key}")
    for label, rows in (("roads", doc.get("roads") or []), ("rail", doc.get("rail") or [])):
        bad = [row for row in rows if len(row) < 3 or not (0 <= row[0] < row[1] < size) or row[1] not in grid.neighbours(row[0])]
        if bad:
            fail(f"{len(bad)} malformed or non-neighbouring {label} links")
    for label in ("ports", "airports"):
        bad = [site.get("id") for site in doc.get(label) or [] if not isinstance(site.get("cell"), int) or not 0 <= site["cell"] < size]
        if bad:
            fail(f"{len(bad)} {label} have invalid cells")
    if not any(level == "FAIL" for level, _ in out):
        out.append(("PASS", f"infrastructure: {len(doc['roads'])} road links, {len(doc['rail'])} rail links, "
                            f"{len(doc['ports'])} ports, {len(doc['airports'])} airports"))
    return out
