// The advisors' data model: "levels" (regions, governorates, cities) of rows with typed fields, plus the links between
// rows and the hex map (row -> highlight, cell -> row). Built once from app.data.
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) -> app.state.highlight, rowAtCell(cell) -> row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, full?, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
//
// Shared keys across levels: population, growth. Regions add area, density, median_age, male_share and the land mix.
import { fin } from "./util.js";
import { frameBox } from "./frame.js";
import { t } from "../../../i18n.js";

const GROUP_NAME = { people: t("People"), cities: t("Cities"), climate: t("Climate"), land: t("Land"), reach: t("Reach"), energy: t("Energy") };

export const LAND_KEYS = ["crop", "forest", "shrub", "pasture", "wetland", "developed", "barren"];
export const LAND_LABEL = {
  crop: t("Farmland"), forest: t("Woodland"), shrub: t("Desert scrub"), pasture: t("Steppe grass"), wetland: t("Wetland"),
  developed: t("Built-up"), barren: t("Bare desert"),
};
const LAND_DESC = Object.fromEntries(LAND_KEYS.map((k) => [k, t("Share of the region's land in this cover.")]));
export const LAND_COLOR = {
  crop: "#7fa844", forest: "#3f7a3a", shrub: "#a89f6a", pasture: "#b4b570", wetland: "#4f9a86", developed: "#9a8f9e", barren: "#d2bd8c",
};

const F = (key, label, format, o = {}) => ({
  key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "",
  lens: o.lens || null, group: o.group || t("Other"), derived: !!o.derived,
});

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyOf = w.raw.county || [];
  const worldCounties = w.raw.counties || [];
  const n = grid.size;
  const stateList = Array.isArray(states) ? states : [];

  // --- cell indexes -----------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyOf[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  const cellTown = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellTown.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellTown.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "";
  // Regions, governorates and cities change between censuses; the kingdom's own change may run to a later estimate.
  const growthYears = (nat.census?.growth_years || nat.growth_years || [2010, 2022]).join("-");
  const stateName = new Map(stateList.map((s) => [s.abbr, s.name]));

  const boxOf = (cells, k = 6) => {
    if (!cells || !cells.length) return null;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const c of cells) {
      const x = grid.cx(c), y = grid.cy(c);
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const R = grid.R * k;
    return { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R };
  };
  const frameCells = (cells, maxScale = 2.4) => {
    const b = boxOf(cells);
    if (b) frameBox(app, b, { pad: 24, maxScale });
    return !!b;
  };

  const popFields = (src) => [
    F("population", t("Population"), "int", { unit: t("people"), source: src, group: t("People"), lens: "density", description: t("Residents at the 2022 census.") }),
    F("growth", t("Change {years}", { years: growthYears }), "signed", { unit: t("population change"), source: "sa_census_places", group: t("People"), description: t("Population change between the 2010 and 2022 censuses.") }),
  ];

  // --- regions ------------------------------------------------------------------------------------------------------
  const stateRows = stateList.map((s, idx) => ({
    key: s.abbr, name: s.name, sub: s.abbr, level: "states", ref: idx,
    v: {
      name: s.name, abbr: s.abbr, population: s.population ?? null, growth: s.growth ?? null, area_km2: s.area_km2 ?? null,
      density: s.density ?? null, median_age: s.median_age ?? null,
      male_share: fin(s.male) && fin(s.female) ? s.male / (s.male + s.female) : null,
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
    },
  }));
  const states_ = makeLevel({
    id: "states", label: t("Regions"), noun: t("region"),
    rows: stateRows,
    fields: [
      F("name", t("Region"), "text", { group: t("Name") }), ...popFields("sa_stats_census"),
      F("density", t("Density"), "float", { unit: t("people / km\u00b2"), source: "sa_stats_census", group: t("People"), lens: "region_density", description: t("Residents per km\u00b2.") }),
      F("area_km2", t("Area"), "km2", { unit: "km\u00b2", source: "sa_admin_governorates", group: t("Land"), description: t("Area of the region.") }),
      F("median_age", t("Median age"), "years", { unit: t("years"), source: "sa_stats_census", group: t("People"), lens: "median_age", description: t("Median age of residents.") }),
      F("male_share", t("Share of men"), "pct", { unit: t("share of residents"), source: "sa_stats_census", group: t("People"), lens: "male_share", description: t("Men as a share of residents.") }),
      ...LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: t("share of land"), source: "sa_geo_worldcover", group: t("Land"), description: LAND_DESC[k] })),
    ],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- governorates -------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties && Array.isArray(counties.columns) && Array.isArray(counties.rows)) {
    const cols = counties.columns;
    const rows = counties.rows.map((r, i) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      return { key: v.geoid, name: v.name, full: `${v.name}, ${stateName.get(v.state) || v.state}`, sub: v.state, level: "counties", ref: i, v };
    });
    const worldIdx = new Map(worldCounties.map((c, k) => [c.geoid, k]));
    for (const row of rows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(rows.map((r) => [r.ref, r]));
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    counties_ = makeLevel({
      id: "counties", label: t("Governorates"), noun: t("governorate"),
      rows,
      fields: [
        F("name", t("Governorate"), "text", { group: t("Name") }), F("state", t("Region"), "text", { group: t("Name") }),
        F("population", t("Population"), "int", { unit: t("people"), source: "sa_census_places", group: t("People"), lens: "gov_density", description: t("Residents at the 2022 census.") }),
        F("area_km2", t("Area"), "km2", { unit: "km\u00b2", source: "sa_admin_governorates", group: t("Land"), description: t("Area of the governorate.") }),
        F("density", t("Density"), "float", { unit: t("people / km\u00b2"), source: "sa_census_places", group: t("People"), lens: "gov_density", description: t("Residents per km\u00b2.") }),
      ],
      highlight: (list) => {
        const cells = new Set();
        for (const r of list) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyOf[cell] >= 0 ? rowByWorld.get(countyOf[cell]) || null : null),
      focus: (row) => {
        if (!frameCells(cellsOfRow(row))) app.selectState(row.v.state, { fly: true });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  // --- cities -------------------------------------------------------------------------------------------------------
  const townRows = cities.map((c) => ({
    key: c.id, name: c.name, full: c.full || c.name, sub: (c.states || []).join("-"), level: "towns", ref: c,
    v: { name: c.name, state: (c.states || []).join("-"), population: c.population ?? null, growth: c.growth ?? null },
  }));
  const townByRef = new Map(townRows.map((r) => [r.ref, r]));
  const townCells = (r) => r.ref.footprint || (r.ref.cell != null ? [r.ref.cell] : []);
  const towns = makeLevel({
    id: "towns", label: t("Cities"), noun: t("city"),
    rows: townRows,
    fields: [F("name", t("City"), "text", { group: t("Name") }), F("state", t("Region"), "text", { group: t("Name") }), ...popFields("sa_census_places")],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of townCells(r)) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellTown.get(cell); return c ? townByRef.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => townCells(row),
  });

  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((x) => [x.id, x]));
  return {
    app, nation, nat, vintage, countyVintage: counties?.vintage || vintage, countiesOffMap: 0,
    levels: { states: states_, metros: null, powiaty: null, counties: counties_, towns },
    stateCells, countyCells, powiatCells: new Map(), cellMetro: new Map(), cellTown, metroByCity: new Map(),
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** Kept for older views: names need no shortening. */
export function shortPowiat(name) {
  return String(name || "");
}
export function shortCounty(name) {
  return String(name || "");
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

/** Optional files add columns on demand; this build has none. Returns the loaded files by name. */
export async function extendData(data, names) {
  const app = data.app;
  return Object.fromEntries(await Promise.all(names.map(async (n) => [n, await Promise.resolve(app.loadData(n)).catch(() => null)])));
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub && !one.full ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
