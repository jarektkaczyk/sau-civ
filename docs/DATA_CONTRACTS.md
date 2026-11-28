# Data contracts

The pipeline (Python) and the browser (`web/js`) agree on these files in `web/data/`. Change a contract here first, then on both sides. All coordinates are map km: Albers equal-area, origin top-left, y down (`pipeline/core/geo.py`, `pipeline/core/region.py`). Per-hex arrays have length `grid.cols * grid.rows`, index `row * cols + col` (pointy-top, odd-r layout, `pipeline/core/hexgrid.py` and `web/js/hex.js`). `null` means "no coverage". A real zero is `0`.

## Pipeline conventions

- Sources (`pipeline/sources/*.py`) are discovered automatically. A source has an `info = SourceInfo(...)`, `fetch()` and `process()`. `process()` returns a dict with optional `vintage` and `_files` (raw files used, relative to `data/raw/<id>/`).
- Builders (`pipeline/build/*.py`) are discovered automatically: `REQUIRES`, `PRODUCES`, `build()`. Interims made by builders start with `_`. A builder may define `check(web_dir)` returning `[(level, message)]`.
- Python is standard library only. Downloads go through `Source.download()`.
- Dates in data are ISO text.
- A lens has `description` (what the colours mean) and optional `note` (a reading caveat). It also has `method` (sources and method). Only `method` may name a source. The Almanac shows `method`.

## world.json

Keys: `version`, `grid` (`radius`, `cols`, `rows`), `width`, `height`, `projection` (`min_x`, `max_y`, `margin`, Albers parameters), per-hex arrays `owner`, `county`, `elev`, `elev_max`, `water`, `relief`, `cover`, and `pct` (shares 0 to 100 for `forest`, `crop`, `pasture`, `grass`, `shrub`, `wetland`, `developed`, `barren`).

- `owner`: -1 water, -2 foreign land, otherwise an index into `states`.
- `county`: index into `counties`, -1 if none.
- `water`: 0 land, 1 open sea, 2 coastal water, 3 lake. `relief`: 0 flat, 1 hills, 2 mountains, 3 peaks.
- `cover` ids: 0 none, 1 broadleaf woodland, 2 juniper woodland, 3 woodland, 4 desert scrub, 5 highland grass, 6 steppe grass, 7 farmland, 8 wetland, 9 built-up, 10 desert sand and rock, 11 snow and ice (unused).
- `states`: `{fips (SA01...), abbr (two letters), name, name_ar}`. `counties`: `{geoid, name, state, region}`.
- `rivers`: wadis and rivers from HydroRIVERS (`rank` 1 to 7 by catchment). `lakes`: inland water bodies of 15 km2 or more.
- `coast`: `{land_cells, water_cells, polys, source, file_date}`. `polys` are OpenStreetMap land polygons near the sea (`rings` as flat map-km lists, `foreign` flag), simplified to 30 m. `land_cells` are coastal land hexes, `water_cells` water hexes within four rings of the kingdom. The browser draws the polygons over those hexes at close zoom (water over land hexes the polygons do not cover, land over water hexes they cover).
- `spits`: kept empty (the coast vectors replace it).

A hex is land when at least four of its seven sample points (centre and six at 0.6 radius) lie on OpenStreetMap land. Its owner is the region of the majority of governorate hits, or foreign.

## cities.json

A list sorted by population, descending. Each city: `id` (Wikidata QID), `name`, `name_ar`, `full` ("Riyadh, Riyadh"), `states` (region abbr), `region` (COD-AB code), `kind: "city"`, `city_view: false`, `capital`, `x`, `y`, `cell`, `population` (census 2022-05-10), `growth` and `growth_years` (2010 to 2022), `pop_series` (census years 1992, 2004, 2010, 2022), `footprint`, `spill` (built-up hexes around the city, `[cell, modelled people]`, from GHSL), `ranks.population`, `position_source`.

## states.json

The 13 regions in `world.json` `states` order: `fips`, `abbr`, `name`, `name_ar`, `capitals`, `population`, `growth`, `growth_years`, `pop_series`, `male`, `female`, `median_age`, `area_km2`, `density`, `share_of_nation`, `cells`, `land`, `ranks.population`.

## nation.json

`vintage`, `year` (2025), `population_date` (2025-07-01), `years`, `nation` (`population`, `growth`, `growth_years`, `pop_series`, `median_age`, `male`, `female`, `census`), `yields: []`, `industries: {}`.

`nation.population`, `male`, `female` and `median_age` are the newest GASTAT estimate (mid-year, the kingdom only); `growth` runs from the census of 2022 to that estimate. `nation.census` holds the census of 2022-05-10 (`population`, `date`, `growth`, `growth_years` [2010, 2022], `median_age`, `male`, `female`): the regions add up to `census.population`, and every comparison with a region or city uses it.

## counties.json

Column-oriented: `vintage`, `fields`, `columns` (`geoid`, `name`, `state`, `population`, `area_km2`, `density`, `cell`), `rows`. One row per governorate outline in `world.json` `counties` order. `population` is null where no census governorate sits in the outline.

## lenses.json

`{vintage, groups, lenses}`. Groups: People, Cities, Climate, Land, Reach, Energy. A lens: `id`, `group`, `name`, optional `short_name`, `icon`, `emoji`, `unit`, `format` (`int`, `float`, `pct`, `years`), `scale` (`log` or `linear`), `domain`, `ramp`, `higher_is`, `source`, `description`, optional `note`, `method`, `values` (per hex, null off Saudi land and where there is no coverage), optional `time`.

Lenses (26): density, pop_growth, region_density, region_growth, median_age, male_share, gov_density, built, built_growth, lights, lights_growth, tmean, tmax, tmin, rain, elevation, peak, farmland, greenery, desert, oil_wells, energy_capacity, energy_solar_wind, road_distance, rail_distance, city_distance. The two energy lenses come from `energy.json` (builder `energy`): the operating capacity of each region, one value per land hex.

`time` on density, built and lights: `{axis: "year", file: "timeline", first, last, shown}`.

## timeline.json

Phase C. `{cells, series: {density, built, lights}}`. A series has `dates`, `labels`, `own` (the date the lens shows), `scale` (stored integer = value times scale), `domain`, `values` (one array per date over `cells`). The extension `web/js/ext/timeline` plays it on the motion clock (year axis).

## infrastructure.json

`roads` (`[cellA, cellB, class, ref]`, class 0 motorway, 1 trunk), `rail` (`[cellA, cellB, tier]`, tier 0 Haramain high-speed line), `ports`, `airports` (OurAirports with scheduled service), `totals.network` (mapped lengths in km), `road_lines` (`cls` 0 motorway or 1 trunk, `pts` flat map km), `rail_lines` (`tier` 0 high-speed, 1 other rail, 2 metro and urban rail), `stations`, `airport_areas` (`outline`, `runways`, `taxiways`, `aprons`, `terminals`, flat map-km lists) and `port_areas` (`rings`). The browser draws the lines at every zoom and the areas at close zoom; when `road_lines` exist the hex-link `roads` and `rail` are not drawn.

## resources.json and wonders.json

`resources.json`: types `oil_field` and `refinery`; items with `cell`, `state`, `ref`. Power plants, and the desalination plants that share their site, are in `energy.json` only. `wonders.json`: UNESCO properties (`kind: "unesco"`), development projects (`rule: "giga_project"`) and the two holy mosques (`rule: "holy_mosque"`), each with a sprite `motif`, `ref` and position.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`, built from the registry and the download manifests.

## energy.json

Written by the builder `energy` (`pipeline/build/energy.py`); the extension `web/js/ext/energy` reads it. Keys: `version` (1), `iso3` ("SAU"), `techs` (solar, wind, hydro, coal, gas, oil, nuclear, biomass, other), `years` (first plant start year to the newest year of any plant or Ember series), `srcs` (plant sources in priority order), `sources` (ids for the Almanac), `vintage` (`ember`, `plants`), `coverage` ("yearly" for Saudi Arabia: Ember has no monthly data), `rules` (Almanac text), `plants`, `national`, `recent`, `units`.

- `plants`: `columns` (x, y, tech, mw, start, end, operating, src, name, cell, tz) and `rows`, largest first. x and y are map km, `tech` indexes `techs`, `mw` is null when unknown, `start` and `end` are years or null, `operating` is 1 or 0, `src` indexes `srcs`, `cell` is the land hex, `tz` is 1 when a unit of the plant comes from the TransitionZero Solar Asset Mapper (CC BY-NC 4.0).
- `national`: Ember yearly series `years`, `capacity_gw`, `share_pct`, `gen_twh` per technology (null where Ember has no value). `recent` is null: Ember has no monthly series for Saudi Arabia.
- `units`: operating capacity per region code (`SA01`...): `mw`, `solar_wind_mw`, `by_tech`.
- A power and desalination plant is one plant: the capacity is the electrical capacity of the station, the water output is not counted.
