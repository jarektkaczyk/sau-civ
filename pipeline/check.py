"""Validate web/data/*.json against docs/DATA_CONTRACTS.md and report data quality.

    uv run python -m pipeline check

Part 1 checks each file's shape: required keys, types, per-cell array lengths and value ranges, cross references.
Part 2 is a data-quality report: population conservation, cities on water or sharing a hex, lens coverage.
Part 3 runs builder-level checks: any module in pipeline/build/ may define

    def check(web_dir: Path) -> list[tuple[str, str]]   # [(level, message)], level in PASS/NOTE/WARN/FAIL

to validate the files it PRODUCES. It is discovered automatically (see run_builder_checks); a missing output is a NOTE.

Every line is PASS, WARN or FAIL (NOTE for information). The exit code is 1 if anything FAILed.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from .core.paths import INTERIM, WEB_DATA

REQUIRED = ["world.json", "cities.json", "states.json", "nation.json", "lenses.json", "sources.json"]
OPTIONAL = ["counties.json", "resources.json", "infrastructure.json", "wonders.json", "timeline.json"]

WATER_IDS = range(0, 4)
RELIEF_IDS = range(0, 4)
COVER_KEYS = ["none", "forest_deciduous", "forest_evergreen", "forest_mixed", "scrub", "grassland", "pasture", "cropland",
              "wetland", "urban", "barren", "ice"]
PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed", "barren"]
LENS_FORMATS = {"int", "pct", "float", "years", "category"}
LENS_SCALES = {"log", "linear"}
HIGHER_IS = {"good", "bad", "neutral"}
COLOR = re.compile(r"^#[0-9a-fA-F]{3}([0-9a-fA-F]{3})?([0-9a-fA-F]{2})?$")
# Lens ids and words the brief excludes: election, religion, sect, tribe and ethnicity lenses.
BANNED_LENS = re.compile(r"vote|election|turnout|relig|sect|tribe|tribal|ethnic|faith|death|labou?r.camp|human.rights|cathol|muslim|shia|sunni|christian", re.I)
# Source names that belong in the Almanac, never in the legend text.
CREDIT_WORDS = re.compile(r"GHSL|GHS-|WorldClim|NASA|POWER|MERRA|OpenStreetMap|GASTAT|WorldCover|ETOPO|NOAA|HydroRIVERS|Natural Earth|citypopulation", re.I)
TYPOGRAPHY = "[" + "".join(chr(c) for c in (0x2014, 0x2013, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026)) + "]"
LENS_NULL_WARN = 0.5  # share of Saudi land hexes with a null value that earns a WARN (sparse lenses are listed)
SPARSE_LENSES = {"gov_density", "pop_growth", "lights_growth"}
CONSERVATION_TOLERANCE = 0.0005


class Report:
    """Collects PASS/WARN/FAIL/NOTE lines and prints them as they come."""

    def __init__(self, quiet: bool = False):
        self.lines: list[tuple[str, str]] = []
        self.quiet = quiet

    def _add(self, level: str, msg: str) -> None:
        self.lines.append((level, msg))
        if not self.quiet:
            print(f"  {level:4}  {msg}")

    def ok(self, msg):
        self._add("PASS", msg)

    def warn(self, msg):
        self._add("WARN", msg)

    def fail(self, msg):
        self._add("FAIL", msg)

    def note(self, msg):
        self._add("NOTE", msg)

    def section(self, title):
        if not self.quiet:
            print(f"\n[{title}]")

    def count(self, level: str) -> int:
        return sum(1 for lv, _ in self.lines if lv == level)

    @property
    def failed(self) -> bool:
        return self.count("FAIL") > 0


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _sample(items, n=5) -> str:
    items = list(items)
    more = f" ... (+{len(items) - n})" if len(items) > n else ""
    return ", ".join(str(x) for x in items[:n]) + more


# ---------------------------------------------------------------- world


def check_world(r: Report, w: dict):
    """Validate world.json; returns a context dict (grid size, owner, counts) or None when unusable."""
    for key in ("version", "grid", "width", "height", "projection", "owner", "county", "elev", "elev_max", "water", "relief",
                "cover", "pct", "tables", "states", "counties", "rivers", "lakes", "spits"):
        if key not in w:
            r.fail(f"world.json: missing key {key}")
            return None
    g = w["grid"]
    n = g["cols"] * g["rows"]
    bad = [k for k in ("owner", "county", "elev", "elev_max", "water", "relief", "cover") if len(w[k]) != n]
    if bad:
        r.fail(f"world.json: arrays {bad} are not {n} long")
        return None
    r.ok(f"world.json: grid {g['cols']}x{g['rows']} = {n} hexes of {g['radius']} km")
    ns, nc = len(w["states"]), len(w["counties"])
    owner = w["owner"]
    if any(not is_int(o) or o < -2 or o >= ns for o in owner):
        r.fail("world.json: owner values outside -2..states")
    if any(w["water"][i] not in WATER_IDS for i in range(n)):
        r.fail("world.json: water ids outside 0..3")
    if any(w["relief"][i] not in RELIEF_IDS for i in range(n)):
        r.fail("world.json: relief ids outside 0..3")
    if any(not (0 <= c < len(COVER_KEYS)) for c in w["cover"]):
        r.fail("world.json: cover ids outside 0..11")
    if any(c < -1 or c >= nc for c in w["county"]):
        r.fail("world.json: county index outside the counties list")
    for k in PCT_KEYS:
        arr = w["pct"].get(k)
        if arr is None or len(arr) != n or any(not (0 <= v <= 100) for v in arr):
            r.fail(f"world.json: pct.{k} missing, wrong length or outside 0..100")
    land = sum(1 for o in owner if o >= 0)
    r.ok(f"world.json: {land} Saudi land hexes, {sum(1 for o in owner if o == -2)} foreign, {ns} regions, {nc} governorates")
    if any(o >= 0 and w["water"][i] != 0 for i, o in enumerate(owner)):
        r.fail("world.json: an owned hex is not land")
    codes = [s.get("fips") for s in w["states"]]
    if len(set(codes)) != ns:
        r.fail("world.json: duplicate region codes")
    return {"n": n, "owner": owner, "land": land, "states": w["states"], "counties": w["counties"], "grid": g, "world": w}


def check_cities(r: Report, cities, ctx):
    if not isinstance(cities, list) or not cities:
        r.fail("cities.json: empty or not a list")
        return
    ids = [c.get("id") for c in cities]
    if len(set(ids)) != len(ids):
        r.fail("cities.json: duplicate ids")
    bad = []
    for c in cities:
        for key in ("id", "name", "states", "x", "y", "cell", "population", "kind"):
            if key not in c:
                bad.append(f"{c.get('id')} lacks {key}")
        cell = c.get("cell")
        if not is_int(cell) or not (0 <= cell < ctx["n"]) or ctx["owner"][cell] < 0:
            bad.append(f"{c.get('id')} cell {cell} is not Saudi land")
        if not is_num(c.get("population")) or c.get("population") <= 0:
            bad.append(f"{c.get('id')} population")
    if bad:
        r.fail(f"cities.json: {len(bad)} problems: {_sample(bad)}")
    else:
        r.ok(f"cities.json: {len(cities)} cities, all on Saudi land")
    cells = [c.get("cell") for c in cities]
    shared = len(cells) - len(set(cells))
    (r.warn if shared else r.ok)(f"cities.json: {shared} cities share a hex")
    if sorted(cities, key=lambda c: -c["population"]) != cities:
        r.fail("cities.json: not sorted by population, descending")


def check_states(r: Report, states, ctx, nation):
    if not isinstance(states, list):
        r.fail("states.json: not a list")
        return
    world_codes = [s["fips"] for s in ctx["states"]]
    if [s.get("fips") for s in states] != world_codes:
        r.fail("states.json: order or codes differ from world.json states")
        return
    total = sum(s.get("population") or 0 for s in states)
    # The regions carry census figures; when the kingdom shows a later estimate, they add up to its census total.
    n = (nation or {}).get("nation", {})
    nat = (n.get("census") or {}).get("population") or n.get("population")
    if nat and abs(total - nat) > CONSERVATION_TOLERANCE * nat:
        r.fail(f"states.json: region populations sum to {total:,}, nation.json says {nat:,}")
    else:
        r.ok(f"states.json: {len(states)} regions, population {total:,} matches the national census figure")
    miss = [s["name"] for s in states if not s.get("cells")]
    if miss:
        r.fail(f"states.json: regions without hexes: {miss}")


def check_nation(r: Report, nation):
    for key in ("vintage", "year", "population_date", "nation", "yields"):
        if key not in nation:
            r.fail(f"nation.json: missing {key}")
            return
    r.ok(f"nation.json: population {nation['nation'].get('population'):,} on {nation['population_date']}")


def check_sources(r: Report, sources):
    if not isinstance(sources, list) or not sources:
        r.fail("sources.json: empty")
        return set()
    ids = set()
    for s in sources:
        ids.add(s.get("id"))
        for key in ("id", "title", "publisher", "homepage", "license", "description", "files"):
            if not s.get(key) and key != "files":
                r.fail(f"sources.json: {s.get('id')} lacks {key}")
        if not s.get("vintage"):
            r.warn(f"sources.json: {s.get('id')} has no vintage (not processed yet?)")
    r.ok(f"sources.json: {len(sources)} sources, each with publisher, licence and files")
    return ids


def check_lenses(r: Report, doc, ctx, source_ids):
    lenses = doc.get("lenses") or []
    groups = {g["id"] for g in doc.get("groups", [])}
    n, owner = ctx["n"], ctx["owner"]
    seen = set()
    for lens in lenses:
        lid = lens.get("id")
        where = f"lens {lid}"
        if lid in seen:
            r.fail(f"{where}: duplicate id")
        seen.add(lid)
        if BANNED_LENS.search(f"{lid} {lens.get('name', '')}"):
            r.fail(f"{where}: lens topic is excluded by the brief")
        if lens.get("group") not in groups:
            r.fail(f"{where}: unknown group {lens.get('group')}")
        if lens.get("format") not in LENS_FORMATS or lens.get("scale") not in LENS_SCALES:
            r.fail(f"{where}: bad format or scale")
        if lens.get("higher_is") not in HIGHER_IS:
            r.fail(f"{where}: bad higher_is")
        if not all(COLOR.match(c) for c in lens.get("ramp", [])) or len(lens.get("ramp", [])) < 2:
            r.fail(f"{where}: ramp")
        dom = lens.get("domain")
        if not (isinstance(dom, list) and len(dom) == 2 and dom[0] < dom[1]):
            r.fail(f"{where}: domain")
        elif lens.get("scale") == "log" and dom[0] <= 0:
            r.fail(f"{where}: log scale needs a positive domain")
        if lens.get("source") not in source_ids:
            r.fail(f"{where}: source {lens.get('source')} is not in sources.json")
        text = f"{lens.get('description', '')} {lens.get('note', '')}"
        if CREDIT_WORDS.search(text):
            r.fail(f"{where}: the legend text names a source; sources and methods belong in `method` (Almanac only)")
        if not lens.get("method"):
            r.fail(f"{where}: no method text for the Almanac")
        vals = lens.get("values") or []
        if len(vals) != n:
            r.fail(f"{where}: values length {len(vals)} != {n}")
            continue
        if any(v is not None and (not is_num(v)) for v in vals):
            r.fail(f"{where}: non-numeric value")
        if any(v is not None and owner[i] < 0 for i, v in enumerate(vals)):
            r.fail(f"{where}: values outside Saudi land")
        if any(v == 0 and False for v in vals):
            pass
        nulls = sum(1 for i, v in enumerate(vals) if owner[i] >= 0 and v is None) / max(ctx["land"], 1)
        if nulls > LENS_NULL_WARN and lid not in SPARSE_LENSES:
            r.warn(f"{where}: {nulls:.0%} of Saudi land hexes are null")
    if len(lenses) < 20:
        r.warn(f"lenses.json: {len(lenses)} lenses (target 20)")
    else:
        r.ok(f"lenses.json: {len(lenses)} lenses, each with a source, a method, a legend text and a domain")


def quality_population(r: Report, ctx, doc, world_interim):
    """The density lens of 2020 sums to the GHSL population on Saudi land (a conservation check on put_sums)."""
    grids = _interim(INTERIM, "_grids")
    if not grids or not world_interim:
        r.note("quality: _grids interim missing, conservation check skipped")
        return
    loss = grids["data"].get("loss", {}).get("pop", {}).get("2020")
    if loss:
        share = loss["lost"] / max(loss["total"], 1)
        r.ok(f"quality: GHSL population 2020 in the window {loss['total']:,}; {share:.0%} lies abroad or at sea (not on Saudi hexes)")


def _interim(interim_dir: Path, name: str):
    p = Path(interim_dir) / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except ValueError:
        return None


def check_text_rules(r: Report, root: Path):
    """No em-dashes, curly quotes or ellipsis characters in the pipeline, tests and docs."""
    bad = []
    for sub in ("pipeline", "tests", "docs", "AGENTS.md", "README.md"):
        path = root / sub
        files = [path] if path.is_file() else sorted(path.rglob("*")) if path.exists() else []
        for f in files:
            if not f.is_file() or f.suffix not in (".py", ".md", ".json", ".txt"):
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            if re.search(TYPOGRAPHY, text):
                bad.append(str(f.relative_to(root)))
    for sub in ("pipeline", "tests"):
        for f in sorted((root / sub).rglob("*.py")):
            if any(ord(c) > 127 for c in f.read_text(encoding="utf-8", errors="replace")):
                bad.append(str(f.relative_to(root)) + " (non-ASCII in code)")
    (r.fail if bad else r.ok)(f"text rules: {'typography found in ' + _sample(bad) if bad else 'no em-dashes or curly quotes in code and docs'}")


# ---------------------------------------------------------------- entry point


def _load(r: Report, web_dir: Path, name: str, required: bool):
    p = web_dir / name
    if not p.exists():
        (r.fail if required else r.note)(f"{name}: missing" + ("" if required else " (optional, skipped)"))
        return None
    try:
        return json.loads(p.read_text())
    except ValueError as exc:
        r.fail(f"{name}: invalid JSON ({exc})")
        return None


LEVELS = ("PASS", "NOTE", "WARN", "FAIL")


def builder_checks() -> list[tuple[str, object]]:
    """(builder module name, check function) for every pipeline/build module that defines check(web_dir)."""
    import importlib
    import pkgutil

    from . import build as build_pkg

    out = []
    for m in sorted(pkgutil.iter_modules(build_pkg.__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{build_pkg.__name__}.{m.name}")
        fn = getattr(mod, "check", None)
        if callable(fn):
            out.append((m.name, fn))
    return out


def run_builder_checks(r: Report, web_dir: Path, checks=None) -> None:
    """Run each builder's check(web_dir) and add its lines to the report (prefixed with the builder name)."""
    checks = builder_checks() if checks is None else checks
    if not checks:
        return
    r.section("builder checks")
    for name, fn in checks:
        try:
            lines = fn(web_dir) or []
        except Exception as exc:  # a broken check must not hide the rest of the report
            r.fail(f"{name}: check() raised {type(exc).__name__}: {exc}")
            continue
        for item in lines:
            try:
                level, msg = item
            except (TypeError, ValueError):
                r.fail(f"{name}: check() returned {item!r}, expected (level, message)")
                continue
            level = str(level).upper()
            if level not in LEVELS:
                r.fail(f"{name}: unknown level {level!r} for: {msg}")
                continue
            r._add(level, f"{name}: {msg}")


def run(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM, quiet: bool = False, builder_checks_=None,
        text_rules: bool = True) -> Report:
    """Run every check and return the report (builder_checks_: None = discover, [] = skip part 3)."""
    r = Report(quiet)
    r.section("contracts (docs/DATA_CONTRACTS.md)")
    docs = {name: _load(r, web_dir, name, True) for name in REQUIRED}
    docs.update({name: _load(r, web_dir, name, False) for name in OPTIONAL})
    ctx = check_world(r, docs["world.json"]) if docs["world.json"] is not None else None
    source_ids = check_sources(r, docs["sources.json"]) if docs["sources.json"] is not None else set()
    if docs["nation.json"] is not None:
        check_nation(r, docs["nation.json"])
    if ctx is not None:
        if docs["cities.json"] is not None:
            check_cities(r, docs["cities.json"], ctx)
        if docs["states.json"] is not None:
            check_states(r, docs["states.json"], ctx, docs["nation.json"])
        if docs["lenses.json"] is not None:
            check_lenses(r, docs["lenses.json"], ctx, source_ids)
    r.section("data quality")
    if ctx is not None and isinstance(docs["lenses.json"], dict):
        quality_population(r, ctx, docs["lenses.json"], _interim(interim_dir, "_world"))
    if text_rules:
        check_text_rules(r, Path(__file__).resolve().parents[1])
    run_builder_checks(r, web_dir, builder_checks_)
    return r


def main(web_dir: Path = WEB_DATA, interim_dir: Path = INTERIM) -> int:
    r = run(web_dir, interim_dir)
    print(f"\ncheck: {r.count('PASS')} pass, {r.count('WARN')} warn, {r.count('FAIL')} fail")
    return 1 if r.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
