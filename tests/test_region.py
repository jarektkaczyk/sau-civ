"""The map window, projection and the grid of the drawn country."""

import math
import unittest

from pipeline.core import region
from pipeline.core.geo import Albers, MapProjection
from pipeline.core.hexgrid import HexGrid
from pipeline.build.world import ABBR, inscribed_window, wadi_rank
from pipeline.sources.sa_ghsl import mollweide, mollweide_inverse, tile_range


class RegionTest(unittest.TestCase):
    def test_view_inside_source_window(self):
        self.assertLessEqual(region.LON[0], region.VIEW_LON[0])
        self.assertGreaterEqual(region.LON[1], region.VIEW_LON[1])
        self.assertLessEqual(region.LAT[0], region.VIEW_LAT[0])
        self.assertGreaterEqual(region.LAT[1], region.VIEW_LAT[1])

    def test_projection_keeps_the_kingdom_inside_the_map(self):
        a = Albers(**region.ALBERS)
        x0, y0, x1, y1 = region.VIEW_BOX
        sx0, sy0, sx1, sy1 = inscribed_window(a)
        self.assertTrue(sx0 <= x0 and sy0 <= y0 and x1 <= sx1 and y1 <= sy1, "the drawn box lies inside the source window")
        proj = MapProjection(x0, y1, 0.0)
        w, h = x1 - x0, y1 - y0
        for name, lon, lat in (("Riyadh", 46.7, 24.6), ("Jeddah", 39.2, 21.5), ("Tabuk", 36.6, 28.4), ("Jizan", 42.6, 16.9),
                               ("Dammam", 50.1, 26.4), ("Sharurah", 47.1, 17.5)):
            x, y = proj(lon, lat)
            self.assertTrue(0 < x < w and 0 < y < h, name)
        grid = HexGrid.covering(w, h, region.HEX_RADIUS_KM)
        self.assertGreater(grid.size, 8000)
        self.assertLess(grid.size, 20000)

    def test_projection_round_trip(self):
        proj = MapProjection(-1000.0, 900.0, 0.0)
        x, y = proj(46.7, 24.6)
        lon, lat = proj.inverse(x, y)
        self.assertAlmostEqual(lon, 46.7, places=6)
        self.assertAlmostEqual(lat, 24.6, places=6)

    def test_region_codes_are_unique(self):
        self.assertEqual(len(set(ABBR.values())), len(ABBR))
        self.assertEqual(len(ABBR), 13)

    def test_wadi_rank_orders_by_catchment(self):
        self.assertEqual(wadi_rank(300000), 1)
        self.assertEqual(wadi_rank(8000), 7)
        self.assertLess(wadi_rank(120000), wadi_rank(20000))


class MollweideTest(unittest.TestCase):
    def test_round_trip(self):
        for lon, lat in ((46.7, 24.6), (39.2, 21.5), (55.0, 17.0), (35.0, 32.0)):
            x, y = mollweide(lon, lat)
            lo, la = mollweide_inverse(x, y)
            self.assertAlmostEqual(lo, lon, places=5)
            self.assertAlmostEqual(la, lat, places=5)

    def test_equator_scale(self):
        x, y = mollweide(90.0, 0.0)
        self.assertAlmostEqual(y, 0.0, places=3)
        self.assertAlmostEqual(x, 2 * math.sqrt(2) / math.pi * 6378137.0 * math.pi / 2, delta=1)

    def test_tiles_cover_riyadh_and_jeddah(self):
        rows, cols = tile_range()
        for lon, lat in ((46.7, 24.6), (39.2, 21.5), (34.6, 28.0), (55.5, 20.0)):
            x, y = mollweide(lon, lat)
            c = math.floor((x + 18041000.0) / 1e6) + 1
            r = math.floor((9000000.0 - y) / 1e6) + 1
            self.assertIn(c, cols)
            self.assertIn(r, rows)


if __name__ == "__main__":
    unittest.main()
