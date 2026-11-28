"""OpenStreetMap Saudi Arabia extract (OpenStreetMap France): the Riyadh Metro and other urban rail, their stations, and
the port and harbour areas (King Abdullah Port and others), read with the standard-library PBF reader."""

from __future__ import annotations

import math

from ..core.geo import MAP_LAT, MAP_LON
from ..core.source import Source, SourceInfo
from . import _pbf
from ..build.geom import douglas_peucker

URL = "https://download.openstreetmap.fr/extracts/asia/saudi_arabia.osm.pbf"
FILE = "saudi_arabia.osm.pbf"
ODBL = ("Map data (c) OpenStreetMap contributors, Open Database Licence (ODbL 1.0), "
        "https://www.openstreetmap.org/copyright. Extract by OpenStreetMap France.")
URBAN_RAIL = {"subway", "light_rail", "tram", "monorail"}


PORT_NAMES = ("king abdullah port", "\u0645\u064a\u0646\u0627\u0621 \u0627\u0644\u0645\u0644\u0643 \u0639\u0628\u062f\u0627\u0644\u0644\u0647")


def is_port(t: dict) -> bool:
    name = (t.get("name:en") or t.get("name") or "").lower()
    if any(k in name for k in PORT_NAMES) and not t.get("building") and not t.get("highway"):
        return True
    return t.get("landuse") == "port" or t.get("harbour") == "yes" or t.get("industrial") == "port" or t.get("port") in ("yes", "cargo")


def keep_way(t: dict) -> bool:
    return t.get("railway") in URBAN_RAIL or is_port(t) or t.get("man_made") in ("pier", "breakwater")


def keep_node(t: dict) -> bool:
    return t.get("railway") in ("station", "halt") and (t.get("station") in ("subway", "light_rail") or t.get("subway") == "yes"
                                                          or t.get("light_rail") == "yes" or t.get("monorail") == "yes")


def ring_km2(ring) -> float:
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
    return abs(a) / 2 * kx * ky


def assemble_rings(ways):
    parts = [list(w) for w in ways if len(w) >= 2]
    rings = []
    while parts:
        ring = parts.pop()
        grew = True
        while grew and ring[0] != ring[-1]:
            grew = False
            for k, p in enumerate(parts):
                if p[0] == ring[-1]:
                    ring += p[1:]
                elif p[-1] == ring[-1]:
                    ring += p[::-1][1:]
                elif p[-1] == ring[0]:
                    ring = p[:-1] + ring
                elif p[0] == ring[0]:
                    ring = p[::-1][:-1] + ring
                else:
                    continue
                parts.pop(k)
                grew = True
                break
        if len(ring) >= 4 and ring[0] == ring[-1]:
            rings.append(ring)
    return rings


class SaOsmPbf(Source):
    info = SourceInfo(
        id="sa_osm_pbf",
        title="OpenStreetMap, Saudi Arabia extract (urban rail, port areas, power plants)",
        publisher="OpenStreetMap contributors (extract by OpenStreetMap France)",
        homepage="https://download.openstreetmap.fr/extracts/asia/saudi_arabia.osm.pbf",
        license=ODBL,
        description="The Riyadh Metro and other urban rail lines with their stations, and the port and harbour areas "
        "(King Abdullah Port, Jeddah, Dammam, Jubail, Yanbu and others) as mapped on the extract date. The same file "
        "holds the power plants of the kingdom (read by the source Power plants (OpenStreetMap)).",
        used_for=["Riyadh Metro", "Port areas", "Power plants"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        path = self.raw_dir / FILE
        stamp = _pbf.header_timestamp(path)
        print(f"    extract timestamp {stamp}")
        rels, need = [], set()
        for r in _pbf.relations(path):
            t = r["tags"]
            if t.get("type") == "route" and t.get("route") in URBAN_RAIL:
                rels.append(("route", r))
            elif t.get("type") in ("multipolygon", "boundary") and is_port(t):
                rels.append(("port", r))
            else:
                continue
            need.update(ref for ty, ref, role in r["members"] if ty == 1)
        ways = {w["id"]: w for w in _pbf.ways(path, need, keep_way)}
        nids = {n for w in ways.values() for n in w["refs"]}
        coord, stations = {}, []
        for nid, lon, lat, tags in _pbf.nodes(path, nids, keep_node):
            if nid in nids:
                coord[nid] = (lon, lat)
            if tags and keep_node(tags):
                stations.append({"name": tags.get("name:en") or tags.get("name"), "name_ar": tags.get("name:ar"), "lon": round(lon, 5), "lat": round(lat, 5)})

        def line(w):
            return [coord[n] for n in w["refs"] if n in coord]

        route_of: dict[int, list[int]] = {}
        routes = []
        for kind, r in rels:
            if kind == "route":
                t = r["tags"]
                routes.append({"id": r["id"], "name": t.get("name:en") or t.get("name"), "ref": t.get("ref"), "colour": t.get("colour"),
                               "route": t.get("route")})
                for ty, ref, role in r["members"]:
                    if ty == 1:
                        route_of.setdefault(ref, []).append(r["id"])
        rail, ports = [], []
        for w in ways.values():
            t = w["tags"]
            pts = line(w)
            if len(pts) < 2:
                continue
            if t.get("railway") in URBAN_RAIL:
                if not (MAP_LON[0] <= pts[0][0] <= MAP_LON[1] and MAP_LAT[0] <= pts[0][1] <= MAP_LAT[1]):
                    continue
                rail.append({"kind": t["railway"], "name": t.get("name:en") or t.get("name"), "routes": route_of.get(w["id"], []),
                             "line": [[round(x, 5), round(y, 5)] for x, y in douglas_peucker(pts, 0.0002)]})
            elif is_port(t) and pts[0] == pts[-1] and len(pts) >= 4:
                ports.append({"name": t.get("name:en") or t.get("name"), "name_ar": t.get("name:ar"), "ring": [[round(x, 5), round(y, 5)] for x, y in douglas_peucker(pts, 0.0002)]})
        for kind, r in rels:
            if kind != "port":
                continue
            outer = [line(ways[ref]) for ty, ref, role in r["members"] if ty == 1 and role in ("outer", "") and ref in ways]
            for ring in assemble_rings(outer):
                t = r["tags"]
                ports.append({"name": t.get("name:en") or t.get("name"), "name_ar": t.get("name:ar"),
                              "ring": [[round(x, 5), round(y, 5)] for x, y in douglas_peucker(ring, 0.0002)]})
        print(f"    {len(rail)} urban rail ways, {len(stations)} stations, {len(routes)} routes, {len(ports)} port areas")
        return {"vintage": f"OpenStreetMap, extract of {stamp[:10] if stamp else 'unknown date'}", "_files": [FILE], "timestamp": stamp,
                "rail": rail, "stations": stations, "routes": routes, "ports": ports}
