"""Power plants of the ENERGY_COUNTRY from OpenStreetMap: every power=plant with its energy source, electrical output,
start date and end date where the mappers recorded them.

Saudi Arabia (this map): the plants are read from the OpenStreetMap France extract of the kingdom that source
sa_osm_pbf already caches, not from the Overpass API. The extract holds exactly the country (no foreign plants to cut
off) and needs no network that Overpass allows. The Overpass path below stays for a port that has no extract: it is used
when answers are cached in data/raw/energy_osm/plants/."""

from __future__ import annotations

import datetime
import re

import json

from ..core.paths import RAW
from . import _pbf

from ..core.source import Source, SourceInfo
from .energy_common import bands, country_area, overpass, overpass_ok, parse_mw, tech_of, year_of
from .energy_config import ENERGY_COUNTRY

ODBL = ("Map data (c) OpenStreetMap contributors, available under the Open Database Licence (ODbL 1.0), "
        "https://www.openstreetmap.org/copyright.")


# Names that say the plant is not built yet: "under construction", the Arabic words for it, an "EPC Project".
UNDER_CONSTRUCTION = re.compile("under construction|\\bEPC\\b|\u062a\u062d\u062a \u0627\u0644[\u0625\u0627]\u0646\u0634\u0627\u0621", re.I)


def aliases(tags: dict) -> list[str]:
    """Other names of an OSM plant: alt_name, old_name, official_name, short_name, name:vi (";" lists), and the last
    part of a source or website link when it is a slug of three words or more
    (".../nha-may-dien-gio-hung-hai-gia-lai/" -> "nha may dien gio hung hai gia lai")."""
    out = []
    for k in ("alt_name", "old_name", "official_name", "short_name", "name:vi"):
        out += [v.strip() for v in str(tags.get(k) or "").split(";") if v.strip()]
    for k in ("source", "website"):
        v = str(tags.get(k) or "")
        if v.startswith("http"):
            slug = v.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
            words = [w for w in re.split(r"[-_]", slug.split(".")[0]) if w.isalpha()]
            if len(words) >= 3:
                out.append(" ".join(words))
    return [v for v in dict.fromkeys(out) if v != tags.get("name")]


def plant_point(el: dict) -> dict | None:
    """One Overpass element -> a plant dict, or None without a position or a known energy source."""
    tags = el.get("tags") or {}
    if "lat" in el and "lon" in el:
        lon, lat = el["lon"], el["lat"]
    elif el.get("center"):
        lon, lat = el["center"]["lon"], el["center"]["lat"]
    else:
        return None
    tech = tech_of(tags.get("plant:source"), tags.get("generator:source"))
    if tech is None:
        return None
    mw = parse_mw(tags.get("plant:output:electricity"))
    end = year_of(tags.get("end_date"), tags.get("disused:start_date"))
    building = (any(k in tags for k in ("construction:power", "planned:power", "proposed:power"))
                or tags.get("construction") == "power" or tags.get("landuse") == "construction"
                or UNDER_CONSTRUCTION.search(f"{tags.get('name') or ''} {tags.get('name:en') or ''}"))
    status = ("retired" if end or any(k.startswith(("disused:", "abandoned:")) for k in tags)
              else "planned" if building else "operating")  # planned: in construction or proposed, never drawn
    return {"id": f"osm:{el['type']}/{el['id']}", "tech": tech, "name": tags.get("name:en") or tags.get("name") or None,
            "name_en": tags.get("name:en") or None, "name_local": tags.get("name") or None, "aliases": aliases(tags), "owner": tags.get("operator") or None, "mw": None if mw is None else round(mw, 2),
            "start": year_of(tags.get("start_date"), tags.get("opening_date")), "end": end, "status": status,
            "lon": round(lon, 5), "lat": round(lat, 5)}


def future_planned(points: list, stamp: str) -> None:
    """An OSM plant whose start_date lies after the extract date is not built yet (mappers often leave out the
    construction tag): it is planned, so it never stretches the clock past the present."""
    now = int(stamp[:4]) if stamp[:4].isdigit() else datetime.date.today().year
    for p in points:
        if p["start"] and p["start"] > now and p["status"] == "operating":
            p["status"] = "planned"


class EnergyOsm(Source):
    info = SourceInfo(
        id="energy_osm",
        title="Power plants (OpenStreetMap)",
        publisher="OpenStreetMap contributors (extract by OpenStreetMap France)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0. " + ODBL,
        description="Every power plant mapped in OpenStreetMap, with its energy source, its electrical output and its "
        "start year where they are recorded. Read from the OpenStreetMap France extract of the kingdom (file listed under "
        "the extract source); plants whose start year lies after the extract date count as planned.",
        used_for=["Power plants by year", "Power capacity", "Power plants on the map"],
    )

    def _paths(self, force=False):
        paths = []
        for s, w, n, e in bands():
            q = (f"[out:json][timeout:180];{country_area()}"
                 f'(nwr["power"="plant"](area.c)({s},{w},{n},{e}););out tags center qt;')
            paths.append(overpass(self, q, f"plants/{ENERGY_COUNTRY['iso2']}_{s:g}_{w:g}.json", force=force))
        return paths

    def fetch(self, force=False):
        if self._pbf_path():
            print(f"    plants come from the {self.PBF[0]} extract; no Overpass query")
            return
        self._paths(force=force)

    def _cached(self) -> list:
        """The band answers when all are cached; else every complete cached Overpass answer in plants/ (for example
        answers of an earlier band layout), so a run without Overpass access still processes."""
        want = [self.raw_dir / f"plants/{ENERGY_COUNTRY['iso2']}_{s:g}_{w:g}.json" for s, w, _n, _e in bands()]
        if all(p.exists() and overpass_ok(p) for p in want):
            return want
        got = sorted(p for p in (self.raw_dir / "plants").glob("*.json") if overpass_ok(p))
        if not got:
            return self._paths()
        print(f"    using {len(got)} cached Overpass answers (run fetch energy_osm --force for the newest data)")
        return got

    PBF = ("sa_osm_pbf", "saudi_arabia.osm.pbf")

    def _pbf_path(self):
        path = RAW / self.PBF[0] / self.PBF[1]
        return path if path.exists() else None

    def _elements_from_pbf(self, path) -> tuple[list, str]:
        """Overpass-shaped elements ({type, id, tags, lat, lon} or center) of every power=plant node, way and
        multipolygon relation of the extract. A way or relation sits at the mean of its nodes."""
        stamp = _pbf.header_timestamp(path) or ""
        rels = [r for r in _pbf.relations(path) if r["tags"].get("power") == "plant"]
        member_ways = {ref for r in rels for ty, ref, role in r["members"] if ty == 1}
        ways = {w["id"]: w for w in _pbf.ways(path, member_ways, lambda t: t.get("power") == "plant")}
        nids = {n for w in ways.values() for n in w["refs"]}
        coord, tagged = {}, []
        for nid, lon, lat, tags in _pbf.nodes(path, nids, lambda t: t.get("power") == "plant"):
            if nid in nids:
                coord[nid] = (lon, lat)
            if tags and tags.get("power") == "plant":
                tagged.append({"type": "node", "id": nid, "tags": tags, "lat": lat, "lon": lon})

        def centre(wids):
            pts = [coord[n] for wid in wids if wid in ways for n in ways[wid]["refs"] if n in coord]
            if not pts:
                return None
            return {"lon": sum(x for x, _ in pts) / len(pts), "lat": sum(y for _, y in pts) / len(pts)}

        out = list(tagged)
        used = set()
        for r in rels:
            c = centre([ref for ty, ref, role in r["members"] if ty == 1])
            if c:
                out.append({"type": "relation", "id": r["id"], "tags": r["tags"], "center": c})
                used.update(ref for ty, ref, role in r["members"] if ty == 1)
        for wid, w in ways.items():
            if w["tags"].get("power") != "plant" or wid in used and not w["tags"].get("name"):
                continue
            c = centre([wid])
            if c:
                out.append({"type": "way", "id": wid, "tags": w["tags"], "center": c})
        return out, stamp

    def process(self):
        pbf = self._pbf_path()
        if pbf and not any((self.raw_dir / "plants").glob("*.json")):
            els, stamp = self._elements_from_pbf(pbf)
            points = [pt for pt in map(plant_point, els) if pt]
            future_planned(points, stamp)
            print(f"    {len(points)} plants from the {self.PBF[0]} extract of {stamp[:10]}; {sum(1 for p in points if p['mw'])} "
                  f"with an output, {sum(1 for p in points if p['start'])} with a start year")
            return {"vintage": f"OpenStreetMap, extract of {stamp[:10]}" if stamp else "OpenStreetMap", "points": points,
                    "notes": [ODBL], "_files": []}
        paths = self._cached()
        seen, points, stamps = set(), [], []
        for p in paths:
            doc = json.loads(p.read_text(encoding="utf-8"))
            ts = (doc.get("osm3s") or {}).get("timestamp_osm_base")
            if ts:
                stamps.append(ts)
            for el in doc.get("elements", []):
                key = (el.get("type"), el.get("id"))
                if key in seen:
                    continue
                seen.add(key)
                pt = plant_point(el)
                if pt:
                    points.append(pt)
        stamp = max(stamps) if stamps else ""
        print(f"    {len(points)} plants; {sum(1 for p in points if p['mw'])} with an output, "
              f"{sum(1 for p in points if p['start'])} with a start year")
        return {"vintage": f"OpenStreetMap extract {stamp[:10]}" if stamp else "OpenStreetMap", "points": points,
                "notes": [ODBL], "_files": [str(p.relative_to(self.raw_dir)) for p in paths]}
