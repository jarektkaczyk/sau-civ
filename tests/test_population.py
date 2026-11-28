"""The population figures the page shows: the GASTAT estimate for the kingdom and the census for its parts.

The official values are checked against the shipped files in web/data (sources: GASTAT Population Estimates
Statistics 2025 and 2024; GASTAT census 2022-05-10).
"""

import json
import unittest
from pathlib import Path

from pipeline.sources.sa_stats_estimates import parse_estimates

DATA = Path(__file__).resolve().parent.parent / "web" / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


SHEET = [
    ["Saudi 2024", None, None, "Non-Saudi 2024", None, None, "Total 2024"],
    ["Age Group", "Female", "Male", "Total", "Female", "Male", "Total", "Female", "Male", "Total"],
    ["0-4", 10.0, 11.0, 21.0, 1.0, 2.0, 3.0, 11.0, 13.0, 24.0],
    ["80+", 5.0, 4.0, 9.0, 1.0, 1.0, 2.0, 6.0, 5.0, 11.0],
    ["Total", 15.0, 15.0, 30.0, 2.0, 3.0, 5.0, 17.0, 18.0, 35.0],
]


SHEET_2025 = [
    ["Age Group", "Saudi 2025", None, None, "Non-Saudi 2025", None, None, "Total"],
    [None, "Female", "Male", "Total", "Female", "Male", "Total", "Female", "Male", "Total"],
    ["0-4", 10.0, 11.0, 21.0, 1.0, 2.0, 3.0, 11.0, 13.0, 24.0],
    ["85+", 5.0, 4.0, 9.0, 1.0, 1.0, 2.0, 6.0, 5.0, 11.0],
    ["Total", 15.0, 15.0, 30.0, 2.0, 3.0, 5.0, 17.0, 18.0, 35.0],
]


class EstimateParseTest(unittest.TestCase):
    def test_the_2025_layout_takes_the_year_of_the_groups(self):
        y = parse_estimates(SHEET_2025)
        self.assertEqual(list(y), [2025])
        self.assertEqual((y[2025]["population"], y[2025]["saudi"], y[2025]["non_saudi"]), (35, 30, 5))
        self.assertEqual(y[2025]["ages"], {"0_4": 24, "85Plus": 11})

    def test_totals_sexes_and_age_groups(self):
        y = parse_estimates(SHEET)[2024]
        self.assertEqual((y["population"], y["male"], y["female"]), (35, 18, 17))
        self.assertEqual((y["saudi"], y["non_saudi"]), (30, 5))
        self.assertEqual(y["ages"], {"0_4": 24, "80Plus": 11})


class ShippedFiguresTest(unittest.TestCase):
    def test_kingdom_is_the_mid_2025_estimate(self):
        n = load("nation.json")
        self.assertEqual(n["nation"]["population"], 37081104)
        self.assertEqual(n["population_date"], "2025-07-01")
        self.assertEqual(n["nation"]["growth_years"], [2022, 2025])
        self.assertEqual(n["nation"]["male"] + n["nation"]["female"], 37081104)
        self.assertEqual(n["nation"]["pop_series"]["2023"], 33702731)
        self.assertEqual(n["nation"]["pop_series"]["2024"], 35300280)

    def test_regions_add_up_to_the_census_total(self):
        n = load("nation.json")
        states = load("states.json")
        self.assertEqual(n["nation"]["census"]["population"], 32175224)
        self.assertEqual(sum(s["population"] for s in states), 32175224)
        by = {s["name"]: s["population"] for s in states}
        self.assertEqual(by["Riyadh"], 8591748)
        self.assertEqual(by["Makkah"], 8021463)
        self.assertEqual(by["Tabuk"], 886036)

    def test_riyadh_and_jeddah_are_the_census_cities(self):
        cities = {c["name"]: c for c in load("cities.json")}
        self.assertEqual(cities["Riyadh"]["population"], 6924566)
        self.assertEqual(cities["Jeddah"]["population"], 3712917)
        self.assertEqual(cities["Riyadh"]["pop_series"]["2022"], 6924566)
        self.assertEqual(cities["Haql"]["region"], "SA07")  # Tabuk region, not Al Jawf
        self.assertIn("Rahimah", cities)
        self.assertEqual(cities["Al Hofuf and Al Mubarraz"]["population"], 729606)
        self.assertNotIn("Ras Tanura", cities)

    def test_governorates_take_their_census_figure_and_region(self):
        c = load("counties.json")
        rows = {r[1]: dict(zip(c["columns"], r)) for r in c["rows"]}
        self.assertEqual(rows["Riyadh"]["population"], 7009120)
        self.assertEqual(rows["Jiddah"]["population"], 3751722)
        self.assertEqual(rows["Al Ahsa Governorate"]["population"], 1104267)
        self.assertEqual(rows["Abha"]["population"], 422243)
        self.assertEqual(rows["Badr"]["population"], 58259)
        self.assertEqual(rows["Badr Al Janub"]["population"], 7991)
        self.assertEqual(rows["Tathlith"]["population"], 36451 + 10969)  # with Al-Amwah, split from it
        self.assertEqual((rows["Tabuk"]["state"], rows["Haqil"]["state"], rows["Sharurah"]["state"]), ("TB", "TB", "NJ"))
        self.assertTrue(all(r["population"] is not None for r in rows.values()))
        # Dammam governorate (1,532,326) has no outline in the boundary file.
        self.assertEqual(sum(r["population"] for r in rows.values()), 32175224 - 1532326)


if __name__ == "__main__":
    unittest.main()
