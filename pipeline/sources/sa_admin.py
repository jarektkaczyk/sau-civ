"""Administrative units of Saudi Arabia: the 13 regions (OCHA COD-AB) and the governorates (geoBoundaries ADM2)."""

from __future__ import annotations

import csv
import io
import json
import zipfile

from ..core.geo import geojson_rings
from ..core.source import Source, SourceInfo

COD_AB_URL = ("https://data.humdata.org/dataset/41ce9023-1d21-4549-a485-94316200aba0/resource/"
              "99111dda-821b-47ba-ac47-771c9ed5184a/download/sau_admin_boundaries.geojson.zip")
COD_AB_FILE = "sau_admin_boundaries.geojson.zip"
GB_API = "https://www.geoboundaries.org/api/current/gbOpen/SAU/ADM2/"
GB_API_FILE = "gbOpen_SAU_ADM2.json"
COD_PS_URL = ("https://data.humdata.org/dataset/4f40ced2-b095-4489-bd1c-52e785ed6c2f/resource/"
              "e5e20775-057c-446b-aa4d-aab2dc5a79db/download/sau_admpop_adm1_2022.csv")
COD_PS_FILE = "sau_admpop_adm1_2022.csv"

# Official Arabic names of the 13 regions (ASCII escapes: the source files stay ASCII).
REGION_AR = {
    "SA01": "\u0627\u0644\u0631\u064a\u0627\u0636", "SA02": "\u0645\u0643\u0629 \u0627\u0644\u0645\u0643\u0631\u0645\u0629",
    "SA03": "\u0627\u0644\u0645\u062f\u064a\u0646\u0629 \u0627\u0644\u0645\u0646\u0648\u0631\u0629",
    "SA04": "\u0627\u0644\u0645\u0646\u0637\u0642\u0629 \u0627\u0644\u0634\u0631\u0642\u064a\u0629",
    "SA05": "\u0627\u0644\u0642\u0635\u064a\u0645", "SA06": "\u062d\u0627\u0626\u0644", "SA07": "\u062a\u0628\u0648\u0643",
    "SA08": "\u0627\u0644\u062d\u062f\u0648\u062f \u0627\u0644\u0634\u0645\u0627\u0644\u064a\u0629",
    "SA09": "\u062c\u0627\u0632\u0627\u0646", "SA10": "\u0646\u062c\u0631\u0627\u0646",
    "SA11": "\u0627\u0644\u0628\u0627\u062d\u0629", "SA12": "\u0627\u0644\u062c\u0648\u0641",
    "SA14": "\u0639\u0633\u064a\u0631",
}
# Short English names the page uses (COD-AB spells them in transliteration).
REGION_NAME = {
    "SA01": "Riyadh", "SA02": "Makkah", "SA03": "Madinah", "SA04": "Eastern Province", "SA05": "Qassim",
    "SA06": "Hail", "SA07": "Tabuk", "SA08": "Northern Borders", "SA09": "Jazan", "SA10": "Najran",
    "SA11": "Al Bahah", "SA12": "Al Jawf", "SA14": "Asir",
}


def _simplify(ring, tol):
    """Douglas-Peucker on a ring of (lon, lat), tolerance in degrees."""
    from ..build.geom import douglas_peucker  # noqa: PLC0415

    return douglas_peucker(ring, tol)


class SaAdminRegions(Source):
    info = SourceInfo(
        id="sa_admin_regions",
        title="Saudi Arabia subnational administrative boundaries, level 1 (COD-AB)",
        publisher="OCHA Middle East and North Africa (ROMENA), published on the Humanitarian Data Exchange",
        homepage="https://data.humdata.org/dataset/cod-ab-sau",
        license="CC BY-IGO (Creative Commons Attribution for Intergovernmental Organisations)",
        description="Outlines and codes of the 13 regions (version 01, reviewed December 2024). The outlines assign "
        "each governorate to its region; the hexes take the region of the governorate they fall in.",
        used_for=["Regions (names, codes, outlines)"],
    )

    def fetch(self, force=False):
        self.download(COD_AB_URL, COD_AB_FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / COD_AB_FILE) as z:
            doc = json.loads(z.read("sau_admin1.geojson"))
        regions = []
        for f in doc["features"]:
            p = f["properties"]
            code = p["adm1_pcode"]
            rings = []
            for ring in geojson_rings(f["geometry"]):
                r = _simplify(ring, 0.01)
                if len(r) >= 4:
                    rings.append([(round(x, 4), round(y, 4)) for x, y in r])
            regions.append({
                "code": code, "name": REGION_NAME[code], "name_official": p["adm1_ref_name"] or p["adm1_name"],
                "name_ar": REGION_AR[code], "area_km2": round(p["area_sqkm"]), "rings": rings,
            })
        regions.sort(key=lambda r: r["code"])
        return {"vintage": "COD-AB version 01 (reviewed 2024-12-19)", "_files": [COD_AB_FILE], "regions": regions}


class SaAdminGovernorates(Source):
    info = SourceInfo(
        id="sa_admin_governorates",
        title="geoBoundaries gbOpen, Saudi Arabia ADM2 (governorates)",
        publisher="geoBoundaries (William and Mary geoLab), built from OpenStreetMap",
        homepage="https://www.geoboundaries.org/",
        license="Creative Commons Attribution-ShareAlike 2.0 (the `boundaryLicense` that geoBoundaries lists for this "
        "boundary; source data (c) OpenStreetMap contributors under ODbL 1.0). Share-alike applies to the outlines.",
        description="Outlines of 147 governorates (boundary year 2021, simplified geometry). They give the drawn "
        "units below the regions. Their borders follow OpenStreetMap, with no claim lines added.",
        used_for=["Governorates (names, outlines)", "Region areas (the sum of the governorate outlines of a region)"],
    )

    def _urls(self):
        meta = json.loads((self.raw_dir / GB_API_FILE).read_text(encoding="utf-8"))
        return meta

    def fetch(self, force=False):
        self.download(GB_API, GB_API_FILE, force=force)
        meta = self._urls()
        self.download(meta["simplifiedGeometryGeoJSON"], "geoBoundaries-SAU-ADM2_simplified.geojson", force=force)

    def process(self):
        meta = self._urls()
        doc = json.loads((self.raw_dir / "geoBoundaries-SAU-ADM2_simplified.geojson").read_text(encoding="utf-8"))
        govs = []
        for f in doc["features"]:
            p = f["properties"]
            rings = [[(round(x, 4), round(y, 4)) for x, y in r] for r in geojson_rings(f["geometry"])]
            govs.append({"id": p["shapeID"], "name": p["shapeName"], "rings": rings})
        govs.sort(key=lambda g: g["name"])
        return {
            "vintage": f"geoBoundaries gbOpen, boundary year {meta['boundaryYear']}, build {meta['buildDate']}",
            "_files": [GB_API_FILE, "geoBoundaries-SAU-ADM2_simplified.geojson"],
            "governorates": govs,
        }


class SaStatsCensus(Source):
    info = SourceInfo(
        id="sa_stats_census",
        title="Saudi Arabia 2022 census: population by region, sex and age (COD-PS)",
        publisher="General Authority for Statistics (GASTAT), Census 2022; compiled by OCHA",
        homepage="https://data.humdata.org/dataset/cod-ps-sau",
        license="CC BY-IGO",
        description="Population of the 13 regions at the 2022 census by sex and five-year age group "
        "(32,175,224 residents in total, Saudi and non-Saudi together).",
        used_for=["Region population, sex ratio, age shares and median age"],
    )

    def fetch(self, force=False):
        self.download(COD_PS_URL, COD_PS_FILE, force=force)

    def process(self):
        text = (self.raw_dir / COD_PS_FILE).read_text(encoding="utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(text)))
        bands = [k[2:] for k in rows[0] if k.startswith("T_") and k[2].isdigit()]
        out = {}
        for r in rows:
            ages = {b: int(r["T_" + b]) for b in bands}
            out[r["ADM1_PCODE"]] = {
                "name": r["ADM1_EN"].lstrip("`"), "population": int(r["T_TL"]), "female": int(r["F_TL"]),
                "male": int(r["M_TL"]), "ages": ages,
            }
        return {"vintage": "Census 2022 (reference year 2022)", "_files": [COD_PS_FILE], "bands": bands, "regions": out}
