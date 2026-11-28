"""Parsing of the census pages and the figures built from them."""

import unittest

from pipeline.build.admin import ascii_name, city_name, median_age
from pipeline.build.units import match_outlines, name_key, norm_ar, skeleton
from pipeline.sources.sa_census_places import parse_admin, parse_cities

CITIES = """
<tr itemscope="" itemtype="http://schema.org/AdministrativeArea"><td id="i1" class="rname" data-wd="Q1" data-status="Reg"><a><span itemprop="name">Ar-Riy</span></a> [<span itemprop="name">Riyadh</span>]</td><td class="rabbr">RYD</td><td class="rnative">R</td><td class="rarea">1</td><td class="rpop">1,000</td><td class="rpop">2,000</td><td class="rpop">3,000</td><td class="rpop">4,000</td></tr>
<tr itemscope="" itemtype="http://schema.org/City"><td class="rname" data-wd="Q2"><a><span itemprop="name">Abh</span></a></td><td class="radm">ASI</td><td class="rnative rev">A</td><td class="rpop">...</td><td class="rpop">203,678</td><td class="rpop">236,157</td><td class="rpop">334,290</td></tr>
"""
ADMIN = """
<tbody class="admin1"><tr onclick="javascript:sym('12')"><td class="rname" data-wd="Q10" data-area="100"><span itemprop="name">Al-Bahah</span></td><td class="rstatus">Region</td><td class="rnative">B</td><td class="rpop">339,174</td></tr></tbody>
<tbody class="admin2"><tr onclick="javascript:sym('1205')"><td class="rname" data-wd="Q11" data-area="3726"><span itemprop="name">Al-Aqiq</span></td><td class="rstatus">Governorate</td><td class="rnative">A</td><td class="rpop">37,608</td></tr></tbody>
<tbody class="admin1"><tr onclick="javascript:sym('06')"><td class="rname" data-wd="Q20"><span itemprop="name">'As\u012br</span> [<span itemprop="name">Aseer</span>]</td><td class="rstatus">Region</td><td class="rnative">A</td><td class="rpop">2,024,285</td></tr></tbody>
<tbody class="admin2"><tr onclick="javascript:sym('0616')"><td class="rname" data-wiki="Bareq Governorate" data-wd="Q2884439"><a><span itemprop="name">B\u0101riq</span></a> [<span itemprop="name">\u2190 Al-Maj\u0101ridah</span>]</td><td class="rstatus">Governorate</td><td class="rnative">B</td><td class="rpop">44,880</td></tr>
<tr onclick="javascript:sym('0613')"><td class="rname" id="i0613"><a><span itemprop="name">Al-Amw\u0101h</span></a> [<span itemprop="name">\u2190 Tathl\u012bth</span>]</td><td class="rstatus">Governorate</td><td class="rnative">A</td><td class="rpop">10,969</td></tr></tbody>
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
        self.assertEqual(len(gov), 3)
        self.assertEqual(gov[0]["population"], 37608)
        self.assertEqual(gov[0]["region_qid"], "Q10")
        self.assertEqual(gov[0]["area_km2"], 3726.0)
        self.assertEqual((gov[0]["code"], gov[0]["region_gastat"]), ("1205", "12"))

    def test_a_split_note_is_not_a_name(self):
        # "Bariq [<- Al-Majaridah]": Bariq was split from Al-Majaridah; the note must not rename it.
        bariq = parse_admin(ADMIN)[1]
        self.assertEqual(ascii_name(bariq["name"]), "Bariq")
        self.assertEqual(bariq["name_wiki"], "Bareq Governorate")
        self.assertEqual(bariq["region_gastat"], "06")

    def test_a_governorate_without_wikidata_is_kept(self):
        amwah = parse_admin(ADMIN)[2]
        self.assertIsNone(amwah["qid"])
        self.assertEqual((amwah["code"], amwah["population"]), ("0613", 10969))


class FigureTest(unittest.TestCase):
    def test_median_age_interpolates_inside_the_group(self):
        bands = {"00_04": 100, "05_09": 100, "10_14": 100, "15_19": 100, "100Plus": 0}
        self.assertAlmostEqual(median_age(bands), 10.0, places=6)

    def test_names(self):
        self.assertEqual(ascii_name("Al-B\u0101\u1e25ah"), "Al Bahah")
        self.assertEqual(city_name({"name": "Abh\u0101", "label_en": "Abha governorate"}), "Abha")
        self.assertEqual(city_name({"name": "Jiddah", "label_en": "Jeddah"}), "Jeddah")

    def test_names_by_qid(self):
        # The census counts the town of Rahimah; Wikidata files the item under Ras Tanura.
        self.assertEqual(city_name({"qid": "Q27222", "name": "Ra\u1e25\u012bmah", "label_en": "Ras Tanura"}), "Rahimah")
        self.assertEqual(city_name({"qid": "Q27255", "name": "\u1e6cura\u012bf", "label_en": "Turaifah"}), "Turaif")

    def test_arabic_match_ignores_article_and_spaces(self):
        self.assertEqual(norm_ar("\u0627\u0644\u0631\u064a\u0627\u0636"), norm_ar("\u0631\u064a\u0627\u0636"))


class OutlineMatchTest(unittest.TestCase):
    def test_name_key_drops_article_and_governorate(self):
        self.assertEqual(name_key("Al-Ahsa Governorate"), "ahsa")
        self.assertEqual(name_key("Al Ahsa Governorate"), name_key("Al-'A\u1e25s\u0101'"))

    def test_skeleton_joins_spellings(self):
        self.assertEqual(skeleton(name_key("Ahad Rufaydah")), skeleton(name_key("A\u1e25ad R\u0101fidah")))
        self.assertEqual(skeleton(name_key("Haqil")), skeleton(name_key("\u1e24aql")))

    def test_each_outline_takes_its_own_governorate(self):
        census = [{"name_translit": "Badr", "name_wiki": "Badr Governorate"},
                  {"name_translit": "Badr al-Jan\u016bb", "name_wiki": "Badr Al Janub Governorate"},
                  {"name_translit": "Al-Muwayh", "name_wiki": "Muwayh Governorate"},
                  {"name_translit": "Abh\u0101", "name_wiki": "Abha Governorate"}]
        got = match_outlines(census, ["Badr Al Janub", "Abha", "Badr"])
        self.assertEqual(got, {0: 2, 1: 0, 3: 1})  # Al-Muwayh has no outline: the position rule places it


if __name__ == "__main__":
    unittest.main()
