"""Natural Earth 1:10m around the kingdom: neighbouring countries, named lakes and river names."""

from ..core.geo import MAP_LAT, MAP_LON, bbox_intersects, geojson_lines, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

TAG = "v5.1.2"  # pinned release, so the content (and sha256) cannot change under the same URL
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
PAD = 1.5  # degrees around the map window, so outlines that cross its edge are kept whole
BBOX = (MAP_LON[0] - PAD, MAP_LAT[0] - PAD, MAP_LON[1] + PAD, MAP_LAT[1] + PAD)
FILES = ["ne_10m_admin_0_countries", "ne_10m_lakes", "ne_10m_rivers_lake_centerlines"]




def _name(p: dict) -> str | None:
    return p.get("name") or None


class SaGeoNe(Source):
    info = SourceInfo(
        id="sa_geo_ne",
        title="Natural Earth 1:10m (countries, lakes, rivers)",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="Outlines of the neighbouring countries (Egypt, Jordan, Iraq, Kuwait, Bahrain, Qatar, the Emirates, "
        "Oman, Yemen and others; shown under fog) and the names of the larger lakes and rivers. Files are pinned to "
        f"the natural-earth-vector release {TAG}.",
        used_for=["Neighbouring countries", "Lake and river names"],
    )

    def _path(self, name):
        return f"{TAG}/{name}.geojson"

    def fetch(self, force=False):
        for name in FILES:
            self.download(f"{BASE}/{name}.geojson", self._path(name), force=force)

    def _features(self, name):
        return load_geojson(self.raw_dir / self._path(name))

    def process(self):
        countries = []
        for f in self._features("ne_10m_admin_0_countries"):
            p = f["properties"]
            rings = [r for r in geojson_rings(f["geometry"]) if bbox_intersects(r, BBOX)]
            if rings:
                countries.append({"iso": p.get("ADM0_A3"), "name": p.get("ADMIN"), "rings": rings})
        lakes = []
        for name in ("ne_10m_lakes",):
            for f in self._features(name):
                if not f.get("geometry"):
                    continue
                rings = geojson_rings(f["geometry"])
                if rings and bbox_intersects(rings[0], BBOX):
                    p = f["properties"]
                    lakes.append({"name": _name(p), "name_en": p.get("name"), "featurecla": p.get("featurecla"),
                                  "rings": rings})
        rivers = []
        for name in ("ne_10m_rivers_lake_centerlines",):
            for f in self._features(name):
                if not f.get("geometry"):
                    continue
                p = f["properties"]
                for line in geojson_lines(f["geometry"]):
                    if bbox_intersects(line, BBOX):
                        rivers.append({"name": _name(p), "name_en": p.get("name"), "rank": p.get("scalerank"),
                                       "featurecla": p.get("featurecla"), "line": line})
        print(f"    {len(countries)} countries, {len(lakes)} lakes, {len(rivers)} river lines in the window")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path(n) for n in FILES],
            "countries": countries,
            "lakes": lakes,
            "rivers": rivers,
        }
