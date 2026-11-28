"""wonders.json (heritage, giga-projects, holy mosques) and resources.json (oil and gas).

Power plants and the desalination plants that share their site are not here: the energy module (build/energy.py, energy.json) owns them, so none is drawn twice.

The two holy mosques and the UNESCO properties are shown with a quiet marker and plain wording. The lists are short and
the rule for each is stored in the file.
"""

from __future__ import annotations

from collections import defaultdict

from ..core.store import load_interim, load_interim_payload, write_web
from .infrastructure import Locator

REQUIRES = ["_world", "sa_sites"]
PRODUCES = ["wonders.json", "resources.json"]

# UNESCO id -> sprite motif (render/art/sites.js WONDER_MOTIFS)
UNESCO_MOTIF = {"1293": "carved", "1329": "fort", "1361": "adobe", "1472": "carved", "1563": "desert", "1619": "carved",
                "1699": "desert", "1712": "mound"}
GIGA_MOTIF = "towers"
SACRED_MOTIF = "mosque"

RESOURCE_TYPES = [
    {"id": "oil_field", "name": "Oil field", "category": "energy", "icon": "r-oil", "emoji": "O", "color": "#2f2a26",
     "unit": "sites", "description": "Large oil fields and processing centres.", "source": "sa_sites"},
    {"id": "refinery", "name": "Refining and export", "category": "energy", "icon": "r-oil", "emoji": "R",
     "color": "#6b3a2a", "unit": "sites", "description": "Refineries, export terminals and the industrial cities of Jubail "
     "and Yanbu.", "source": "sa_sites"},
]


def build() -> None:
    world = load_interim("_world")
    loc = Locator(world)
    sites_p = load_interim_payload("sa_sites")
    sites = sites_p["data"]

    # --- wonders -----------------------------------------------------------------------------------------------------
    wonders = []
    for u in sites["unesco"]:
        if u["lon"] is None:
            continue
        at = loc.place(u["lon"], u["lat"], rings=4)
        if at is None:
            continue
        wid = u["id"]
        wonders.append({
            "id": wid, "name": u["name"], "short": u["name"], "kind": "unesco", "rule": "unesco_property", "rank": None,
            "curated": False, "motif": UNESCO_MOTIF.get(wid[4:], "adobe"),
            "metrics": {"inscribed": u["inscribed"], "category": u["category"], "area_ha": u["area_ha"]},
            "ref": u["ref"], "component": None, "component_id": None, "cells": None, "cbsa": None, **at,
        })
    for s in sites["sites"]:
        if s["kind"] not in ("giga", "sacred"):
            continue
        at = loc.place(s["lon"], s["lat"], rings=4)
        if at is None:
            continue
        wonders.append({
            "id": s["id"], "name": s["name"], "short": s["name"], "kind": "landmark",
            "rule": "giga_project" if s["kind"] == "giga" else "holy_mosque", "rank": None, "curated": True,
            "motif": GIGA_MOTIF if s["kind"] == "giga" else SACRED_MOTIF, "metrics": {"note": s["note"]},
            "ref": s["ref"], "component": None, "component_id": None, "cells": None, "cbsa": None, **at,
        })
    write_web("wonders.json", {
        "version": 1,
        "vintage": {"heritage": sites_p.get("vintage"), "projects": sites_p.get("vintage")},
        "sources": ["sa_sites"],
        "rules": [
            {"id": "unesco_property", "kind": "unesco", "text": "Every UNESCO World Heritage property of the kingdom "
             "with a position in the UNESCO list (8)."},
            {"id": "giga_project", "kind": "landmark", "text": "The large development projects with a published "
             "position: NEOM and its Sindalah and Trojena sites, The Red Sea, Qiddiya, Diriyah, King Salman Park, "
             "New Murabba, King Abdullah Economic City and Jazan City. They are plans and works in progress, drawn "
             "at the position of their Wikipedia page."},
            {"id": "holy_mosque", "kind": "landmark", "text": "Masjid al-Haram in Makkah and the Prophet's Mosque in "
             "Madinah. They are places of worship, marked quietly."},
        ],
        "national": {"unesco_properties": len(sites["unesco"])},
        "wonders": wonders,
    })

    # --- resources ---------------------------------------------------------------------------------------------------
    items = []
    for s in sites["sites"]:
        if s["kind"] not in ("oil_field", "refinery", "industrial"):
            continue
        typ = {"industrial": "refinery"}.get(s["kind"], s["kind"])
        at = loc.place(s["lon"], s["lat"], keep_water=False, rings=4)
        if at is None:
            continue
        items.append({"id": s["id"], "type": typ, "name": s["name"], "value": None, "status": "operating", "operator": None,
                      "detail": s["note"], "year": None, "status_label": "Operating", "status_note": None, "ref": s["ref"],
                      **at})
    items.sort(key=lambda it: (it["type"], -(it["value"] or 0), it["name"]))
    by_type: dict = defaultdict(lambda: {"count": 0, "value": 0.0})
    for it in items:
        b = by_type[it["type"]]
        b["count"] += 1
        b["value"] += it["value"] or 0
    unit = {t["id"]: t["unit"] for t in RESOURCE_TYPES}
    national = {t: {"count": b["count"], "value": round(b["value"], 1) if unit[t] == "MW" else None, "unit": unit[t],
                    "by_status": {"operating": {"count": b["count"], "value": round(b["value"], 1) if unit[t] == "MW" else None}}}
                for t, b in by_type.items()}
    by_state: dict = defaultdict(lambda: defaultdict(lambda: {"count": 0, "value": 0.0}))
    for it in items:
        b = by_state[it["state"]][it["type"]]
        b["count"] += 1
        b["value"] += it["value"] or 0
    states_summary = {st: {ty: {"count": b["count"], "value": round(b["value"], 1) if unit[ty] == "MW" else None, "unit": unit[ty]}
                           for ty, b in types.items()} for st, types in by_state.items()}
    write_web("resources.json", {
        "version": 1,
        "vintage": {"oil_gas": sites_p.get("vintage")},
        "sources": ["sa_sites"],
        "types": RESOURCE_TYPES,
        "items": items,
        "summary": {"note": "Totals cover the mapped sites only.", "national": national, "states": states_summary},
        "rules": {
            "oil_gas": "Rule: a short list of the best-known oil fields and refineries whose "
            "Wikipedia page gives a position. It is not a census of Saudi facilities.",
        },
    })
    print(f"    {len(wonders)} wonders (sites), {len(items)} resource items")


def check(web_dir) -> list[tuple[str, str]]:
    import json
    from pathlib import Path

    out = []
    for name in ("wonders.json", "resources.json"):
        path = Path(web_dir) / name
        if not path.exists():
            out.append(("NOTE", f"{name} not built"))
            continue
        doc = json.loads(path.read_text())
        rows = doc.get("wonders") or doc.get("items") or []
        bad = [r.get("id") for r in rows if not isinstance(r.get("cell"), int) or r["cell"] < 0]
        out.append(("FAIL" if bad else "PASS", f"{name}: {len(rows)} entries" + (f"; bad cells: {bad[:3]}" if bad else "")))
    return out
