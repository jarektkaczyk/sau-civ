// People advisor: population, growth since the 2010 census, density by governorate and the biggest cities.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { pct, int, signedPct, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram } from "../core/charts.js";
import { section, tiles, segmented, mapPicker, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { t, date } from "../../../i18n.js";

// Bold the count in an escaped plural text ("<b>12</b> governorates").
const boldN = (text, n) => esc(text).replace(esc(int(n)), `<b>${esc(int(n))}</b>`);
// A count of people in short form; a scale word (K, M) takes the plural of a large number.
const people = (v) => t.plural(Math.abs(v) >= 1e4 ? 1e6 : Math.round(v), { one: "{v} person", other: "{v} people" }, { v: count3(v) });

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, counties, towns } = data.levels;
  const yrs = (n.growth_years || []).join("-");

  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("Residents"), value: count3(n.population), sub: app.data.nation?.population_date ? date(app.data.nation.population_date) : "" },
    { label: t("Change {years}", { years: yrs }), value: signedPct(n.growth, 1), sub: "" },
    { label: t("Cities"), value: int(towns.rows.length), sub: counties ? t.plural(counties.rows.length, { one: "{n} governorate", other: "{n} governorates" }) : "" },
  ]));

  // --- the map ----------------------------------------------------------------------------------------------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const hasLens = (id) => !!app.lensById?.get(id);
  const lensOpt = (value, label, id) => ({ value, label, lens: () => id });
  const picker = mapPicker(ctx, mapRow, {
    value: "region_growth",
    options: [
      ...[["region_growth", t("Growth")], ["density", t("Density")], ["gov_density", t("Governorates")], ["median_age", t("Age")], ["male_share", t("Men")]]
        .filter(([id]) => hasLens(id)).map(([id, label]) => lensOpt(id, label, id)),
      { value: "terrain", label: t("Terrain"), lens: () => null },
    ],
  });

  // --- growth -----------------------------------------------------------------------------------------------------
  let gLevel = "states";
  const gBody = section(el, { title: t("Who is growing, who is shrinking"), note: esc(t("Population change between the censuses of 2010 and 2022.")) });
  const gHost = document.createElement("div");
  segmented(gBody, {
    label: t("Areas"), value: gLevel,
    options: [{ value: "states", label: t("Regions") }, { value: "towns", label: t("Cities") }],
    onChange: (v) => { gLevel = v; drawGrowth(); },
  });
  gBody.appendChild(gHost);
  function drawGrowth() {
    gHost.innerHTML = "";
    const lv = data.levels[gLevel];
    const k = gLevel === "states" ? 5 : 8;
    const min = gLevel === "towns" ? 100000 : 0;
    const fast = topBy(lv.rows, (r) => r.v.growth, { n: k, min });
    const slow = topBy(lv.rows, (r) => r.v.growth, { n: k, min, asc: true });
    const max = Math.max(...[...fast, ...slow].map((x) => Math.abs(x.v)), 0.01);
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: gLevel === "states" ? "" : x.r.sub, value: x.v, text: signedPct(x.v), tone: x.v >= 0 ? "good" : "bad", row: x.r }));
    const opts = {
      diverging: true, max,
      onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null),
      onClick: (r) => lv.focus(r.row),
    };
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(fast.every((x) => x.v > 0) ? t("Fastest growing") : t("Least shrinking"))}</h4>`);
    barList(gHost, { ...opts, rows: mk(fast), ariaLabel: t("Fastest growing") });
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(slow.every((x) => x.v < 0) ? t("Fastest shrinking") : t("Slowest growing"))}</h4>`);
    barList(gHost, { ...opts, rows: mk(slow), ariaLabel: t("Fastest shrinking") });
  }
  drawGrowth();

  // --- the biggest cities -----------------------------------------------------------------------------------------
  const cBody = section(el, { title: t("The biggest cities"), note: esc(t("Residents at the 2022 census. Hover a bar to outline the city.")) });
  const big = topBy(towns.rows, (r) => r.v.population, { n: 10 });
  barList(cBody, {
    rank: true, ariaLabel: t("The biggest cities"),
    rows: big.map((x) => ({ key: x.r.key, label: x.r.name, sub: x.r.sub, value: x.v, text: count3(x.v), row: x.r })),
    onHover: (r) => link.hover(r ? rowsHighlight(towns, [r.row]) : null),
    onClick: (r) => towns.focus(r.row),
  });

  if (!counties) {
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["sa_stats_estimates", "sa_stats_census", "sa_census_places"], []));
    return {};
  }

  // --- density ----------------------------------------------------------------------------------------------------
  const halfDense = (() => {
    const s = counties.rows.filter((r) => fin(r.v.density) && fin(r.v.population)).sort((a, b) => a.v.density - b.v.density);
    const tot = s.reduce((a, r) => a + r.v.population, 0);
    let acc = 0;
    for (const r of s) { acc += r.v.population; if (acc >= tot / 2) return r.v.density; }
    return null;
  })();
  const dBody = section(el, {
    title: t("How crowded"),
    note: esc(fin(halfDense)
      ? t("Governorates by residents per km\u00b2 (log scale). Switch to People to weight each governorate by its population: half of the people live in governorates of more than {density} people per km\u00b2.", { density: fmtShort("float", halfDense) })
      : t("Governorates by residents per km\u00b2 (log scale). Switch to People to weight each governorate by its population.")),
  });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let weighted = false, pinnedBin = null;
  segmented(dCtl, { label: t("Count"), value: "governorates", options: [{ value: "governorates", label: t("Governorates") }, { value: "people", label: t("People") }], onChange: (v) => { weighted = v === "people"; drawHist(); } });
  const histHost = document.createElement("div");
  dBody.appendChild(histHost);
  const binInfo = document.createElement("div");
  binInfo.className = "adv-brushinfo";
  dBody.appendChild(binInfo);
  let hist = null;
  const cByKey = counties.byKey;
  // The kingdom's census density: the regions add up to the census total and cover the whole map (the governorates
  // miss Dammam, which has no outline).
  const regionArea = states.rows.reduce((a, r) => a + (fin(r.v.area_km2) ? r.v.area_km2 : 0), 0);
  const kingdomDensity = regionArea > 0 ? (n.census?.population ?? states.rows.reduce((a, r) => a + (r.v.population || 0), 0)) / regionArea : null;
  function drawHist() {
    histHost.innerHTML = "";
    const vals = counties.rows.filter((r) => fin(r.v.density)).map((r) => ({ key: r.key, v: r.v.density, w: r.v.population }));
    hist = histogram(histHost, {
      values: vals, log: true, bins: 30, domain: [0.3, 3000], weighted, height: 130,
      fmt: (v) => fmtShort("float", v), countText: (c) => t.plural(c, { one: "{n} governorate", other: "{n} governorates" }), weightFmt: (w) => people(w),
      label: t("Histogram of governorate population density"),
      colorOf: (_, tt) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(tt),
      markers: fin(kingdomDensity) ? [{ v: kingdomDensity, label: t("Kingdom") }] : [],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => cByKey.get(k)), { dim: true }) : null),
      onClick: (bin) => {
        pinnedBin = pinnedBin === bin.i ? null : bin.i;
        const rows = pinnedBin != null ? bin.keys.map((k) => cByKey.get(k)) : [];
        link.base(rows.length ? rowsHighlight(counties, rows, { dim: true }) : null, { frame: rows.length > 1 });
        binInfo.innerHTML = rows.length ? boldN(t.plural(rows.length, { one: "{n} governorate", other: "{n} governorates" }), rows.length) : "";
      },
    });
  }
  drawHist();

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["sa_stats_estimates", "sa_stats_census", "sa_census_places", "sa_ghsl_pop"], []));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      hist?.setHot(r && fin(r.v.density) ? hist.binOf(r.v.density)?.i ?? null : null);
    },
    onEscape() {
      if (pinnedBin != null) { pinnedBin = null; link.base(null); binInfo.innerHTML = ""; return true; }
      return false;
    },
  };
}
