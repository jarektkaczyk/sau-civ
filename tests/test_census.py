"""Parsing of the census pages and the figures built from them."""

import unittest

from pipeline.build.admin import ascii_name, city_name, median_age
from pipeline.build.units import norm_ar
from pipeline.sources.sa_census_places import parse_admin, parse_cities

CITIES = """
<tr itemscope="" itemtype="http://schema.org/AdministrativeArea"><td id="i1" class="rname" data-wd="Q1" data-status="Reg"><a><span itemprop="name">Ar-Riy</span></a> [<span itemprop="name">Riyadh</span>]</td><td class="rabbr">RYD</td><td class="rnative">R</td><td class="rarea">1</td><td class="rpop">1,000</td><td class="rpop">2,000</td><td class="rpop">3,000</td><td class="rpop">4,000</td></tr>
<tr itemscope="" itemtype="http://schema.org/City"><td class="rname" data-wd="Q2"><a><span itemprop="name">Abh</span></a></td><td class="radm">ASI</td><td class="rnative rev">A</td><td class="rpop">...</td><td class="rpop">203,678</td><td class="rpop">236,157</td><td class="rpop">334,290</td></tr>
"""
ADMIN = """
<tbody class="admin1"><tr class="rname"><td class="rname" data-wd="Q10" data-area="100"><span itemprop="name">Al-Bahah</span></td><td class="rstatus">Region</td><td class="rnative">B</td><td class="rpop">339,174</td></tr></tbody>
<tbody class="admin2"><tr><td class="rname" data-wd="Q11" data-area="3726"><span itemprop="name">Al-Aqiq</span></td><td class="rstatus">Governorate</td><td class="rnative">A</td><td class="rpop">37,608</td></tr></tbody>
"""


class CensusParseTest(unittest.TestCase):
    def test_cities_page(self):
        regions, cities = parse_cities(CITIES)
        self.assertEqual(regions["Q1"]["census"], [1000, 2000, 3000, 4000])
        self.assertEqual(regions["Q1"]["abbr"], "RYD")
        self.assertEqual(cities[0]["census"], [None, 203678, 236157, 334290])
        self.assertEqual(cities[0]["region_abbr"], "ASI")

    def test_admin_page_assigns_the_region(self):
        gov = parse_admin(ADMIN)
        self.assertEqual(len(gov), 1)
        self.assertEqual(gov[0]["population"], 37608)
        self.assertEqual(gov[0]["region_qid"], "Q10")
        self.assertEqual(gov[0]["area_km2"], 3726.0)


class FigureTest(unittest.TestCase):
    def test_median_age_interpolates_inside_the_group(self):
        bands = {"00_04": 100, "05_09": 100, "10_14": 100, "15_19": 100, "100Plus": 0}
        self.assertAlmostEqual(median_age(bands), 10.0, places=6)

    def test_names(self):
        self.assertEqual(ascii_name("Al-B\u0101\u1e25ah"), "Al Bahah")
        self.assertEqual(city_name({"name": "Abh\u0101", "label_en": "Abha governorate"}), "Abha")
        self.assertEqual(city_name({"name": "Jiddah", "label_en": "Jeddah"}), "Jeddah")

    def test_arabic_match_ignores_article_and_spaces(self):
        self.assertEqual(norm_ar("\u0627\u0644\u0631\u064a\u0627\u0636"), norm_ar("\u0631\u064a\u0627\u0636"))


if __name__ == "__main__":
    unittest.main()
