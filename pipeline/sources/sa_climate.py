"""NASA POWER climatology (MERRA-2), 2001-2025: temperature and rainfall on a 0.5 by 0.625 degree grid."""

from __future__ import annotations

import json
import math
import time
import urllib.error

from ..core.geo import MAP_LAT, MAP_LON
from ..core.source import Source, SourceInfo

API = "https://power.larc.nasa.gov/api/temporal/climatology/regional"
PARAMS = ("T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR")
TILE = 6.0
DX, DY = 0.625, 0.5
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def tiles():
    lons = [MAP_LON[0] + TILE * k for k in range(math.ceil((MAP_LON[1] - MAP_LON[0]) / TILE))]
    lats = [MAP_LAT[0] + TILE * k for k in range(math.ceil((MAP_LAT[1] - MAP_LAT[0]) / TILE))]
    return [(lo, la) for lo in lons for la in lats]


class SaClimate(Source):
    info = SourceInfo(
        id="sa_climate",
        title="NASA POWER climatology (MERRA-2), 2001-2025",
        publisher="NASA Langley Research Center, Prediction Of Worldwide Energy Resources (POWER)",
        homepage="https://power.larc.nasa.gov/",
        license="NASA open data: free to use, no sign-up, no key. NASA asks users to acknowledge 'NASA POWER'; the data "
        "come from the MERRA-2 reanalysis (Global Modeling and Assimilation Office).",
        description="Annual mean temperature, the mean daily maximum of the hottest month, the mean daily minimum of "
        "the coldest month and annual rainfall, averaged over 2001-2025 on a 0.5 by 0.625 degree reanalysis grid "
        "(about 55 km). A reanalysis smooths mountains and coasts: each hex takes the value of the nearest grid point.",
        used_for=["Heat lens", "Rainfall lens"],
    )

    @staticmethod
    def _file(par, lo, la):
        return f"{par}/lon{lo:g}_lat{la:g}.json"

    def fetch(self, force=False):
        for par in PARAMS:
            for lo, la in tiles():
                url = (f"{API}?parameters={par}&community=RE&longitude-min={lo:g}&longitude-max={min(lo + TILE, MAP_LON[1]):g}"
                       f"&latitude-min={la:g}&latitude-max={min(la + TILE, MAP_LAT[1]):g}&format=JSON")
                for attempt in range(4):
                    try:
                        self.download(url, self._file(par, lo, la), force=force)
                        break
                    except urllib.error.HTTPError as exc:
                        exc.close()
                        if exc.code not in (429, 500, 502, 503) or attempt == 3:
                            raise
                        time.sleep(20 * (attempt + 1))

    def process(self):
        pts: dict[str, dict] = {p: {} for p in PARAMS}
        files = []
        for par in PARAMS:
            for lo, la in tiles():
                rel = self._file(par, lo, la)
                files.append(rel)
                doc = json.loads((self.raw_dir / rel).read_text())
                for f in doc.get("features", []):
                    lon, lat = f["geometry"]["coordinates"][:2]
                    v = f["properties"]["parameter"][par]
                    pts[par][(round(lon, 3), round(lat, 3))] = v
        lon0, lat0 = MAP_LON[0], MAP_LAT[0]
        cols = int(round((MAP_LON[1] - lon0) / DX)) + 1
        rows = int(round((MAP_LAT[1] - lat0) / DY)) + 1
        grid = {k: [[None] * cols for _ in range(rows)] for k in ("tmean", "tmax_warm", "tmin_cold", "rain")}
        for par, key in (("T2M", "tmean"), ("T2M_MAX", "tmax_warm"), ("T2M_MIN", "tmin_cold"), ("PRECTOTCORR", "rain")):
            for (lon, lat), v in pts[par].items():
                c, r = int(round((lon - lon0) / DX)), int(round((MAP_LAT[1] - lat) / DY))
                if not (0 <= c < cols and 0 <= r < rows):
                    continue
                if key == "tmean":
                    x = v.get("ANN")
                elif key == "tmax_warm":
                    x = max(v[m] for m in MONTHS) if all(v.get(m, -999) > -900 for m in MONTHS) else None
                elif key == "tmin_cold":
                    x = min(v[m] for m in MONTHS) if all(v.get(m, -999) > -900 for m in MONTHS) else None
                else:
                    x = v.get("ANN") * 365 if v.get("ANN", -999) > -900 else None
                grid[key][r][c] = None if x is None or x < -900 else round(x, 1)
        return {
            "vintage": "NASA POWER climatology (MERRA-2) 2001-2025", "_files": files, "lon0": lon0, "lat_top": MAP_LAT[1],
            "step_x": DX, "step_y": DY, "cols": cols, "rows_n": rows, "layers": grid,
            "names": {"tmean": "Annual mean temperature (C)", "tmax_warm": "Mean daily maximum of the hottest month (C)",
                      "tmin_cold": "Mean daily minimum of the coldest month (C)", "rain": "Annual rainfall (mm)"},
        }
