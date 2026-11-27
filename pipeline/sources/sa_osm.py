"""OpenStreetMap layers of Saudi Arabia from the HOT Export Tool (HDX): places, rail, airports, seaports, roads."""

from __future__ import annotations

import json
import sqlite3
import struct
import tempfile
import zipfile
from pathlib import Path

from ..core.geo import geojson_lines, geojson_rings
from ..core.source import Source, SourceInfo

BASE = "https://production-raw-data-api.s3.amazonaws.com/ISO3/SAU"
ODBL = ("Map data (c) OpenStreetMap contributors, Open Database Licence (ODbL 1.0), "
        "https://www.openstreetmap.org/copyright. Extract by the Humanitarian OpenStreetMap Team (HOT) on HDX.")
SNAPSHOT = "2026-10-12"
HDX_PAGE = "https://data.humdata.org/dataset/hotosm_sau_{}"


def _geojson(src: Source, layer: str):
    path = src.raw_dir / f"{layer}.zip"
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".geojson"))
        return json.loads(z.read(name))["features"]


def _fetch_layer(src: Source, layer: str, force: bool, fmt: str = "geojson") -> None:
    src.download(f"{BASE}/{layer}/hotosm_sau_{layer}_osm_{fmt}.zip", f"{layer}_{fmt}.zip" if fmt != "geojson" else f"{layer}.zip",
                 force=force, expect_binary=True)


def _centroid(geom: dict):
    """(lon, lat) of a point, or the mean of the outer ring's vertices of a polygon, or of a line."""
    t = geom["type"]
    if t == "Point":
        return geom["coordinates"][0], geom["coordinates"][1]
    pts = []
    if t in ("Polygon", "MultiPolygon"):
        rings = geojson_rings(geom)
        pts = rings[0] if rings else []
    elif t in ("LineString", "MultiLineString"):
        lines = geojson_lines(geom)
        pts = lines[0] if lines else []
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


class SaOsmPlaces(Source):
    info = SourceInfo(
        id="sa_osm_places",
        title="OpenStreetMap populated places of Saudi Arabia (HOT export)",
        publisher="OpenStreetMap contributors via the Humanitarian OpenStreetMap Team and HDX",
        homepage=HDX_PAGE.format("populated_places"),
        license=ODBL,
        description=f"Cities and towns (OSM place nodes, snapshot {SNAPSHOT}) with their Arabic and English names. "
        "They give positions to census cities that Wikidata does not locate.",
        used_for=["City positions and Arabic names"],
    )

    def fetch(self, force=False):
        _fetch_layer(self, "populated_places", force)

    def process(self):
        out = []
        for f in _geojson(self, "populated_places"):
            p = f["properties"]
            if p.get("place") not in ("city", "town", "village") or not (p.get("name") or p.get("name_en")):
                continue
            c = _centroid(f["geometry"])
            if c is None:
                continue
            out.append({"name": p.get("name_en") or p.get("name_latin") or p.get("name"), "name_ar": p.get("name_ar") or p.get("name"),
                        "place": p["place"], "lon": round(c[0], 4), "lat": round(c[1], 4),
                        "region": p.get("adm1_pcode"), "population": p.get("population")})
        n = sum(1 for o in out if o["place"] != "village")
        print(f"    {len(out)} named places, {n} cities and towns")
        return {"vintage": f"OpenStreetMap snapshot {SNAPSHOT}", "_files": ["populated_places.zip"], "places": out}


def _gpkg_line(blob: bytes):
    """Vertices of a LineString / MultiLineString stored in a GeoPackage geometry blob (little-endian WKB)."""
    flags = blob[3]
    env = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get((flags >> 1) & 7, 0)
    wkb = blob[8 + env:]
    end = "<" if wkb[0] == 1 else ">"
    gtype = struct.unpack(end + "I", wkb[1:5])[0] % 1000
    lines = []

    def read_line(pos):
        n = struct.unpack(end + "I", wkb[pos:pos + 4])[0]
        pts = struct.unpack(end + f"{2 * n}d", wkb[pos + 4:pos + 4 + 16 * n])
        return [(pts[2 * k], pts[2 * k + 1]) for k in range(n)], pos + 4 + 16 * n

    if gtype == 2:
        ln, _ = read_line(5)
        lines.append(ln)
    elif gtype == 5:
        n = struct.unpack(end + "I", wkb[5:9])[0]
        pos = 9
        for _ in range(n):
            pos += 5  # byte order + type of the member
            ln, pos = read_line(pos)
            lines.append(ln)
    return lines


class SaOsmTransport(Source):
    info = SourceInfo(
        id="sa_osm_transport",
        title="OpenStreetMap roads, railways, airports and seaports of Saudi Arabia (HOT export)",
        publisher="OpenStreetMap contributors via the Humanitarian OpenStreetMap Team and HDX",
        homepage=HDX_PAGE.format("roads"),
        license=ODBL,
        description=f"Motorways and trunk roads, railway lines (including the Riyadh Metro and the Haramain "
        f"high-speed line), aerodromes and seaports as mapped on {SNAPSHOT}. Roads come from the GeoPackage export; "
        "only highway=motorway and highway=trunk are read.",
        used_for=["Roads, rail, airports and seaports on the map"],
    )

    def fetch(self, force=False):
        for layer in ("railways", "airports", "sea_ports"):
            _fetch_layer(self, layer, force)
        _fetch_layer(self, "roads", force, fmt="gpkg")

    def process(self):
        rail = []
        for f in _geojson(self, "railways"):
            p = f["properties"]
            if f["geometry"]["type"] not in ("LineString", "MultiLineString"):
                continue
            for ln in geojson_lines(f["geometry"]):
                rail.append({"kind": p.get("railway"), "name": p.get("name_en") or p.get("name"),
                             "name_ar": p.get("name_ar"), "operator": None, "line": ln})
        airports = []
        for f in _geojson(self, "airports"):
            p = f["properties"]
            if p.get("aeroway") not in ("aerodrome", "heliport", "airfield"):
                continue
            c = _centroid(f["geometry"])
            if c:
                airports.append({"name": p.get("name_en") or p.get("name"), "name_ar": p.get("name_ar") or p.get("name"),
                                 "kind": p["aeroway"], "lon": round(c[0], 4), "lat": round(c[1], 4)})
        ports = []
        for f in _geojson(self, "sea_ports"):
            p = f["properties"]
            c = _centroid(f["geometry"])
            if c:
                ports.append({"name": p.get("name_en") or p.get("name"), "name_ar": p.get("name_ar") or p.get("name"),
                              "kind": p.get("port") or p.get("harbour") or "port", "lon": round(c[0], 4), "lat": round(c[1], 4)})
        # Airport and port areas: the aerodrome polygon with its runways, taxiways, aprons and terminals; port polygons.
        aero = []
        for f in _geojson(self, "airports"):
            p = f["properties"]
            kind = p.get("aeroway")
            if kind not in ("aerodrome", "runway", "taxiway", "apron", "terminal"):
                continue
            g = f["geometry"]
            if g["type"] in ("Polygon", "MultiPolygon"):
                geom = {"rings": [[list(pt) for pt in r] for r in geojson_rings(g)]}
            elif g["type"] in ("LineString", "MultiLineString"):
                geom = {"lines": [[list(pt) for pt in ln] for ln in geojson_lines(g)]}
            else:
                continue
            aero.append({"kind": kind, "name": p.get("name_en") or p.get("name"), **geom})
        port_areas = []
        for f in _geojson(self, "sea_ports"):
            g = f["geometry"]
            if g["type"] in ("Polygon", "MultiPolygon"):
                p = f["properties"]
                port_areas.append({"name": p.get("name_en") or p.get("name"), "kind": p.get("port") or p.get("harbour") or "port",
                                   "rings": [[list(pt) for pt in r] for r in geojson_rings(g)]})
        roads = []
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(self.raw_dir / "roads_gpkg.zip") as z:
                name = next(n for n in z.namelist() if n.endswith(".gpkg"))
                z.extract(name, tmp)
            db = sqlite3.connect(str(Path(tmp) / name))
            table = db.execute("SELECT table_name FROM gpkg_contents WHERE data_type='features'").fetchone()[0]
            geom_col = db.execute("SELECT column_name FROM gpkg_geometry_columns WHERE table_name=?", (table,)).fetchone()[0]
            cols = [r[1] for r in db.execute(f'PRAGMA table_info("{table}")')]
            want = [c for c in ("name", "name_en", "name_ar", "ref", "highway", "oneway", "maxspeed") if c in cols]
            sql = (f'SELECT {", ".join(chr(34) + c + chr(34) for c in want)}, "{geom_col}" FROM "{table}" '
                   "WHERE highway IN ('motorway', 'trunk')")
            for row in db.execute(sql):
                rec = dict(zip(want, row))
                for ln in _gpkg_line(row[-1]):
                    roads.append({"class": rec.get("highway"), "ref": rec.get("ref"),
                                  "name": rec.get("name_en") or rec.get("name"), "line": ln})
            db.close()
        print(f"    {len(roads)} road lines, {len(rail)} rail lines, {len(airports)} aerodromes, {len(ports)} ports")
        return {
            "vintage": f"OpenStreetMap snapshot {SNAPSHOT}",
            "_files": ["railways.zip", "airports.zip", "sea_ports.zip", "roads_gpkg.zip"],
            "roads": roads, "rail": rail, "airports": airports, "ports": ports, "aero": aero, "port_areas": port_areas,
        }


class SaOsmWells(Source):
    info = SourceInfo(
        id="sa_osm_wells",
        title="OpenStreetMap oil and gas wells of Saudi Arabia (HOT points-of-interest export)",
        publisher="OpenStreetMap contributors via the Humanitarian OpenStreetMap Team and HDX",
        homepage=HDX_PAGE.format("points_of_interest"),
        license=ODBL,
        description=f"Wells tagged man_made=petroleum_well in the OpenStreetMap snapshot of {SNAPSHOT}. Mappers have "
        "traced the wells of the big fields (Ghawar, Khurais, Shaybah and others); the count per hex shows where "
        "wells are mapped, not how many exist.",
        used_for=["Oil wells lens"],
    )

    def fetch(self, force=False):
        _fetch_layer(self, "points_of_interest", force)

    def process(self):
        out = []
        for f in _geojson(self, "points_of_interest"):
            p = f["properties"]
            if p.get("man_made") != "petroleum_well":
                continue
            c = _centroid(f["geometry"])
            if c:
                out.append({"lon": round(c[0], 4), "lat": round(c[1], 4)})
        print(f"    {len(out)} mapped wells")
        return {"vintage": f"OpenStreetMap snapshot {SNAPSHOT}", "_files": ["points_of_interest.zip"], "wells": out}
