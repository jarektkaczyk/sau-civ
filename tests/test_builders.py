"""Builder helpers, the source registry and the data checks on a tiny synthetic dataset."""

import math
import re
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import BUILDERS
from pipeline.build.grids import Hexes, put_sums
from pipeline.build.infrastructure import hex_walk, links_of, sample_cells
from pipeline.build.lenses import MEANING, Segments, nice, percentile_domain
from pipeline.core.hexgrid import HexGrid
from pipeline.sources import BY_ID, SOURCES

ROOT = Path(__file__).resolve().parents[1]


class RegistryTest(unittest.TestCase):
    def test_sources_are_documented(self):
        self.assertGreaterEqual(len(SOURCES), 15)
        for s in SOURCES:
            self.assertTrue(s.id.startswith(("sa_", "energy_")), s.id)  # energy_*: the energy module (docs/ENERGY_PORT.md)
            for field in ("title", "publisher", "homepage", "license", "description"):
                self.assertTrue(getattr(s.info, field), f"{s.id}.{field}")
            self.assertTrue(s.info.homepage.startswith("https://"), s.id)

    def test_builder_requirements_exist(self):
        produced = {out for m in BUILDERS.values() for out in m.PRODUCES}
        for name, mod in BUILDERS.items():
            for req in getattr(mod, "REQUIRES", []):
                self.assertTrue(req in produced or req in BY_ID, f"{name} needs {req}")

    def test_no_foreign_names_in_public_code(self):
        # The pipeline, browser code and tests name no studio and carry no local paths.
        pat = re.compile("/User" + "s/|Beyond" + "Indie", re.I)
        for sub in ("pipeline", "web/js", "tests"):
            for f in (ROOT / sub).rglob("*"):
                if f.suffix in (".py", ".js") and f.name != "test_builders.py":
                    self.assertIsNone(pat.search(f.read_text(encoding="utf-8")), str(f))


class LensHelperTest(unittest.TestCase):
    def test_every_lens_has_a_legend_text(self):
        self.assertGreaterEqual(len(MEANING), 20)
        for lid, (meaning, note) in MEANING.items():
            self.assertFalse(check.CREDIT_WORDS.search(meaning + " " + (note or "")), lid)

    def test_nice_rounds_outward(self):
        self.assertEqual(nice(1234, True), 1300)
        self.assertEqual(nice(1234, False), 1200)

    def test_percentile_domain(self):
        dom = percentile_domain([1, 2, 3, 4, 5, 6, 7, 8, 9, 100], False)
        self.assertEqual(dom[0], 1)
        self.assertGreater(dom[1], 8)
        self.assertEqual(percentile_domain([None, None], False), None)

    def test_segments_nearest_distance(self):
        seg = Segments([[(0.0, 0.0), (100.0, 0.0)]])
        self.assertAlmostEqual(seg.nearest((50.0, 30.0)), 30.0)
        self.assertAlmostEqual(seg.nearest((130.0, 40.0)), 50.0)
        self.assertIsNone(Segments([]).nearest((0, 0), 100))


class GridTest(unittest.TestCase):
    def world(self):
        grid = HexGrid(12.0, 6, 6)
        owner = [-1] * grid.size
        for i in (14, 15, 20, 21):
            owner[i] = 0
        owner[8] = -2
        return {"grid": grid.to_dict(), "projection": {"min_x": 0.0, "max_y": 100.0, "margin": 0.0}, "owner": owner,
                "water": [0] * grid.size}

    def test_sums_stay_on_saudi_hexes(self):
        hx = Hexes(self.world())
        cx, cy = hx.grid.center(*hx.grid.col_row(14))
        lon, lat = hx.proj.inverse(cx, cy)
        doc = {"cell_deg": 0.05, "lon0": lon - 0.025, "lat_top": lat + 0.025, "cols": 4, "rows": 4,
               "grids": {"2020": [10] + [0] * 15}}
        out, lost = put_sums(hx, doc)
        self.assertEqual(sum(out["2020"]), 10)
        self.assertEqual(out["2020"][14], 10)
        self.assertEqual(lost["2020"]["lost"], 0)

    def test_foreign_cells_are_lost_not_moved(self):
        hx = Hexes(self.world())
        cx, cy = hx.grid.center(*hx.grid.col_row(8))
        lon, lat = hx.proj.inverse(cx, cy)
        doc = {"cell_deg": 0.05, "lon0": lon - 0.025, "lat_top": lat + 0.025, "cols": 2, "rows": 2, "grids": {"2020": [7, 0, 0, 0]}}
        out, lost = put_sums(hx, doc)
        self.assertEqual(sum(out["2020"]), 0)
        self.assertEqual(lost["2020"]["lost"], 7)


class InfrastructureTest(unittest.TestCase):
    def test_links_join_neighbours_only(self):
        grid = HexGrid(12.0, 20, 20)
        pts = [(10.0, 10.0), (200.0, 120.0)]
        runs = sample_cells(grid, pts)
        self.assertTrue(runs)
        links = links_of(grid, runs[0])
        self.assertTrue(links)
        for a, b in links:
            self.assertIn(b, grid.neighbours(a))
        walk = hex_walk(grid, runs[0][0], runs[0][-1])
        self.assertEqual(walk[0], runs[0][0])
        self.assertEqual(walk[-1], runs[0][-1])


class CheckTest(unittest.TestCase):
    def test_banned_lens_topics(self):
        for word in ("vote_2025", "Catholic share", "tribal map", "election turnout", "labor camps"):
            self.assertIsNotNone(check.BANNED_LENS.search(word), word)
        self.assertIsNone(check.BANNED_LENS.search("Night lights"))

    def test_text_rules_find_typography(self):
        r = check.Report(quiet=True)
        check.check_text_rules(r, ROOT)
        self.assertFalse(r.failed, r.lines)

    def test_lens_check_flags_a_credit_in_the_legend(self):
        ctx = {"n": 4, "owner": [0, 0, -1, -1], "land": 2}
        lens = {"id": "x", "group": "g", "name": "X", "unit": "u", "format": "int", "scale": "linear", "ramp": ["#000000", "#ffffff"],
                "higher_is": "neutral", "source": "s", "description": "Share (GHSL R2023A).", "domain": [0, 1], "values": [1, 2, None, None],
                "method": "m"}
        r = check.Report(quiet=True)
        check.check_lenses(r, {"groups": [{"id": "g"}], "lenses": [lens]}, ctx, {"s"})
        self.assertTrue(any("names a source" in m for _, m in r.lines))
        lens["description"] = "Share of land."
        r = check.Report(quiet=True)
        check.check_lenses(r, {"groups": [{"id": "g"}], "lenses": [lens]}, ctx, {"s"})
        self.assertFalse(any(lv == "FAIL" for lv, _ in r.lines), r.lines)


if __name__ == "__main__":
    unittest.main()


class LandShareTest(unittest.TestCase):
    def test_shares_never_exceed_one_hundred(self):
        from collections import Counter

        from pipeline.build.world import land_pct

        counts = Counter({60: 64, 30: 29, 20: 7, 40: 0})
        out = land_pct(counts, 100, 500)
        self.assertLessEqual(sum(out.values()), 100)
        self.assertEqual(sum(out.values()), 100)
        counts = Counter({60: 333, 30: 333, 20: 334})
        self.assertEqual(sum(land_pct(counts, 1000, 500).values()), 100)
