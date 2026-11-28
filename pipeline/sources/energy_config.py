"""The one country setting of the energy module (sources energy_*, builder build/energy.py, web/js/ext/energy).

Change ENERGY_COUNTRY to port the module to another country map. Nothing else in the module names a country.

  iso3        ISO 3166-1 alpha-3: the Ember "ISO 3 code" and the WRI "country" column
  iso2        ISO 3166-1 alpha-2: the OpenStreetMap country area (area["ISO3166-1"=iso2][admin_level=2])
  ember_name  the Ember "Area" name, used only when a row has no ISO 3 code
  gem_names   the GEM "Country/area" names of the country
  bbox        (south, west, north, east) in degrees: the Overpass query is cut into bands of `band_deg` latitude
"""

ENERGY_COUNTRY = {
    "iso3": "SAU",
    "iso2": "SA",
    "ember_name": "Saudi Arabia",
    "gem_names": ["Saudi Arabia"],
    "bbox": (16.0, 34.0, 32.5, 56.0),
    "band_deg": 2.0,
}

# Saudi Arabia: GEM lists the plants of a power and water complex one by one, OSM and WRI as one or a few records of other
# sizes. An OSM or WRI plant within this many km of an operating GEM plant of the same technology is that GEM plant
# (build/energy.py merge, kind "site"). 0 switches the rule off.
ENERGY_SITE_KM = 5.0

# Records that never join a GEM plant by the site rule: wri:WRI1030721 "YANBU (ARAM)" (82.5 MW gas, 2005) is the Aramco plant of the
# Yanbu refinery; GEM lists no Aramco plant at Yanbu and the nearest GEM plant (Yanbu 3, 4.3 km) belongs to SWCC.
ENERGY_SITE_EXCEPT = {"wri:WRI1030721"}

# Positions of records that lie far from their plant, by record id: (lat, lon). Each was checked against two other sources
# (OSM, WRI, the other GEM units of the site) and the place of the name.
#  gem:L100000408244 "Shoaiba power plant" (3,840 MW) is listed in the desert of the Eastern Province (24.18 N, 49.85 E),
#    where no source has a plant within 79 km; the Shoaiba complex (OSM "Shoaiba Thermal Power Plant", WRI "SHAIBA", the other
#    GEM units) is on the Red Sea coast south of Jeddah.
#  gem:L100000405568 "Waad Al Shamal power station" is listed at Jubail (27.54 N, 49.19 E); OSM, WRI and the GEM solar part of
#    the same project put it at Turaif (31.66 N, 38.86 E).
#  gem:L100000408247 "Shuqaiq Steam Power Plant" is listed at Jazan city (16.91 N, 42.58 E); OSM puts it at Shuqaiq (17.64 N).
#  gem:L100000409077 "Madinah PP2 power plant" has the position of "Makkah 2" (21.47 N, 39.80 E); WRI "MADINAH - 2" is at
#    Madinah (24.53 N, 39.68 E).
#  wri:WRI1030652 "FARAS" is at 27.46 N, 46.86 E; GEM and OSM put Faras power plant at 25.21 N, 49.29 E.
#  gem:L100000407708 "Riyadh PP11" (owner Dhuruma O&M, 1,805 MW) is placed in Riyadh city (24.77 N, 46.66 E). OSM "Riyadh Power
#    Plant 11" (operator Dhuruma O&M, 1,756 MW) and WRI "Riyadh 11" (1,756 MW) agree at 24.79 N, 45.63 E, 108 km west next to
#    PP12 and PP13; press sources (MEED, Saudi Gazette 2013) place PP11 at Dhurma, 80 to 135 km west of Riyadh. One plant.
#  wri:WRI1030699 "RAFHA" (305.6 MW) is at Rafha town (29.62 N); GEM and OSM put the plant 15 km south (29.48 N, 43.54 E).
#  gem:L100000408245 "Sharurah power plant" (213 MW) is at Sharurah town (17.48 N); OSM and WRI agree on 17.33 N, 47.09 E.
ENERGY_POSITION_FIXES = {
    "gem:L100000407708": (24.7868, 45.6284),
    "wri:WRI1030699": (29.4841, 43.5401),
    "gem:L100000408245": (17.3291, 47.0933),
    "gem:L100000408244": (20.6283, 39.5608),
    "gem:L100000405568": (31.6561, 38.8607),
    "gem:L100000408247": (17.6366, 42.1096),
    "gem:L100000409077": (24.53, 39.676),
    "wri:WRI1030652": (25.2098, 49.2851),
}

# Words that name the kind of plant, not the plant, per language. The plant matcher (pipeline/build/energy.py
# name_key) drops them from every name; every language applies to every country, so a port only adds words.
# Words are folded the same way as names (lower case, Latin diacritics removed, l-with-stroke to l), so they may be
# written with or without diacritics. Non-Latin letters are written as \u escapes (the code is ASCII). An entry with
# a space is a phrase ("phong dien", wind power): its words go only together. "ur" is Urdu (Pakistan): bijli ghar,
# power plant, station, solar, wind, hydro (pan bijli), project, energy, farm, thermal, dam.
ENERGY_GENERIC_WORDS = {
    "en": ["power", "plant", "station", "solar", "wind", "farm", "park", "hydropower", "hydroelectric", "hydro", "thermal", "coal", "gas", "fired", "project", "pv", "energy", "the", "of", "and", "complex", "dam", "phase", "generation", "lng", "offshore", "onshore", "nearshore", "intertidal", "floating", "cluster", "center", "centre",
           "iscc", "csp", "pp", "ipp", "iwpp", "iwspp", "iwp", "ccpp", "cc", "swcc", "sec", "cogen", "cogeneration", "co", "gp", "steam", "desalination", "water",
           "combined", "cycle", "independent", "production", "electricity", "for", "city", "central", "al", "unit", "block", "captive"],
    "vi": ["nha", "may", "nhiet", "thuy", "dien", "mat", "troi", "gio", "khi", "dap", "ho", "chua", "cong", "ty", "tnhh", "giai", "doan", "va", "so", "nmd", "nmdg", "nmtd", "nmnd", "dmt", "cum", "phong dien", "trang trai"],
    "pl": ["elektrownia", "elektrowni", "elektrociep\u0142ownia", "farma", "farmy", "wiatrowa", "wiatrowe", "wiatrowych", "fotowoltaiczna", "fotowoltaiczne", "s\u0142oneczna", "wodna", "w\u0119glowa", "gazowa", "j\u0105drowa", "zesp\u00f3\u0142", "blok"],
    "th": ["\u0e42\u0e23\u0e07\u0e44\u0e1f\u0e1f\u0e49\u0e32", "\u0e1e\u0e25\u0e31\u0e07\u0e07\u0e32\u0e19\u0e41\u0e2a\u0e07\u0e2d\u0e32\u0e17\u0e34\u0e15\u0e22\u0e4c", "\u0e1e\u0e25\u0e31\u0e07\u0e07\u0e32\u0e19\u0e25\u0e21", "\u0e40\u0e02\u0e37\u0e48\u0e2d\u0e19", "\u0e42\u0e0b\u0e25\u0e32\u0e23\u0e4c\u0e1f\u0e32\u0e23\u0e4c\u0e21", "\u0e1e\u0e25\u0e31\u0e07\u0e19\u0e49\u0e33", "\u0e1e\u0e25\u0e31\u0e07\u0e07\u0e32\u0e19"],
    "ar": ["\u0645\u062d\u0637\u0629", "\u0643\u0647\u0631\u0628\u0627\u0621", "\u0627\u0644\u0643\u0647\u0631\u0628\u0627\u0621", "\u0644\u0644\u0643\u0647\u0631\u0628\u0627\u0621", "\u062a\u0648\u0644\u064a\u062f", "\u0644\u062a\u0648\u0644\u064a\u062f", "\u0637\u0627\u0642\u0629", "\u0627\u0644\u0637\u0627\u0642\u0629", "\u0644\u0644\u0637\u0627\u0642\u0629", "\u0634\u0645\u0633\u064a\u0629", "\u0627\u0644\u0634\u0645\u0633\u064a\u0629", "\u0627\u0644\u0631\u064a\u0627\u062d", "\u0631\u064a\u0627\u062d", "\u0645\u0632\u0631\u0639\u0629", "\u0627\u0644\u0643\u0647\u0631\u0628\u0627\u0626\u064a\u0629", "\u0643\u0647\u0631\u0628\u0627\u0626\u064a\u0629", "\u0645\u0634\u0631\u0648\u0639",
           "\u062a\u062d\u0644\u064a\u0629", "\u0627\u0644\u0645\u064a\u0627\u0647", "\u0645\u064a\u0627\u0647", "\u0627\u0644\u063a\u0627\u0632\u064a\u0629", "\u0627\u0644\u0628\u062e\u0627\u0631\u064a\u0629", "\u062d\u0631\u0627\u0631\u064a\u0629"],
    "bn": ["\u09ac\u09bf\u09a6\u09cd\u09af\u09c1\u09ce", "\u09ac\u09bf\u09a6\u09cd\u09af\u09c1\u09ce\u0995\u09c7\u09a8\u09cd\u09a6\u09cd\u09b0", "\u0995\u09c7\u09a8\u09cd\u09a6\u09cd\u09b0", "\u09b8\u09cc\u09b0", "\u09aa\u09cd\u09b0\u0995\u09b2\u09cd\u09aa", "\u09aa\u09be\u0993\u09af\u09bc\u09be\u09b0", "\u09aa\u09cd\u09b2\u09cd\u09af\u09be\u09a8\u09cd\u099f"],
    "ur": ["\u0628\u062c\u0644\u06cc", "\u06af\u06be\u0631", "\u067e\u0627\u0648\u0631", "\u067e\u0644\u0627\u0646\u0679", "\u0627\u0633\u0679\u06cc\u0634\u0646", "\u0633\u0679\u06cc\u0634\u0646", "\u0634\u0645\u0633\u06cc", "\u0648\u0646\u0688", "\u067e\u0646", "\u0645\u0646\u0635\u0648\u0628\u06c1", "\u062a\u0648\u0627\u0646\u0627\u0626\u06cc", "\u0641\u0627\u0631\u0645", "\u06c1\u0627\u0626\u06cc\u0688\u0631\u0648", "\u062a\u06be\u0631\u0645\u0644", "\u0688\u06cc\u0645"],
}

# Languages written without spaces between words: their generic words are also cut out of longer words.
ENERGY_GENERIC_CUT = ["th"]
