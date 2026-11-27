"""Power plants of Saudi Arabia from the WRI Global Power Plant Database (v1.3)."""

from __future__ import annotations

import csv
import io
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://wri-dataportal-prod.s3.amazonaws.com/manual/global_power_plant_database_v_1_3.zip"
FILE = "global_power_plant_database_v_1_3.zip"


class SaPower(Source):
    info = SourceInfo(
        id="sa_power",
        title="Global Power Plant Database v1.3 (Saudi Arabia)",
        publisher="World Resources Institute with Google, KTH, Global Energy Observatory and others",
        homepage="https://datasets.wri.org/dataset/globalpowerplantdatabase",
        license="Creative Commons Attribution 4.0 (CC BY 4.0). Global Energy Observatory, Google, KTH Royal Institute "
        "of Technology in Stockholm, Enipedia, World Resources Institute. 2021. Global Power Plant Database v1.3.",
        description="Power plants with capacity, main fuel and position, as of the 2021 release of the database. It "
        "predates the large solar and wind plants built since 2022, which are listed separately where a public page "
        "gives their position.",
        used_for=["Power plants"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            text = z.read(name).decode("utf-8")
        out = []
        for r in csv.DictReader(io.StringIO(text)):
            if r["country"] != "SAU":
                continue
            out.append({
                "id": r["gppd_idnr"], "name": r["name"], "capacity_mw": float(r["capacity_mw"]),
                "fuel": r["primary_fuel"], "lat": round(float(r["latitude"]), 4), "lon": round(float(r["longitude"]), 4),
                "owner": r["owner"] or None, "year": int(float(r["commissioning_year"])) if r["commissioning_year"] else None,
                "source": r["source"] or None,
            })
        print(f"    {len(out)} plants, {sum(o['capacity_mw'] for o in out):,.0f} MW")
        return {"vintage": "Global Power Plant Database v1.3 (2021)", "_files": [FILE], "plants": out}
