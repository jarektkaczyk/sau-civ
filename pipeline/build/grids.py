"""Puts the gridded sources on the hexes: interim "_grids" with one value per hex for each series.

* GHSL population, GHSL built-up surface and night lights come as sums on a 0.05 degree grid. Each grid cell adds to the
  hex that holds its centre; a centre in water goes to the nearest Saudi land hex among the neighbours of its hex (the shore),
  and what finds no hex is counted as lost.
* NASA POWER is a reanalysis grid: a hex takes the mean of the nearest grid values under its 7 sample points.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.region import HEX_RADIUS_KM
from ..core.store import load_interim, save_interim

REQUIRES = ["_world", "sa_ghsl_pop", "sa_ghsl_built", "sa_nightlights", "sa_climate"]
PRODUCES = ["_grids"]
MAX_RING = 1  # a grid cell in coastal water goes to a Saudi hex that touches its hex (not to one across the Gulf)


def sample_offsets():
    r = 0.6 * HEX_RADIUS_KM
    return [(0.0, 0.0)] + [(r * math.cos(math.radians(60 * k - 30)), r * math.sin(math.radians(60 * k - 30))) for k in range(6)]


class Hexes:
    def __init__(self, world):
        self.grid = HexGrid(**world["grid"])
        p = world["projection"]
        self.proj = MapProjection(p["min_x"], p["max_y"], p["margin"])
        self.owner = world["owner"]
        self.water = world["water"]
        self.land = [i for i, o in enumerate(self.owner) if o >= 0]
        self.near: dict[int, int] = {}

    def target(self, i: int, x: float, y: float) -> int:
        """The Saudi land hex that takes a grid cell centred at (x, y) in hex i, or -1."""
        if i >= 0 and self.owner[i] >= 0:
            return i
        if i < 0 or self.owner[i] == -2:
            return -1  # outside the grid, or a neighbouring country: not ours
        ring, seen = [i], {i}
        for _ in range(MAX_RING):
            nxt = []
            for a in ring:
                for b in self.grid.neighbours(a):
                    if b not in seen:
                        seen.add(b)
                        nxt.append(b)
            cand = [b for b in nxt if self.owner[b] >= 0]
            if cand:
                return min(cand, key=lambda b: math.dist(self.grid.center(*self.grid.col_row(b)), (x, y)))
            ring = nxt
        return -1


def put_sums(hx: Hexes, doc: dict, key_cache: dict | None = None) -> tuple[dict[str, list], dict]:
    """Per epoch, a per-hex list of sums, and a loss report."""
    cell, lon0, lat_top, nx, ny = doc["cell_deg"], doc["lon0"], doc["lat_top"], doc["cols"], doc["rows"]
    # hex of every non-empty grid cell, shared by all epochs
    nonzero = set()
    for g in doc["grids"].values():
        nonzero.update(k for k, v in enumerate(g) if v)
    dest = {}
    for k in nonzero:
        rw, col = divmod(k, nx)
        lon, lat = lon0 + (col + 0.5) * cell, lat_top - (rw + 0.5) * cell
        x, y = hx.proj(lon, lat)
        dest[k] = hx.target(hx.grid.cell_at(x, y), x, y)
    out, lost = {}, {}
    for ep, g in doc["grids"].items():
        arr = [0] * hx.grid.size
        total = lost_sum = 0
        for k in nonzero:
            v = g[k]
            if not v:
                continue
            total += v
            h = dest[k]
            if h >= 0:
                arr[h] += v
            else:
                lost_sum += v
        out[ep] = arr
        lost[ep] = {"total": total, "lost": lost_sum}
    return out, lost


def mean_at_samples(hx: Hexes, doc: dict, layer: str) -> list:
    """Mean of a lon/lat grid layer under the 7 sample points of each Saudi land hex (None elsewhere)."""
    rows = doc["layers"][layer]
    lon0, lat_top, cols, n = doc["lon0"], doc["lat_top"], doc["cols"], doc["rows_n"]
    sx, sy = doc.get("step_x", doc.get("step")), doc.get("step_y", doc.get("step"))
    out = [None] * hx.grid.size
    offs = sample_offsets()
    for i in hx.land:
        cx, cy = hx.grid.center(*hx.grid.col_row(i))
        vals = []
        for dx, dy in offs:
            lon, lat = hx.proj.inverse(cx + dx, cy + dy)
            r, c = int(round((lat_top - lat) / sy)), int(round((lon - lon0) / sx))
            if 0 <= r < n and 0 <= c < cols and rows[r][c] is not None:
                vals.append(rows[r][c])
        if vals:
            out[i] = round(sum(vals) / len(vals), 2)
    return out


def build() -> None:
    world = load_interim("_world")
    hx = Hexes(world)
    series = {}
    report = {}
    for sid, key in (("sa_ghsl_pop", "pop"), ("sa_ghsl_built", "built"), ("sa_nightlights", "ntl")):
        doc = load_interim(sid)
        sums, lost = put_sums(hx, doc)
        series[key] = sums
        report[key] = lost
        last = str(doc["epochs"][-1])
        tl = lost[last]
        print(f"    {key}: {tl['total']:,} in the window, {tl['lost']:,} ({100 * tl['lost'] / max(tl['total'], 1):.1f}%) "
              "on no Saudi land hex (neighbouring countries, sea)")
    try:
        clim = load_interim("sa_climate")
        climate = {k: mean_at_samples(hx, clim, k) for k in clim["layers"]}
    except FileNotFoundError:
        print("    sa_climate not processed yet: no climate lenses")
        climate = {}
    save_interim("_grids", {"series": series, "loss": report, "climate": climate,
                            "epochs": {"pop": load_interim("sa_ghsl_pop")["epochs"],
                                       "built": load_interim("sa_ghsl_built")["epochs"],
                                       "ntl": load_interim("sa_nightlights")["epochs"]}})
