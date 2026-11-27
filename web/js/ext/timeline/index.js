// Years for the density, built-up and night-light lenses on the shared motion clock (app.motion, year axis). Picking one
// of those lenses plays its years from the first to the last in the clock bar (play, pause, speed, scrubber). The URL
// keeps the clock value (#t=2015); an old link with #year=2015 still opens that year.
//
// Data: timeline.json (pipeline/build/timeline.py), loaded when one of the lenses is first opened. It holds, per lens,
// per-date integer arrays for the Saudi land cells; they are decoded once into full per-cell arrays, so a new year only
// swaps the lens's `values` for a ready array (no allocation per step) and asks main to recolour the map.
//
// Without the motion engine (it failed to load) the legend keeps its own row: a play button and a year slider.
import { t, date } from "../../i18n.js";
import { drawLegendHist } from "./legend.js";

const LENSES = new Set(["density", "built", "lights"]);
const FIRST = { density: 0, built: 0, lights: 0 };
const STEP_MS = 750;
const SPEED = { density: 1, built: 1.5, lights: 1 }; // years per second on the clock at 1x

const CSS = `
.tl-row { display: flex; align-items: center; gap: 8px; margin: 6px 0 2px; }
.tl-row .tl-play { flex: none; width: 26px; height: 26px; border-radius: 50%; border: 1px solid var(--line);
  background: rgba(201,164,92,.14); color: var(--gold-bright); font-size: 11px; line-height: 1; cursor: pointer; padding: 0; }
.tl-row .tl-play:hover { background: rgba(201,164,92,.28); }
.tl-row input[type=range] { flex: 1; min-width: 0; accent-color: #c9a45c; height: 22px; margin: 0; }
.tl-row .tl-year { flex: none; min-width: 66px; text-align: right; font-family: var(--serif); color: var(--gold-bright);
  font-size: 16px; font-variant-numeric: tabular-nums; }
`;

function addCss() {
  if (document.getElementById("tl-css")) return;
  const st = document.createElement("style");
  st.id = "tl-css";
  st.textContent = CSS;
  document.head.appendChild(st);
}

function decode(doc, size) {
  const out = {};
  for (const key of LENSES) {
    const ser = doc.series?.[key];
    const k = ser?.scale || 1;
    out[key] = (ser?.values || []).map((arr) => {
      const full = new Array(size).fill(null);
      doc.cells.forEach((cell, j) => {
        const v = arr[j];
        full[cell] = v == null ? null : v / k;
      });
      return full;
    });
  }
  return out;
}

export function install(app) {
  const motion = app.motion || null;
  if (!motion) addCss();
  const legend = document.getElementById("legend");
  const size = app.w.grid.size;
  let doc = null, arrays = null, loading = null;
  let lens = null; // the population lens shown, or null
  const original = new Map(); // lens id -> its own values (the newest year)
  let idx = null; // date index shown, or null = the lens's own date
  let pendingYear = null; // year from the URL before the data arrived
  let wantYear = null; // clock year to seek to once the population layer has the clock
  let timer = 0;
  let row = null;

  const series = () => (doc && lens ? doc.series?.[lens.id] || null : null);
  const ownIndex = (l) => (doc ? (doc.series?.[l.id]?.dates || []).indexOf(doc.series?.[l.id]?.own) : -1);
  const shownIndex = () => (idx == null && lens ? ownIndex(lens) : idx);
  const yearKey = (k) => series().dates[k].slice(0, 4);
  // The clock's year axis: the year of each date of the lens's series.
  const yearOf = (k) => +series().dates[k].slice(0, 4);
  const firstYear = () => (series() ? yearOf(FIRST[lens.id] ?? 0) : 2000);
  const lastYear = () => (series() ? yearOf(series().dates.length - 1) : 2020);
  const indexOfYear = (y) => {
    if (!series()) return -1;
    const k = series().dates.findIndex((d) => +d.slice(0, 4) === Math.floor(y));
    return k < 0 ? -1 : Math.max(FIRST[lens?.id] ?? 0, k);
  };

  function ensure() {
    if (doc || loading) return loading;
    loading = app.loadData("timeline").then((d) => {
      if (!d || !d.series) return;
      doc = d;
      arrays = decode(d, size);
      if (pendingYear != null) setYear(pendingYear, { fromUrl: true });
      render();
    }, (err) => console.warn("timeline: timeline.json failed to load", err));
    return loading;
  }

  // Recolour the map for date index k (null = the lens's own values).
  function apply() {
    if (!lens || !arrays) return;
    if (!original.has(lens.id)) original.set(lens.id, lens.values);
    const own = ownIndex(lens);
    lens.values = idx == null || idx === own ? original.get(lens.id) : arrays[lens.id][idx];
    app.setBand(app.state.band);
    app.invalidate();
    drawLegendHist(app, lens);
    update();
  }

  function restore(l) {
    if (l && original.has(l.id)) l.values = original.get(l.id);
  }

  function setYear(y, { fromUrl = false } = {}) {
    if (!doc) { pendingYear = y; return; }
    pendingYear = null;
    if (motion) {
      // The clock owns the year: a URL year becomes a seek once the population layer has the clock.
      if (y != null) wantYear = Math.min(lastYear(), Math.max(firstYear(), +y));
      app.requestDraw();
      return;
    }
    if (y == null) { idx = null; apply(); return; }
    const first = FIRST[lens?.id] ?? 0;
    const k = series().dates.findIndex((d) => d.slice(0, 4) === String(y));
    if (k < 0) return;
    idx = Math.max(first, k);
    apply();
    if (!fromUrl) app.hash.update();
  }

  // --- the motion clock ----------------------------------------------------------------------------------------
  if (motion) {
    motion.register({
      id: "population",
      name: t("Years of density, buildings and night lights"),
      data: "timeline",
      axis: "year",
      get range() { return [firstYear(), lastYear()]; },
      get start() { return motion.reducedMotion ? lastYear() : firstYear(); },
      step: 1,
      get speed() { return SPEED[lens?.id] || 1; },
      loop: false,
      label: (y) => {
        const k = indexOfYear(y);
        return k < 0 ? String(Math.floor(y)) : date(series().labels[k]);
      },
      active: () => !!lens,
      load: () => ensure(),
      draw(ctx, vp, y) {
        if (wantYear != null && motion.clock.layer === "population") {
          const w = wantYear;
          wantYear = null;
          motion.clock.seek(w);
          return 0;
        }
        const k = indexOfYear(y);
        if (k < 0 || k === shownIndex()) return 0;
        idx = k;
        apply();
        return 0;
      },
    });
  }

  // --- the legend row (only without the motion engine) ---------------------------------------------------------
  function stop() {
    clearTimeout(timer);
    timer = 0;
    update();
  }
  function play() {
    if (motion) { motion.clock.play(); return; }
    if (!doc || !lens) return;
    const first = FIRST[lens.id] ?? 0, last = series().dates.length - 1;
    if (shownIndex() >= last) { idx = first; apply(); }
    const tick = () => {
      const k = shownIndex();
      if (k >= last) { stop(); app.hash.update(); return; }
      idx = k + 1;
      apply();
      timer = setTimeout(tick, STEP_MS);
    };
    timer = setTimeout(tick, STEP_MS / 2);
    update();
  }

  function update() {
    if (!row || !doc || !lens) return;
    const k = shownIndex();
    row.querySelector("input").value = String(k);
    row.querySelector(".tl-year").textContent = date(series().labels[k]);
    const btn = row.querySelector(".tl-play");
    btn.textContent = timer ? "\u275a\u275a" : "\u25b6";
    btn.setAttribute("aria-label", timer ? t("Pause") : t("Play the years"));
  }

  function render() {
    if (!legend) return;
    if (motion || !lens || !doc || legend.hidden) { row?.remove(); return; }
    if (!row) {
      row = document.createElement("div");
      row.className = "tl-row";
      row.innerHTML = `<button class="tl-play" type="button" aria-label="${t("Play the years")}">\u25b6</button>
        <input type="range" step="1" aria-label="${t("Year")}">
        <span class="tl-year" aria-live="polite"></span>`;
      row.querySelector(".tl-play").onclick = () => (timer ? stop() : play());
      row.querySelector("input").oninput = (e) => {
        const k = +e.target.value; // read before stop(): it redraws the row and resets the slider to the shown year
        stop();
        idx = k;
        apply();
        app.hash.update();
      };
    }
    const input = row.querySelector("input");
    input.min = String(FIRST[lens.id] ?? 0);
    input.max = String(series().dates.length - 1);
    if (!legend.contains(row)) {
      const anchor = legend.querySelector(".ticks");
      if (anchor) anchor.after(row); else legend.appendChild(row);
      if (idx != null) drawLegendHist(app, lens);
    }
    update();
  }

  // The lens dock rebuilds the legend's HTML (lens change, details toggle): put the row back, and redraw the
  // histogram of the year shown (the dock draws the lens's own year).
  if (legend) new MutationObserver(() => {
    if (!lens || !doc) return;
    if (row && !motion && !legend.contains(row)) render();
    if (idx != null && idx !== ownIndex(lens)) drawLegendHist(app, lens);
  }).observe(legend, { childList: true });

  app.on("lens", (l) => {
    const was = lens;
    if (lens && lens !== l) { stop(); restore(lens); }
    const keep = lens && l && LENSES.has(l.id) ? idx : null; // keep the year when switching between the two
    lens = l && LENSES.has(l.id) ? l : null;
    idx = null;
    if (!lens) { row?.remove(); app.hash.update(); return; }
    // A fresh pick plays from the first year (the year axis is shared with other layers); a switch between the
    // two population lenses keeps the year on the clock.
    if (motion && !was) wantYear = motion.reducedMotion ? (doc ? lastYear() : 2020) : (doc ? firstYear() : null);
    ensure()?.then(() => {
      if (keep != null && lens) {
        if (motion) { idx = Math.max(FIRST[lens.id] ?? 0, keep); apply(); } else setYear(yearKey(keep));
      }
      render();
    });
    render();
  });

  app.hash.register("year", {
    // With the motion clock the year lives in #t=; #year= is only read, for old links.
    get: () => (!motion && lens && doc && idx != null && idx !== ownIndex(lens) ? yearKey(idx) : null),
    set: (v) => {
      const y = v == null ? null : parseInt(v, 10);
      if (y == null || !Number.isFinite(y)) { if (lens && !motion) setYear(null); else pendingYear = null; return; }
      if (!lens) { pendingYear = y; return; }
      setYear(y, { fromUrl: true });
    },
  });

  // A link opened with a population lens already on (the lens was set before this extension installed).
  const cur = app.state.lens;
  if (cur && LENSES.has(cur.id)) {
    lens = cur;
    ensure();
  }
  app.timeline = { setYear, play, stop, get doc() { return doc; }, get index() { return shownIndex(); } };
}
