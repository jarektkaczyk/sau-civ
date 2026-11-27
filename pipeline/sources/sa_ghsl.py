"""Global Human Settlement Layer (JRC, release R2023A): population and built-up surface, 1 km, by 5-year epoch.

The 1 km Mollweide (ESRI:54009) tiles that cover the map window are read and summed onto a 0.05 degree
longitude/latitude grid (about 5 km), so each hex later sums the cells whose centres fall inside it.
"""

from __future__ import annotations

import io
import math
import urllib.error
import zipfile

from ..core.geo import MAP_LAT, MAP_LON
from ..core.source import Source, SourceInfo
from ._geotiff import read_geotiff

BASE = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL"
R_E = 6378137.0
CELL = 0.05  # output grid, degrees
TILE_M = 1_000_000
X0_M, Y0_M = -18041000.0, 9000000.0  # top-left corner of tile R1_C1 (Mollweide metres)
TERMS = ("Creative Commons Attribution 4.0 (CC BY 4.0). (c) European Union, 2023. Pesaresi, M., Politis, P. (2023), "
         "GHS-BUILT-S R2023A; Schiavina, M., Freire, S., Carioli, A., MacManus, K. (2023), GHS-POP R2023A. "
         "Reuse is authorised with acknowledgement of the source.")


def mollweide_inverse(x: float, y: float) -> tuple[float, float]:
    """ESRI:54009 World Mollweide (metres) -> (lon, lat) in degrees."""
    s = y / (math.sqrt(2) * R_E)
    s = max(-1.0, min(1.0, s))
    th = math.asin(s)
    lat = math.asin(max(-1.0, min(1.0, (2 * th + math.sin(2 * th)) / math.pi)))
    c = math.cos(th)
    lon = math.pi * x / (2 * math.sqrt(2) * R_E * c) if c > 1e-12 else 0.0
    return math.degrees(lon), math.degrees(lat)


def mollweide(lon: float, lat: float) -> tuple[float, float]:
    phi = math.radians(lat)
    th = phi
    for _ in range(60):
        den = 2 + 2 * math.cos(2 * th)
        if abs(den) < 1e-12:
            break
        d = (2 * th + math.sin(2 * th) - math.pi * math.sin(phi)) / den
        th -= d
        if abs(d) < 1e-13:
            break
    return 2 * math.sqrt(2) / math.pi * R_E * math.radians(lon) * math.cos(th), math.sqrt(2) * R_E * math.sin(th)


def tile_range() -> tuple[range, range]:
    """(rows, cols) of the 1000 km tiles that cover the lon/lat window."""
    xs, ys = [], []
    n = 60
    for k in range(n + 1):
        lon = MAP_LON[0] + (MAP_LON[1] - MAP_LON[0]) * k / n
        lat = MAP_LAT[0] + (MAP_LAT[1] - MAP_LAT[0]) * k / n
        for la in MAP_LAT:
            x, y = mollweide(lon, la)
            xs.append(x), ys.append(y)
        for lo in MAP_LON:
            x, y = mollweide(lo, lat)
            xs.append(x), ys.append(y)
    c0, c1 = math.floor((min(xs) - X0_M) / TILE_M) + 1, math.floor((max(xs) - X0_M) / TILE_M) + 1
    r0, r1 = math.floor((Y0_M - max(ys)) / TILE_M) + 1, math.floor((Y0_M - min(ys)) / TILE_M) + 1
    return range(r0, r1 + 1), range(c0, c1 + 1)


class _Ghsl(Source):
    PRODUCT = ""  # GHS_POP or GHS_BUILT_S
    EPOCHS: tuple = ()

    def _name(self, epoch, r, c):
        return f"{self.PRODUCT}_E{epoch}_GLOBE_R2023A_54009_1000_V1_0_R{r}_C{c}.zip"

    def _url(self, epoch, r, c):
        d = f"{self.PRODUCT}_E{epoch}_GLOBE_R2023A_54009_1000"
        return f"{BASE}/{self.PRODUCT}_GLOBE_R2023A/{d}/V1-0/tiles/{self._name(epoch, r, c)}"

    def fetch(self, force=False):
        rows, cols = tile_range()
        for epoch in self.EPOCHS:
            for r in rows:
                for c in cols:
                    try:
                        self.download(self._url(epoch, r, c), f"E{epoch}/{self._name(epoch, r, c)}", force=force,
                                      expect_binary=True)
                    except urllib.error.HTTPError as exc:
                        exc.close()
                        if exc.code not in (403, 404):
                            raise
                        print(f"    E{epoch} R{r} C{c}: no tile")

    def process(self):
        rows, cols = tile_range()
        nx = round((MAP_LON[1] - MAP_LON[0]) / CELL)
        ny = round((MAP_LAT[1] - MAP_LAT[0]) / CELL)
        grids, files = {}, []
        for epoch in self.EPOCHS:
            g = [0.0] * (nx * ny)
            for r in rows:
                for c in cols:
                    rel = f"E{epoch}/{self._name(epoch, r, c)}"
                    path = self.raw_dir / rel
                    if not path.exists():
                        continue
                    files.append(rel)
                    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
                        tif = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
                    t = read_geotiff(tif)
                    ox, oy = t["origin"]
                    sx, sy = t["scale"]
                    nod = t["nodata"]
                    for iy, row in enumerate(t["rows"]):
                        y = oy - (iy + 0.5) * sy
                        for ix, v in enumerate(row):
                            if v <= 0 or v == nod:
                                continue
                            lon, lat = mollweide_inverse(ox + (ix + 0.5) * sx, y)
                            col = int((lon - MAP_LON[0]) / CELL)
                            rw = int((MAP_LAT[1] - lat) / CELL)
                            if 0 <= col < nx and 0 <= rw < ny:
                                g[rw * nx + col] += v
            grids[str(epoch)] = [int(round(v)) for v in g]
            print(f"    {self.PRODUCT} {epoch}: total {sum(grids[str(epoch)]):,}")
        return {
            "vintage": f"{self.PRODUCT} R2023A, epochs {self.EPOCHS[0]}-{self.EPOCHS[-1]}",
            "_files": files, "cell_deg": CELL, "lon0": MAP_LON[0], "lat_top": MAP_LAT[1], "cols": nx, "rows": ny,
            "epochs": list(self.EPOCHS), "unit": self.UNIT, "grids": grids,
        }


class SaGhslPop(_Ghsl):
    PRODUCT = "GHS_POP"
    EPOCHS = (2000, 2005, 2010, 2015, 2020)
    UNIT = "persons"
    info = SourceInfo(
        id="sa_ghsl_pop",
        title="GHS-POP R2023A: residential population, 1 km, epochs 2000-2020",
        publisher="European Commission, Joint Research Centre (GHSL)",
        homepage="https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php",
        license=TERMS,
        description="People per 1 km pixel, modelled from census figures and built-up surface for 2000, 2005, 2010, "
        "2015 and 2020. Summed per hex for the density and growth lenses. Modelled, not counted: it follows the "
        "national census totals, not the regional ones.",
        used_for=["Population density", "Population change", "Gridded population below the governorate level"],
    )


class SaGhslBuilt(_Ghsl):
    PRODUCT = "GHS_BUILT_S"
    EPOCHS = (1975, 1980, 1985, 1990, 1995, 2000, 2005, 2010, 2015, 2020)
    UNIT = "m2 of built-up surface"
    info = SourceInfo(
        id="sa_ghsl_built",
        title="GHS-BUILT-S R2023A: built-up surface, 1 km, epochs 1975-2020",
        publisher="European Commission, Joint Research Centre (GHSL)",
        homepage="https://human-settlement.emergency.copernicus.eu/ghs_buS2023.php",
        license=TERMS,
        description="Square metres of building footprint per 1 km pixel, from Sentinel-2 and Landsat imagery, for "
        "every fifth year from 1975 to 2020. Summed per hex for the built-up lens and its time-lapse.",
        used_for=["Built-up share", "Built-up growth since 2000", "Built-up time-lapse"],
    )
