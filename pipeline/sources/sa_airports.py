"""Airports of Saudi Arabia from OurAirports (public domain)."""

from __future__ import annotations

import csv
import io

from ..core.source import Source, SourceInfo

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
FILE = "airports.csv"


class SaAirports(Source):
    info = SourceInfo(
        id="sa_airports",
        title="OurAirports airport list, Saudi Arabia",
        publisher="OurAirports (David Megginson and contributors)",
        homepage="https://ourairports.com/data/",
        license="Public domain (the OurAirports data files are released to the public domain)",
        description="Airports with type, IATA and ICAO codes, position and whether scheduled airline service is "
        "listed. The map shows the large and medium airports with scheduled service.",
        used_for=["Airports on the map"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        text = (self.raw_dir / FILE).read_text(encoding="utf-8")
        out = []
        for r in csv.DictReader(io.StringIO(text)):
            if r["iso_country"] != "SA" or r["type"] not in ("large_airport", "medium_airport", "small_airport"):
                continue
            out.append({
                "icao": r["ident"], "iata": r["iata_code"] or None, "name": r["name"], "type": r["type"],
                "scheduled": r["scheduled_service"] == "yes", "lon": round(float(r["longitude_deg"]), 4),
                "lat": round(float(r["latitude_deg"]), 4), "city": r["municipality"] or None,
            })
        print(f"    {len(out)} airports, {sum(1 for o in out if o['scheduled'])} with scheduled service")
        return {"vintage": "OurAirports, downloaded " + "2026-11-27", "_files": [FILE], "airports": out}
