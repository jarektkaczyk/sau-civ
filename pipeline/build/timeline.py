"""timeline.json: the years of three lenses on the motion clock: population (GHSL, every 5 years 2000-2020), built-up
land (GHSL, every 5 years 1975-2020) and night lights (harmonised composites, every year 2014-2024).

Each series holds one integer array per date over the Saudi land cells (`cells`); the value is the lens value times
`scale`. The last date of a series matches the lens in lenses.json.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "_grids", "lenses.json"]
PRODUCES = ["timeline.json"]

SERIES = {
    # lens id: (grid key, scale, own date)
    "density": ("pop", 10, "2020"),
    "built": ("built", 10000, "2020"),
    "lights": ("ntl", 1000, "2024"),
}


def build() -> None:
    world = load_interim("_world")
    grids = load_interim("_grids")
    web = Path(__file__).resolve().parents[2] / "web" / "data"
    lenses = {l["id"]: l for l in json.loads((web / "lenses.json").read_text())["lenses"]}
    grid = HexGrid(**world["grid"])
    owner, samples = world["owner"], world["county_samples"]
    cells = [i for i in range(grid.size) if owner[i] >= 0]
    hex_area = 1.5 * math.sqrt(3) * grid.radius ** 2
    land = {}
    for i in cells:
        smp = samples[i]
        land[i] = hex_area * max((sum(1 for k in smp if k >= 0) / len(smp)) if smp else 1.0, 1 / 7)
    out = {}
    for lid, (key, scale, own) in SERIES.items():
        if lid not in lenses:
            continue
        data = grids["series"][key]
        dates = sorted(data)
        frames = []
        for d in dates:
            arr = data[d]
            if lid == "density":
                vals = [round(arr[i] / land[i] * scale)  for i in cells]
            elif lid == "built":
                vals = [round(min(1.0, arr[i] / (land[i] * 1e6)) * scale)  for i in cells]
            else:
                vals = [round(arr[i] / land[i] * scale)  for i in cells]
            frames.append(vals)
        out[lid] = {"dates": dates, "labels": dates, "own": own, "scale": scale, "domain": lenses[lid]["domain"], "values": frames}
        lens_time = {"axis": "year", "file": "timeline", "first": dates[0], "last": dates[-1], "shown": own}
        lenses[lid]["time"] = lens_time
    write_web("timeline.json", {
        "version": 1,
        "vintage": "GHSL R2023A (population 2000-2020, built-up 1975-2020); harmonised night lights 2014-2024",
        "sources": ["sa_ghsl_pop", "sa_ghsl_built", "sa_nightlights"],
        "cells": cells, "series": out,
        "rules": [
            "Population: GHS-POP people per km2 of the hex's land, every fifth year from 2000 to 2020 (modelled).",
            "Built-up land: GHS-BUILT-S share of the hex's land covered by buildings, every fifth year from 1975 to 2020.",
            "Night lights: harmonised composites, brightness per km2, every year from 2014 to 2024.",
            "Every frame uses the colour scale of its lens, so the colours compare across years.",
        ],
        "notes": [],
    })
    # the lenses carry their `time` block so the Animations panel and links know them
    doc = json.loads((web / "lenses.json").read_text())
    for l in doc["lenses"]:
        if l["id"] in out:
            l["time"] = lenses[l["id"]]["time"]
    write_web("lenses.json", doc)
    print(f"    {len(out)} series over {len(cells)} cells")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "timeline.json"
    if not path.exists():
        return [("NOTE", "timeline.json not built")]
    doc = json.loads(path.read_text())
    out = []
    n = len(doc["cells"])
    for lid, s in doc["series"].items():
        bad = [d for d, v in zip(s["dates"], s["values"]) if len(v) != n]
        out.append(("FAIL" if bad else "PASS", f"timeline {lid}: {len(s['dates'])} dates over {n} cells" + (f"; bad lengths {bad}" if bad else "")))
    return out
