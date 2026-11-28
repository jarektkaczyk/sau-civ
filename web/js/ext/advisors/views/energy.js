// Energy advisor: oil fields and refineries (resources.json) and the power plants of the energy module (energy.json).
import { esc } from "../core/util.js";
import { fmtValue, mw, int } from "../core/fmt.js";
import { stackedBars } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { glyph } from "../../../ui/icon.js";
import { t } from "../../../i18n.js";
import { TECH_LABEL } from "../../energy/strings.js";
import { COLORS } from "../../energy/index.js";

// Escape a translated template and fill its {placeholders} with HTML.
const tHtml = (text, vars) => esc(text).replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));

const GROUPS = [
  { id: "oilgas", label: t("Oil and refining"), types: ["oil_field", "refinery"] },
];

export function mount(ctx) {
  const { app, el, link } = ctx;
  const res = app.data.resources;
  if (!res) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("No energy and resource data is available."))}</p>`;
    return {};
  }
  const types = res.types || [];
  const typeById = new Map(types.map((ty) => [ty.id, ty]));
  const items = (res.items || []).map((it, idx) => ({ ...it, idx, key: String(idx) }));
  const national = res.summary?.national || {};
  const regions = app.data.states || [];
  const regionIdx = new Map(regions.map((s, i) => [s.abbr, i]));
  const listed = new Set(GROUPS.flatMap((g) => g.types));
  const groups = GROUPS.map((g) => ({ ...g, types: g.types.filter((id) => typeById.has(id)) })).filter((g) => g.types.length);
  const extra = types.filter((ty) => !listed.has(ty.id)).map((ty) => ty.id);
  if (extra.length) groups.push({ id: "other", label: t("Other"), types: extra });
  const filter = { types: new Set(types.map((ty) => ty.id)), region: null };
  ctx.setShowResources(true);

  const oilGasIds = groups.find((g) => g.id === "oilgas")?.types || [];
  const powerTiles = document.createElement("div");
  el.appendChild(powerTiles);
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("Oil and refining"), value: int(oilGasIds.reduce((sum, id) => sum + (national[id]?.count || 0), 0)), sub: t("mapped sites") },
  ]));
  const regionBody = section(el, { title: t("Power capacity by region") });
  let placeBars = null;
  // The power plants come from energy.json (the energy module): the figures below fill in when it has loaded.
  app.loadData("energy").then((doc) => {
    if (!doc) return;
    const units = doc.units || {};
    const gw = (key) => Object.values(units).reduce((sum, u) => sum + (u[key] || 0), 0) / 1000;
    const n = doc.plants.rows.filter((r) => r[6] && r[3]).length;
    powerTiles.innerHTML = tiles([
      { label: t("Power capacity"), value: `${fmtValue("float", gw("mw"))} GW`, sub: t.plural(n, { one: "{n} plant", other: "{n} plants" }) },
      { label: t("Solar and wind"), value: `${fmtValue("float", gw("solar_wind_mw"))} GW`, sub: t("operating") },
    ]);
    const techs = doc.techs.filter((tech) => Object.values(units).some((u) => u.by_tech?.[tech]));
    const rows = regions.map((s, idx) => {
      const by = units[s.fips]?.by_tech || {};
      const parts = Object.fromEntries(techs.map((tech) => [tech, by[tech] || 0]));
      const total = Object.values(parts).reduce((sum, v) => sum + v, 0);
      return { key: s.abbr, label: s.name, idx, parts, total, text: mw(total) };
    }).filter((r) => r.total > 0).sort((a, b) => b.total - a.total);
    placeBars = stackedBars(regionBody, {
      rows, keys: techs.map((tech) => ({ key: tech, label: TECH_LABEL[tech] || tech, color: COLORS[tech] })), fmt: mw,
      ariaLabel: t("Power capacity by region"),
      onHover: (x) => link.hover(x ? { states: new Set([x.row.idx]), dimOthers: true, label: x.row.label } : null),
      onClick: (x) => setRegion(filter.region === x.row.key ? null : x.row.key, true),
    });
    placeBars.setSelected(filter.region);
  });

  const filterBody = section(el, { title: t("Filter the map") });
  const typeChips = chips(filterBody, {
    label: t("Types"),
    items: groups.flatMap((g) => g.types.map((id) => {
      const ty = typeById.get(id);
      return { key: id, label: t(ty.name), color: ty.color, icon: glyph(ty, 13), count: national[id]?.count ?? null };
    })),
    onChange: (on) => { filter.types = on; apply(); },
  });
  const quick = document.createElement("div");
  quick.className = "adv-row";
  quick.innerHTML = `${groups.map((g) => `<button type="button" class="adv-mini" data-group="${g.id}">${esc(g.label)}</button>`).join("")}<button type="button" class="adv-mini" data-group="all">${esc(t("All"))}</button>`;
  filterBody.appendChild(quick);
  quick.addEventListener("click", (event) => {
    const id = event.target.closest("[data-group]")?.dataset.group;
    if (!id) return;
    filter.types = id === "all" ? new Set(types.map((ty) => ty.id)) : new Set(groups.find((g) => g.id === id)?.types || []);
    typeChips.set(filter.types);
    apply();
  });
  const activePlace = document.createElement("div");
  activePlace.className = "adv-row adv-filterbar";
  filterBody.appendChild(activePlace);
  activePlace.addEventListener("click", (event) => { if (event.target.closest("[data-clear-place]")) setRegion(null); });

  const sitesBody = section(el, { title: t("Oil fields and refineries") });
  const siteTable = createTable(sitesBody, {
    caption: t("Oil fields and refineries"), search: t("Search sites and operators"), rank: true, maxHeight: 320,
    searchText: (r) => `${r.name} ${r.operator || ""} ${typeName(r.type)}`,
    rows: [],
    columns: [
      { key: "name", label: t("Site"), align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `<span class="ic">${glyph(typeById.get(r.type), 13)}</span>${esc(r.name)}` },
      { key: "type", label: t("Type"), align: "l", width: "minmax(0,1fr)", value: (r) => typeName(r.type), text: (r) => typeName(r.type) || r.type },
      { key: "place", label: t("Reg."), align: "l", width: "44px", value: (r) => r.state, text: (r) => r.state || "-" },
      { key: "status", label: t("Status"), align: "l", value: (r) => r.status, text: (r) => statusText(r.status), hideBelow: 420 },
    ],
    sort: { key: "name", dir: "asc" },
    onHover: (r) => link.hover(r ? { resources: new Set([r.idx]), dimOthers: true, label: r.name } : null),
    onClick: (r) => focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2))),
  });
  function typeName(id) {
    const name = typeById.get(id)?.name;
    return name ? t(name) : "";
  }
  function visible() {
    return items.filter((it) => filter.types.has(it.type) && (!filter.region || it.state === filter.region));
  }

  function setRegion(abbr, fly = false) {
    filter.region = abbr;
    placeBars?.setSelected(abbr);
    apply();
    const idx = abbr ? regionIdx.get(abbr) : null;
    if (fly && idx != null) {
      const bounds = app.highlightBounds({ states: new Set([idx]) });
      if (bounds) frameBox(app, bounds, { pad: 30, maxScale: 2.6 });
    }
  }

  function apply() {
    const all = filter.types.size === types.length;
    ctx.setResourceFilter(all ? null : { types: new Set(filter.types) });
    const shown = visible();
    siteTable.setRows(shown);
    const idx = filter.region ? regionIdx.get(filter.region) : null;
    link.base({ dimOthers: true, states: idx != null ? new Set([idx]) : undefined });
    activePlace.innerHTML = idx != null ? `<span class="adv-fchip">${tHtml(t("Region: {name}"), { name: `<b>${esc(regions[idx]?.name || filter.region)}</b>` })} &middot; ${esc(t.plural(shown.length, { one: "{n} site", other: "{n} sites" }))}<button type="button" data-clear-place aria-label="${esc(t("Clear the region filter"))}">x</button></span>` : "";
  }
  apply();

  return {
    onMapHover(h) {
      if (!h.resource) return;
      const idx = res.items.indexOf(h.resource);
      if (idx >= 0) siteTable.setHot(String(idx));
    },
    onEscape() {
      if (!filter.region) return false;
      setRegion(null);
      return true;
    },
  };
}

function statusText(status) {
  return { operating: t("Operating"), under_construction: t("Under construction"), planned: t("Planned"), closing: t("Closing"), closed: t("Closed"), historic: t("Historic") }[status] || status || "-";
}
