// Culture advisor: World Heritage properties, the holy mosques and the large development projects.
import { esc } from "../core/util.js";
import { int } from "../core/fmt.js";
import { createTable } from "../core/table.js";
import { section, tiles, segmented } from "../core/view.js";
import { focusPoint } from "../core/frame.js";
import { t } from "../../../i18n.js";

const KIND = {
  unesco: { label: t("World Heritage"), color: "#c9a45c" },
  holy: { label: t("Holy mosque"), color: "#8aa6a0" },
  giga: { label: t("Development project"), color: "#c46a4f" },
};
const kindOf = (site) => (site.rule === "holy_mosque" ? "holy" : site.rule === "giga_project" ? "giga" : "unesco");

export async function mount(ctx) {
  const { app, el, link } = ctx;
  const places = await app.loadData("wonders");
  if (!places) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("No site data is available."))}</p>`;
    return {};
  }
  const all = (places.wonders || []).map((site, index) => ({ ...site, key: site.id || String(index), label: t(site.name), shortLabel: t(site.short || site.name), cat: kindOf(site) }));
  const rules = places.rules || [];
  const count = (c) => all.filter((s) => s.cat === c).length;
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("World Heritage"), value: int(count("unesco")), sub: t("properties in the kingdom") },
    { label: t("Development projects"), value: int(count("giga")), sub: t("plans and works in progress") },
    { label: t("Holy mosques"), value: int(count("holy")), sub: t("Makkah and Madinah") },
  ]));

  const rulesBody = section(el, { title: t("What appears on the map") });
  rulesBody.insertAdjacentHTML("beforeend", rules.map((rule) => `<p class="adv-note">${esc(t(rule.text))}</p>`).join(""));

  const siteBody = section(el, { title: t("Sites") });
  let kind = "all";
  segmented(siteBody, {
    label: t("Show"), value: kind,
    options: [{ value: "all", label: t("All") }, ...Object.entries(KIND).map(([value, item]) => ({ value, label: item.label }))],
    onChange: (value) => { kind = value; drawSites(); },
  });
  const siteTable = createTable(siteBody, {
    caption: t("Mapped sites"), search: t("Search places"), rank: false, maxHeight: 420, rows: [],
    searchText: (r) => `${r.label} ${r.shortLabel}`,
    columns: [
      { key: "name", label: t("Place"), align: "l", width: "minmax(0,1.8fr)", value: (r) => r.label, html: (r) => `<span class="dot" style="background:${KIND[r.cat]?.color || "#aaa"}"></span>${esc(r.shortLabel)}` },
      { key: "kind", label: t("Type"), align: "l", width: "minmax(0,1fr)", value: (r) => KIND[r.cat]?.label, text: (r) => KIND[r.cat]?.label || "" },
      { key: "since", label: t("Since"), value: (r) => r.metrics?.inscribed ?? null, text: (r) => (r.metrics?.inscribed ? String(r.metrics.inscribed) : "-"), hideBelow: 420 },
    ],
    sort: { key: "kind", dir: "asc" },
    onHover: (r) => link.hover(r ? { cells: new Set([r.cell]), dimOthers: true, label: r.label } : null),
    onClick: (r) => focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2))),
  });
  function drawSites() {
    siteTable.setRows(kind === "all" ? all : all.filter((site) => site.cat === kind));
  }
  drawSites();

  return {
    onMapHover(event) {
      if (event.layer === "wonders" && event.item?.data?.id) siteTable.setHot(event.item.data.id);
    },
  };
}
