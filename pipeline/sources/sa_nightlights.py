"""Harmonised night-time lights 1992-2024 (Li et al.): DMSP-calibrated and VIIRS-like annual composites, 30 arcsec."""

from __future__ import annotations

from ..core.geo import MAP_LAT, MAP_LON
from ..core.source import Source, SourceInfo
from ._geotiff import read_geotiff

CELL = 0.05
# year -> figshare file id (article 9828827, version of 2025-08-10)
FILES = {
    2014: 57065276, 2015: 57065321, 2016: 57065291, 2017: 57065282, 2018: 57065288, 2019: 57065285,
    2020: 57065297, 2021: 57065294, 2022: 57065303, 2023: 57065300, 2024: 57065306,
}
STEP = 1 / 120
LON_W, LAT_N = -180.00416666665, 75.00416666665  # top-left corner of the global raster
MIN_DN = 7  # pixels at or below this digital number are treated as dark (the dataset authors' advice)


def _name(year):
    return f"Harmonized_DN_NTL_{year}_simVIIRS.tif"


class SaNightlights(Source):
    info = SourceInfo(
        id="sa_nightlights",
        title="Harmonized DMSP and VIIRS night-time light, 1992-2024 (annual composites, 30 arcsec)",
        publisher="Li, X., Zhou, Y., Zhao, M., Zhao, X. (2020), figshare, updated 2025",
        homepage="https://doi.org/10.6084/m9.figshare.9828827",
        license="CC BY 4.0. Li, X., Zhou, Y., Zhao, M. and Zhao, X. (2020), A harmonized global nighttime light "
        "dataset 1992-2018, Scientific Data 7: 168; extended to 2024 (VIIRS-converted from 2014).",
        description="Annual night-time light brightness (digital number 0 to 63) at 1 km. From 2014 the values "
        "are converted from VIIRS to the DMSP scale, so the years from 2014 compare with one another. Summed per hex "
        "(pixels above digital number 7) for the night-lights lens and its growth since 2014.",
        used_for=["Night lights", "Night-light growth since 2014", "Night-lights time-lapse"],
    )

    def fetch(self, force=False):
        for y, fid in FILES.items():
            self.download(f"https://ndownloader.figshare.com/files/{fid}", _name(y), force=force, expect_binary=True)

    def process(self):
        c0, c1 = int((MAP_LON[0] - LON_W) / STEP), int((MAP_LON[1] - LON_W) / STEP) + 1
        r0, r1 = int((LAT_N - MAP_LAT[1]) / STEP), int((LAT_N - MAP_LAT[0]) / STEP) + 1
        nx = round((MAP_LON[1] - MAP_LON[0]) / CELL)
        ny = round((MAP_LAT[1] - MAP_LAT[0]) / CELL)
        grids = {}
        for y in FILES:
            t = read_geotiff((self.raw_dir / _name(y)).read_bytes(), window=(c0, c1, r0, r1))
            ox, oy = t["origin"]
            g = [0] * (nx * ny)
            for iy, row in enumerate(t["rows"]):
                lat = oy - (iy + 0.5) * STEP
                rw = int((MAP_LAT[1] - lat) / CELL)
                if not 0 <= rw < ny:
                    continue
                for ix, v in enumerate(row):
                    if v > MIN_DN:
                        col = int((ox + (ix + 0.5) * STEP - MAP_LON[0]) / CELL)
                        if 0 <= col < nx:
                            g[rw * nx + col] += int(v)
            grids[str(y)] = g
            print(f"    {y}: sum of DN {sum(g):,}")
        return {
            "vintage": "Harmonized night-time light 1992-2024, version of 2025-08-10; years 2014-2024 read",
            "_files": [_name(y) for y in FILES], "cell_deg": CELL, "lon0": MAP_LON[0], "lat_top": MAP_LAT[1],
            "cols": nx, "rows": ny, "epochs": list(FILES), "unit": "sum of digital numbers above 7", "grids": grids,
        }
