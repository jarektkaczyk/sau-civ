import { css } from "../color.js";
import { esc, int } from "../format.js";
import { t, date } from "../i18n.js";
import { isCapital } from "../world.js";
import { kvRows, popLine, growthSpan, showPanel, hidePanel } from "./infoPanel.js";

const HERE = ["density", "built", "lights", "elevation", "tmean", "rain"];
const CENSUS_DATE = { "1992": "1992-09-27", "2004": "2004-09-15", "2010": "2010-04-28", "2022": "2022-05-10" };

/**
 * ctx: {w, nation, cities, facts(cell, lensIds), onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The city's region as a link to its panel.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => (i >= 0 && ctx.onState
      ? `<button class="chip" data-state="${i}" title="${esc(t("Open {name}", { name: w.raw.states[i].name }))}">${esc(abbr)}</button>`
      : `<span class="chip">${esc(abbr)}</span>`))
    .join("");

  const growth = growthSpan(city, n);
  const total = (ctx.cities || []).length;
  const series = Object.entries(city.pop_series || {}).sort().reverse()
    .map(([y, v]) => [t("Census {date}", { date: date(CENSUS_DATE[y] || y) }), int(v)]);
  const people = [city.ranks?.population && total ? [t("Rank among the cities"), t("#{rank} of {total}", { rank: city.ranks.population, total })] : null, ...series];
  const here = ctx.facts ? ctx.facts(city.cell, HERE) : [];

  showPanel({
    kind: "city",
    stripe: col,
    title: city.name,
    kindLabel: t("City"),
    titleHtml: `${isCapital(city) ? `<span class="cap" title="${esc(t("Capital of Saudi Arabia"))}">\u2605</span> ` : ""}${esc(city.name)}`,
    sub: `${esc(city.full || "")}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: popLine(city, growth),
    sections: [
      { title: t("People"), html: kvRows(people) },
      here.length && { title: t("Around the city"), html: kvRows(here) },
    ],
    foot: "",
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;
