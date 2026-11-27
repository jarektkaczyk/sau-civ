"""OpenStreetMap land polygons (osmdata.openstreetmap.de): the coast as mapped now, islands and reclaimed land included."""

from __future__ import annotations

import struct
import zipfile

from ..core.geo import MAP_LAT, MAP_LON
from ..core.source import Source, SourceInfo

URL = "https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip"
FILE = "land-polygons-split-4326.zip"
PAD = 0.3


class SaOsmLand(Source):
    info = SourceInfo(
        id="sa_osm_land",
        title="OpenStreetMap land polygons, split, WGS84",
        publisher="OpenStreetMap contributors; processed by osmdata.openstreetmap.de (FOSSGIS)",
        homepage="https://osmdata.openstreetmap.de/data/land-polygons.html",
        license="Open Database Licence (ODbL 1.0). Map data (c) OpenStreetMap contributors, "
        "https://www.openstreetmap.org/copyright",
        description="The land of the world as a set of polygons cut along the OpenStreetMap coastline. They give the "
        "coast, the islands and the reclaimed land (the causeways, the harbour fills, the waterfront developments) as "
        "mapped on the file date. The land and the coast of the map follow them, and the admin units are clipped to them.",
        used_for=["Land mask and coastline", "Islands and reclaimed land at close zoom"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        x0, y0, x1, y1 = MAP_LON[0] - PAD, MAP_LAT[0] - PAD, MAP_LON[1] + PAD, MAP_LAT[1] + PAD
        polys = []
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            shp_name = next(n for n in z.namelist() if n.endswith("land_polygons.shp"))
            with z.open(shp_name) as f:
                f.read(100)
                while True:
                    head = f.read(8)
                    if len(head) < 8:
                        break
                    _, clen = struct.unpack(">ii", head)
                    body = f.read(2 * clen)
                    if struct.unpack("<i", body[:4])[0] != 5:
                        continue
                    bx0, by0, bx1, by1 = struct.unpack("<4d", body[4:36])
                    if bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
                        continue
                    nparts, npts = struct.unpack("<ii", body[36:44])
                    starts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])) + [npts]
                    p0 = 44 + 4 * nparts
                    c = struct.unpack(f"<{2 * npts}d", body[p0:p0 + 16 * npts])
                    rings = [[(round(c[2 * k], 5), round(c[2 * k + 1], 5)) for k in range(starts[j], starts[j + 1])]
                             for j in range(nparts)]
                    polys.append({"bbox": [bx0, by0, bx1, by1], "rings": rings})
            info = z.getinfo(shp_name)
        print(f"    {len(polys)} land polygons in the window")
        stamp = "%04d-%02d-%02d" % info.date_time[:3]
        return {"vintage": f"OSM land polygons, file dated {stamp}", "file_date": stamp, "_files": [FILE], "polygons": polys}
