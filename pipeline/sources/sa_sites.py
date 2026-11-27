"""Curated sites with published positions: giga-projects, the two holy mosques, oil and gas facilities, desalination
and new solar plants (positions from Wikipedia page coordinates), and the UNESCO World Heritage properties of the kingdom."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse

from ..core.source import Source, SourceInfo

WP_API = "https://en.wikipedia.org/w/api.php"
UNESCO_URL = ("https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/records?"
              "where=states_names%3D%22Saudi%20Arabia%22&limit=30")
UNESCO_FILE = "unesco_whc001_saudi_arabia.json"

# (Wikipedia title, id, kind, display name, note). kind: giga, sacred, oil_field, refinery, desalination, solar, industrial
SITES = [
    ("Neom", "giga:neom", "giga", "NEOM", "Planned region and city on the north-west coast"),
    ("The Red Sea Destination", "giga:red-sea", "giga", "The Red Sea", "Tourism development on the Red Sea coast"),
    ("Qiddiya City", "giga:qiddiya", "giga", "Qiddiya", "Entertainment and sports city under construction near Riyadh"),
    ("Diriyah", "giga:diriyah", "giga", "Diriyah", "Historic town being developed as a heritage and cultural district"),
    ("King Salman Park", "giga:king-salman-park", "giga", "King Salman Park", "Urban park under construction in Riyadh"),
    ("New Murabba", "giga:new-murabba", "giga", "New Murabba", "Mixed-use district under construction in Riyadh"),
    ("Sindalah", "giga:sindalah", "giga", "Sindalah", "Island resort in the Red Sea, part of NEOM"),
    ("Trojena", "giga:trojena", "giga", "Trojena", "Mountain tourism destination in NEOM"),
    ("King Abdullah Economic City", "giga:kaec", "giga", "King Abdullah Economic City", "Planned city in Rabigh Governorate"),
    ("Jazan City for Primary and Downstream Industries", "giga:jazan-city", "giga", "Jazan City", "Planned industrial city"),
    ("Masjid al-Haram", "sacred:haram", "sacred", "Masjid al-Haram, Makkah", "The Sacred Mosque"),
    ("Prophet's Mosque", "sacred:nabawi", "sacred", "The Prophet's Mosque, Madinah", "The Mosque of the Prophet"),
    ("Ghawar Field", "oil:ghawar", "oil_field", "Ghawar", "Oil field in Al-Ahsa Governorate"),
    ("Safaniya Oil Field", "oil:safaniya", "oil_field", "Safaniya", "Offshore oil field operated by Saudi Aramco"),
    ("Khurais oil field", "oil:khurais", "oil_field", "Khurais", "Oil field"),
    ("Abqaiq", "oil:abqaiq", "oil_field", "Abqaiq", "Oil processing centre"),
    ("Ras Tanura", "oil:ras-tanura", "refinery", "Ras Tanura", "Refinery and oil export terminal"),
    ("Jazan Refinery", "oil:jazan", "refinery", "Jazan Refinery", "Refinery and power complex"),
    ("Jubail", "industry:jubail", "industrial", "Jubail", "Industrial city with refining and petrochemicals"),
    ("Yanbu", "industry:yanbu", "industrial", "Yanbu", "Industrial city with refining and petrochemicals"),
    ("Ras Al-Khair Power and Desalination Plant", "desal:ras-al-khair", "desalination", "Ras Al-Khair",
     "Power and desalination plant"),
    ("Shoaiba Power and Desalination Plant", "desal:shoaiba", "desalination", "Shoaiba", "Power and desalination plant"),
    ("Sudair Solar PV Project", "solar:sudair", "solar", "Sudair solar", "Photovoltaic plant"),
]


class SaSites(Source):
    info = SourceInfo(
        id="sa_sites",
        title="Curated sites of Saudi Arabia (Wikipedia coordinates) and UNESCO World Heritage properties",
        publisher="Wikipedia contributors (page coordinates); UNESCO World Heritage Centre",
        homepage="https://en.wikipedia.org/",
        license="Wikipedia coordinates: CC BY-SA 4.0 (facts from the page, no text copied). UNESCO list: published as "
        "open data on data.unesco.org (terms: https://whc.unesco.org/en/syndication/).",
        description="Giga-projects, the two holy mosques, oil and gas facilities, desalination plants and a solar plant "
        "that matter for the map, each at the position its Wikipedia page gives. UNESCO World Heritage properties "
        "of the kingdom with their inscription year. The selection is a short, stated list, not a census.",
        used_for=["Giga-projects, holy mosques, heritage sites", "Oil and gas facilities", "Desalination and solar plants"],
    )

    def _batches(self):
        titles = [s[0] for s in SITES]
        return [titles[k:k + 20] for k in range(0, len(titles), 20)]

    @staticmethod
    def _file(batch):
        import hashlib  # noqa: PLC0415

        return "wikipedia/" + hashlib.sha1("|".join(batch).encode()).hexdigest()[:10] + ".json"

    def fetch(self, force=False):
        for batch in self._batches():
            q = urllib.parse.urlencode({"action": "query", "prop": "coordinates", "redirects": 1, "colimit": "max",
                                        "titles": "|".join(batch), "format": "json"})
            for attempt in range(5):
                try:
                    self.download(f"{WP_API}?{q}", self._file(batch), force=force)
                    break
                except urllib.error.HTTPError as exc:
                    exc.close()
                    if exc.code != 429:
                        raise
                    wait = 30 * (attempt + 1)
                    print(f"      Wikipedia asks to slow down; waiting {wait}s")
                    time.sleep(wait)
        self.download(UNESCO_URL, UNESCO_FILE, force=force)

    def process(self):
        coords = {}
        files = []
        for batch in self._batches():
            rel = self._file(batch)
            files.append(rel)
            doc = json.loads((self.raw_dir / rel).read_text(encoding="utf-8"))["query"]
            redirects = {r["from"]: r["to"] for r in doc.get("redirects", [])}
            norm = {n["from"]: n["to"] for n in doc.get("normalized", [])}
            by_title = {p["title"]: p for p in doc["pages"].values()}
            for t in batch:
                page = by_title.get(redirects.get(norm.get(t, t), norm.get(t, t))) or by_title.get(t)
                c = (page or {}).get("coordinates", [None])[0]
                if c:
                    coords[t] = (round(c["lon"], 4), round(c["lat"], 4), page["title"])
        sites, missing = [], []
        for title, sid, kind, name, note in SITES:
            if title not in coords:
                missing.append(title)
                continue
            lon, lat, page = coords[title]
            sites.append({"id": sid, "kind": kind, "name": name, "note": note, "lon": lon, "lat": lat,
                          "ref": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page.replace(" ", "_"))})
        unesco = []
        for r in json.loads((self.raw_dir / UNESCO_FILE).read_text(encoding="utf-8")).get("results", []):
            c = r.get("geo_point_2d") or {}
            unesco.append({
                "id": f"whc_{r.get('id_no')}", "name": r.get("name_en"), "category": r.get("category"),
                "inscribed": int(r["date_inscribed"]) if r.get("date_inscribed") else None,
                "lon": round(c["lon"], 4) if c.get("lon") is not None else None,
                "lat": round(c["lat"], 4) if c.get("lat") is not None else None,
                "area_ha": r.get("area_hectares"), "ref": f"https://whc.unesco.org/en/list/{r.get('id_no')}",
            })
        files.append(UNESCO_FILE)
        print(f"    {len(sites)} curated sites, {len(unesco)} UNESCO properties; no coordinates for: {', '.join(missing) or 'none'}")
        return {"vintage": "Wikipedia coordinates and UNESCO list as read on 2026-11-27", "_files": files,
                "sites": sites, "unesco": unesco, "missing": missing}
