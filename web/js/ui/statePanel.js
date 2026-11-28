import { css } from "../color.js";
import { esc, int, popShort } from "../format.js";
import { isCapital } from "../world.js";
import { t, num, pct } from "../i18n.js";
import { kvRows, popLine, growthSpan, showPanel } from "./infoPanel.js";

const HERE = ["tmean", "rain", "built", "lights"];

// "Riyadh": the seat of a region.
function capitalsText(capitals) {
  return (capitals || []).map((c) => c.name).filter(Boolean).join(", ");
}

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by fips.
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || t("Region");
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr)).slice(0, 8);
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.full || c.name)}">
            <span class="cr-name">${isCapital(c) ? "\u2605 " : ""}${esc(c.name)}</span>
            <span class="cr-pop">${popShort(c.population)}</span><span class="cr-go" aria-hidden="true">\u203a</span></button>`)
        .join("")}</div>`
    : `<p class="muted">${esc(t("No cities in this region's data."))}</p>`;

  const rows = st.population != null ? [
    st.ranks?.population ? [t("Rank among the regions"), t("#{rank} of {total}", { rank: st.ranks.population, total: count })] : null,
    nation.years?.census ? [t("Counted at the census"), String(nation.years.census)] : null,
    st.share_of_nation != null ? [t("Share of the kingdom"), pct(st.share_of_nation, 1)] : null,
    st.density != null ? [t("People per km2"), num(st.density, 1)] : null,
    st.area_km2 != null ? [t("Area"), t("{n} km2", { n: int(st.area_km2) })] : null,
    st.median_age != null ? [t("Median age"), t("{n} years", { n: num(st.median_age, 1) })] : null,
    st.male != null && st.female != null ? [t("Men among residents"), pct(st.male / (st.male + st.female), 1)] : null,
  ] : [];
  const here = ctx.facts && st.cells ? [] : [];

  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    sub: `${esc(capitalsText(st.capitals) || abbr)}${st.name_ar ? ` \u00b7 <span lang="ar" dir="rtl">${esc(st.name_ar)}</span>` : ""}`,
    headExtra: st.population != null ? popLine(st, growthSpan(st, n)) : "",
    sections: [
      rows.length && { title: t("People"), html: kvRows(rows) },
      { title: t("Biggest cities"), html: cityRows },
    ],
    foot: "",
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
