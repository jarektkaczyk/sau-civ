# sau-civ: Saudi Arabia, the Civ way

**Live map:** [softonsofa.com/sau-civ](https://softonsofa.com/sau-civ/)

![Saudi Arabia, the Civ way: painted terrain, the Red Sea and Gulf coasts, roads, railways and city banners](docs/images/hero.jpg)

A visualizer (not a game) that draws the **real** Saudi Arabia, the Civ way. Hex terrain comes from elevation and land-cover data. City banners carry the 2022 census population. Roads, railways, ports, airports, power plants, oil wells and heritage sites sit on the tiles. Every number traces back to a public source in the in-app **Almanac**.

## What is on the map

- **The map.** 5,150 land hexes: the Red Sea and Gulf coasts with their islands, the Hejaz and Asir mountains, the Rub al Khali (Empty Quarter), wadis, farmland and the cities.
- **Cities.** 109 census cities in 13 regions and 147 governorates, with the Riyadh Metro and the King Fahd Causeway.
- **Lenses.** 24 lenses in six groups: people (density, growth, median age), cities (built-up land, night lights), climate (temperature, rainfall), land (elevation, farmland, desert), energy (oil wells) and reach (distance to roads, rail and cities).
- **Layers.** Roads, railways, ports and airports, and sites (8 UNESCO properties, 10 development projects, 2 holy mosques shown quietly), plus 55 resource items such as power plants and oil and gas fields.
- **Animations.** Time-lapses of population (2000 to 2020), built-up land (1975 to 2020) and night lights (2014 to 2024).
- **Advisors.** Energy, People, Land, Commerce, Culture and an Explorer that turns any column into a table and a chart linked to the map.

## Quick start

You need [uv](https://docs.astral.sh/uv/) (Python 3.11+). Nothing else.

```bash
uv run python -m pipeline serve --port 5976        # http://127.0.0.1:5976
```

The built data (`web/data/`) is included. `web/` is a static site: plain ES modules and Canvas 2D, no framework, no build step.

To rebuild the data from the publishers:

```bash
uv run python -m pipeline fetch                    # download (cached in data/raw/)
uv run python -m pipeline process
uv run python -m pipeline build --force
uv run python -m pipeline check
uv run python -m unittest discover -s tests
```

The pipeline is standard-library Python. Sources live in `pipeline/sources/`, builders in `pipeline/build/`, and the shape of every data file in `docs/DATA_CONTRACTS.md`.

## Data sources

20 public sources, none needing an API key. The Almanac (Sources page) and `web/data/sources.json` give each one's publisher, licence, vintage and files. Main publishers:

| Publisher | Used for |
|---|---|
| GASTAT (census 1992 to 2022), via OCHA and citypopulation.de | Region, governorate and city population |
| OpenStreetMap contributors (HOT, OpenStreetMap France, FOSSGIS) | Coast, roads, railways, ports, airports, Riyadh Metro, oil wells |
| European Commission JRC (GHSL) | Built-up land, gridded population |
| ESA WorldCover, NOAA ETOPO 2022, HydroSHEDS, Natural Earth | Land cover, relief, wadis, neighbours |
| NASA POWER | Temperature and rainfall |
| WRI Global Power Plant Database, UNESCO, Wikipedia coordinates | Power plants, heritage and development sites |

## Reading the map honestly

- **Positions are schematic.** Each hex shows the place it covers.
- **Missing data stays missing.** It is null, never 0.
- **Selections are rules.** Sites and resources are picked by rules published in the data files and shown in the app.

## Licence and credits

A fork of pol-civ by Jarek Tkaczyk (https://softonsofa.com/pol-civ/), itself a fork of usaciv by Andrej Karpathy (MIT).

The code is MIT-licensed (see [LICENSE](LICENSE)). The licence covers the code only. The data belong to their publishers and are used under their terms: OpenStreetMap data (c) OpenStreetMap contributors under the ODbL, so the derived coast, road and rail data in `web/data/` stay under the ODbL; geoBoundaries governorate outlines are CC BY-SA 2.0; ESA WorldCover, GHSL, WRI and the night-lights series are CC BY 4.0; OCHA data are CC BY-IGO.
