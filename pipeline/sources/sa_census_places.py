"""Census 2022 populations of Saudi regions, governorates and cities, with their Wikidata coordinates.

citypopulation.de compiles the GASTAT census results (1992, 2004, 2010 and 2022) into tables. The pages give the
population and the Wikidata item of each unit; Wikidata gives its coordinates and Arabic label.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata

from ..core.source import Source, SourceInfo

BASE = "https://www.citypopulation.de/en/saudiarabia/"
PAGES = {"cities": BASE + "cities/", "admin": BASE + "admin/"}
WD_API = "https://www.wikidata.org/w/api.php"
BATCH = 50

ROW = re.compile(r"<tr[^>]*>.*?</tr>", re.S)
CELL = re.compile(r"<td([^>]*)>(.*?)</td>", re.S)


def _text(cell: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()


def _num(txt: str):
    t = txt.replace(",", "").strip()
    return int(t) if t.isdigit() else None


def _is_note(txt: str) -> bool:
    """A bracket that is a note, not a name: '<- Abha' (split from Abha) or 'incl. Al-Khirkhir'."""
    t = html.unescape(txt).strip()
    return t.startswith("\u2190") or t.startswith("<-") or t.lower().startswith("incl.")


def _english(name_cell: str) -> str:
    """The name in square brackets if the page gives one ('Al-Bahah'), else the transliterated name.

    A bracket that is a note ('<- Abha': the unit was split from Abha) is not a name: the transliterated name is used.
    """
    m = re.search(r"\[\s*(?:<span[^>]*>)?([^<\]]+)", name_cell)
    first = re.search(r"<span itemprop=\"name\">([^<]+)</span>", name_cell)
    if m and _is_note(m.group(1)):
        m = None
    nm = (m.group(1) if m else (first.group(1) if first else _text(name_cell)))
    return html.unescape(nm).strip()


def _translit(name_cell: str) -> str:
    """The transliterated name: the first name on the row ('Bariq' of 'Bariq [<- Al-Majaridah]')."""
    first = re.search(r"<span itemprop=\"name\">([^<]+)</span>", name_cell)
    return html.unescape(first.group(1)).strip() if first else _text(name_cell)


def parse_cities(page: str) -> tuple[dict, list[dict]]:
    """(regions by Wikidata id with four census values, city rows)."""
    regions, cities = {}, []
    for row in ROW.findall(page):
        if 'data-status="Reg"' in row:
            cells = CELL.findall(row)
            wd = re.search(r'data-wd="(Q\d+)"', row).group(1)
            nums = [_num(_text(c)) for a, c in cells if 'class="rpop"' in a]
            regions[wd] = {"abbr": _text(cells[1][1]), "census": nums[:4], "name": _english(cells[0][1])}
        elif 'schema.org/City' in row:
            cells = CELL.findall(row)
            m = re.search(r'data-wd="(Q\d+)"', row)
            # A city without a Wikidata item keeps a page id; it is placed by its Arabic name (OpenStreetMap).
            wd = m.group(1) if m else "cp-" + re.sub(r"[^a-z]+", "-", ascii_key(_english(cells[0][1]))).strip("-")
            nums = [_num(_text(c)) for a, c in cells if 'class="rpop"' in a]
            adm = next((_text(c) for a, c in cells if 'class="radm"' in a), None)
            native = next((_text(c) for a, c in cells if "rnative" in a), None)
            cities.append({"qid": wd, "name": _english(cells[0][1]), "name_ar": native, "region_abbr": adm,
                           "census": nums[:4]})
    return regions, cities


def parse_admin(page: str) -> list[dict]:
    """Governorate rows with the region they follow.

    `code` is the GASTAT code of the unit (2 digits for a region, 4 for a governorate: region and number). A row
    without a Wikidata item (Al-Amwah) is kept with qid None.
    """
    out, region, region_qid = [], None, None
    for row in ROW.findall(page):
        code = re.search(r"sym\('(\d{2,4})'\)", row)
        if 'class="rname"' not in row or not code:
            continue
        cells = CELL.findall(row)
        status = next((_text(c) for a, c in cells if 'class="rstatus"' in a), "")
        wd = re.search(r'data-wd="(Q\d+)"', row)
        wiki = re.search(r'data-wiki="([^"]*)"', row)
        area = re.search(r'data-area="([\d.]+)"', row)
        pop = next((_num(_text(c)) for a, c in cells if 'class="rpop"' in a), None)
        native = next((_text(c) for a, c in cells if "rnative" in a), None)
        rec = {"qid": wd.group(1) if wd else None, "code": code.group(1), "name": _english(cells[0][1]),
               "name_translit": _translit(cells[0][1]), "name_wiki": html.unescape(wiki.group(1)) if wiki else None,
               "name_ar": native, "status": status, "area_km2": float(area.group(1)) if area else None,
               "population": pop}
        if status == "Region":
            region, region_qid = rec["name"], rec["qid"]
            continue
        rec["region"], rec["region_qid"] = region, region_qid
        rec["region_gastat"] = rec["code"][:2]
        out.append(rec)
    return out


def ascii_key(s: str) -> str:
    """Lower-case ASCII letters of a transliterated name ('Al-Hara'iq' -> 'al-haraiq')."""
    s = unicodedata.normalize("NFKD", html.unescape(s))
    return "".join(c for c in s if not unicodedata.combining(c) and ord(c) < 128).lower()


def _wd_ids(cities, govs, regions) -> list[str]:
    """Wikidata ids of every unit that has one."""
    ids = {c["qid"] for c in cities} | {g["qid"] for g in govs} | set(regions)
    return sorted(i for i in ids if i and i.startswith("Q"))


class SaCensusPlaces(Source):
    info = SourceInfo(
        id="sa_census_places",
        title="Saudi census 2022 by governorate and city, with census history of the regions",
        publisher="General Authority for Statistics (GASTAT) censuses of 1992, 2004, 2010 and 2022, compiled by "
        "citypopulation.de; coordinates and Arabic names from Wikidata",
        homepage="https://www.citypopulation.de/en/saudiarabia/admin/",
        license="Compilation page: no licence stated (reuse terms unclear; the figures are official GASTAT census "
        "results). Used only where no official open table exists: governorate and city populations, and the 1992, "
        "2004 and 2010 region totals. Region totals of 2022 come from the OCHA COD-PS table. Wikidata: CC0.",
        description="Resident population on census day 2022-05-10 of every governorate and of the cities, and the "
        "regional totals of the 1992, 2004, 2010 and 2022 censuses. Each unit carries its Wikidata item, which "
        "supplies the position that places the unit on a governorate outline.",
        used_for=["Governorate and city population", "Population change 2010-2022", "City positions and Arabic names"],
    )

    @staticmethod
    def _wd_file(ids):
        """Cache name from the ids in the batch, so a changed id list never reads a stale file."""
        return "wikidata/batch_" + hashlib.sha1("|".join(ids).encode()).hexdigest()[:10] + ".json"

    def _pages(self):
        return {name: (self.raw_dir / f"{name}.html").read_text(encoding="utf-8", errors="replace") for name in PAGES}

    def _qids(self):
        pages = self._pages()
        _, cities = parse_cities(pages["cities"])
        govs = parse_admin(pages["admin"])
        regs, _ = parse_cities(pages["cities"])
        return _wd_ids(cities, govs, regs)

    def fetch(self, force=False):
        for name, url in PAGES.items():
            self.download(url, f"{name}.html", force=force)
        ids = self._qids()
        for k in range(0, len(ids), BATCH):
            q = "|".join(ids[k:k + BATCH])
            url = (f"{WD_API}?action=wbgetentities&ids={q}&props=claims%7Clabels&languages=en%7Car&format=json")
            self.download(url, self._wd_file(ids[k:k + BATCH]), force=force)

    def process(self):
        pages = self._pages()
        regions, cities = parse_cities(pages["cities"])
        govs = parse_admin(pages["admin"])
        ids = _wd_ids(cities, govs, regions)
        wd = {}
        files = ["cities.html", "admin.html"]
        for k in range(0, len(ids), BATCH):
            rel = self._wd_file(ids[k:k + BATCH])
            files.append(rel)
            ents = json.loads((self.raw_dir / rel).read_text(encoding="utf-8")).get("entities", {})
            for qid, e in ents.items():
                coord = None
                for c in (e.get("claims") or {}).get("P625", []):
                    v = (c.get("mainsnak") or {}).get("datavalue", {}).get("value")
                    if v:
                        coord = (round(v["longitude"], 4), round(v["latitude"], 4))
                        break
                labels = e.get("labels") or {}
                wd[qid] = {"lon": coord[0] if coord else None, "lat": coord[1] if coord else None,
                           "label_en": (labels.get("en") or {}).get("value"),
                           "label_ar": (labels.get("ar") or {}).get("value")}
        for rec in cities + govs:
            rec.update({k: v for k, v in wd.get(rec["qid"], {}).items() if k in ("lon", "lat")})
            rec["label_en"] = wd.get(rec["qid"], {}).get("label_en")
            if not rec.get("name_ar"):
                rec["name_ar"] = wd.get(rec["qid"], {}).get("label_ar")
        no_pos = [r["name"] for r in cities + govs if r.get("lon") is None]
        print(f"    {len(regions)} regions, {len(govs)} governorates, {len(cities)} cities; "
              f"{len(no_pos)} without Wikidata coordinates")
        return {
            "vintage": "GASTAT census 2022-05-10 (also 2010-04-28, 2004-09-15, 1992-09-27 for regions)",
            "_files": files,
            "census_dates": ["1992-09-27", "2004-09-15", "2010-04-28", "2022-05-10"],
            "regions": regions,
            "governorates": govs,
            "cities": cities,
            "without_position": no_pos,
        }
