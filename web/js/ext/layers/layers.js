// Static map layers for the map art, as factories over a model (model.js) and a switch state, so the app
// (index.js) and the art gallery (web/dev/gallery.js) draw exactly the same thing.
//
//   makeLayers(model, on, {tips}) -> [layer, ...]   on = {roads, rail, hubs, military, wonders, trade} (booleans, read live)
//
// z slots (render/map.js Z): roads 55 and rail 56 (above rivers and borders, under city tiles), protected land 57 and
// restricted ground 58 (hatching on hexes), ports & airports 65, forts 66, wonders 67 (above city tiles, under the fog),
// name plates 68 (forts and wonders laid out together, clear of city banners and City View district plaques), trade
// routes 85 (above resources, under voivodeship names). Everything is drawn into the cached static map; nothing animates.
import { drawRoads, drawRail, drawPort, drawAirport, drawTradeRoutes, hitRoute, OVERVIEW_MIN_RPX, OVERVIEW_ROUTES } from "../../render/art/improvements.js";
import { drawFort, drawRestricted, drawProtected, drawWonder, drawPlaque } from "../../render/art/sites.js";
import { visibleSites, siteSize, hitSites } from "./model.js";
import { t } from "../../i18n.js";

const inVp = (it, vp, padKm) => it.x > vp.x0 - padKm && it.x < vp.x1 + padKm && it.y > vp.y0 - padKm && it.y < vp.y1 + padKm;

/** Draw a list of sites with their painter (world transform, sizes from css px). */
function drawSites(ctx, vp, o, list, paint) {
  const s = vp.s;
  const pad = 90 / s;
  for (const it of list) {
    if (!inVp(it, vp, pad)) continue;
    const size = siteSize(it, o.Rpx) / s;
    if (it.dim) ctx.globalAlpha = 0.5;
    paint(it, size);
    ctx.globalAlpha = 1;
  }
}

export function makeLayers(model, on, { tips = {}, app = null } = {}) {
  const m = model;
  const moved = (_it, html) => html;
  const ver = () => `v${m.version}`;
  const grid = () => m.w.grid;
  // While a lens colours the map, roads and rail fade so the data stays readable.
  const lensAlpha = (o) => (o.lens ? 0.55 : 1);

  const roads = {
    id: "roads", z: 55, minRpx: OVERVIEW_MIN_RPX,
    visible: () => !!on.roads && !!m.net && !m.vector,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRoads(ctx, m.net, vp, o);
    },
  };
  const rail = {
    id: "rail", z: 56, minRpx: OVERVIEW_MIN_RPX,
    visible: () => !!on.rail && !!m.net && !m.vector,
    sig: ver,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lensAlpha(o);
      drawRail(ctx, m.net, vp, o);
    },
  };
  const protectedLand = {
    id: "protected", z: 57, minRpx: 3,
    visible: () => !!on.wonders && m.parks.length > 0,
    sig: ver,
    draw(ctx, vp, w, o) {
      if (o.lens) return; // a lens owns the hex colours
      drawProtected(ctx, m.parks, vp, o);
    },
  };
  const restricted = {
    id: "restricted", z: 58, minRpx: 3,
    visible: () => !!on.military && m.ranges.length > 0,
    sig: ver,
    draw(ctx, vp, w, o) {
      drawRestricted(ctx, m.ranges, vp, o);
    },
    hit(x, y, Rpx) {
      const cell = grid().cellAt(x, y);
      if (cell < 0) return null;
      // forts on top get their own hit first (higher z); here, the range whose hexes hold the pointer
      for (const r of m.ranges) if (r.cells.has(cell)) return { kind: "range", data: r.range };
      return null;
    },
    tooltip: (it) => tips.range?.(it.data, m) ?? null,
  };
  const hubs = {
    id: "hubs", z: 65, minRpx: 10,
    visible: () => !!on.hubs && (m.ports.length > 0 || m.airports.length > 0),
    sig: ver,
    list: (Rpx) => visibleSites(m, "hubs", [...m.ports, ...m.airports], Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, hubs.list(o.Rpx), (it, size) => {
        if (it.kind === "port") drawPort(ctx, it.x, it.y, size, { tier: it.tier, type: it.data.type });
        else drawAirport(ctx, it.x, it.y, size, { tier: it.tier, planned: it.data.status === "planned" });
      });
    },
    warm(ctx, vp, w, o) { hubs.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(hubs.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, (it.kind === "port" ? tips.port?.(it.data, m) : tips.airport?.(it.data, m)) ?? null),
  };
  const forts = {
    id: "forts", z: 66, minRpx: 8,
    visible: () => !!on.military && m.installations.length > 0,
    sig: ver,
    list: (Rpx) => visibleSites(m, "forts", m.installations, Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, forts.list(o.Rpx), (it, size) => {
        drawFort(ctx, it.fort, it.x, it.y, size, { tier: it.tier, joint: !!it.data.joint, muted: !!it.muted, coastal: it.coastal, airfield: !!it.airfield });
      });
    },
    warm(ctx, vp, w, o) { forts.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(forts.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, tips.fort?.(it.data, m) ?? null),
  };
  const wonders = {
    id: "wonders", z: 67, minRpx: 2.4,
    visible: () => !!on.wonders && m.wonders.length > 0,
    sig: ver,
    list: (Rpx) => visibleSites(m, "wonders", m.wonders, Rpx),
    draw(ctx, vp, w, o) {
      drawSites(ctx, vp, o, wonders.list(o.Rpx), (it, size) => {
        drawWonder(ctx, it.wkind, it.x, it.y, size, { variant: it.variant, motif: it.motif, rank: it.data.rank });
      });
    },
    warm(ctx, vp, w, o) { wonders.draw(ctx, vp, w, o); },
    hit: (x, y, Rpx) => hitSites(wonders.list(Rpx), x, y, Rpx, grid()),
    tooltip: (it) => moved(it, tips.wonder?.(it.data, m) ?? null),
  };
  const trade = {
    id: "trade", z: 85, minRpx: 2,
    visible: () => !!on.trade && m.routes.length > 0,
    sig: () => `${ver()}|${app?.mode || ""}|${app?.advisors?.current || ""}`,
    list: (Rpx) => (Rpx >= 8 || (app?.mode === "advisor" && app?.advisors?.current === "commerce"))
      ? m.routes : m.routes.slice(0, OVERVIEW_ROUTES),
    draw(ctx, vp, w, o) {
      const routes = trade.list(o.Rpx);
      drawTradeRoutes(ctx, routes, vp, o, { overview: routes.length < m.routes.length });
    },
    hit: (x, y, Rpx) => {
      const rt = hitRoute(trade.list(Rpx), x, y, Rpx, Rpx / grid().R);
      return rt ? { kind: "route", data: rt } : null;
    },
    tooltip: (it) => tips.route?.(it.data, m) ?? null,
  };

  // Name plates under the forts (major ones, close in) and wonders, laid out together in one pass (wonders first, by
  // rank), so no two overlap; each keeps clear of where city banners stand and, in the City View, of the hexes that
  // hold a district plaque.
  const cvKey = () => {
    const cv = app?.cityView;
    const city = cv?.city;
    if (!city) return "";
    const mm = cv.model;
    return `${city.id}:${(mm?.placed || []).length}:${(mm?.inCity || []).length}`;
  };
  const plates = {
    id: "plates", z: 68, minRpx: 30,
    visible: () => (!!on.wonders && m.wonders.length > 0) || (!!on.military && m.installations.length > 0),
    sig: () => `v${m.version}|${on.wonders ? 1 : 0}${on.military ? 1 : 0}|${cvKey()}`,
    draw(ctx, vp, w, o) {
      const list = [];
      if (on.wonders) list.push(...wonders.list(o.Rpx));
      if (on.military && o.Rpx >= 60) list.push(...forts.list(o.Rpx).filter((it) => it.tier === "major"));
      if (list.length) plaques(ctx, vp, o, list);
    },
  };

  // Screen rects (css px) where banner plates stand: a box above each sizeable city tile. Banners are drawn over the
  // static map every frame and depend on hover, so this is a conservative stand-in rather than their exact boxes.
  function bannerRects(o, vp) {
    const out = [];
    const floor = o.Rpx < 40 ? 1e5 : o.Rpx < 70 ? 4e4 : 0;
    const pad = 2 * m.w.grid.R;
    for (const [cell, city] of m.w.cityByCell) {
      if (!(city.population >= floor)) continue;
      const x = m.w.grid.cx(cell), y = m.w.grid.cy(cell);
      if (x < vp.x0 - pad || x > vp.x1 + pad || y < vp.y0 - pad || y > vp.y1 + pad) continue;
      const [sx, sy] = o.toScreen(x, y);
      const half = Math.min(110, 40 + String(city.name || "").length * 4);
      out.push([sx - half, sy - o.Rpx * 0.75 - (o.Rpx > 24 ? 52 : 30), sx + half, sy - o.Rpx * 0.35]);
    }
    return out;
  }

  function districtCells() {
    const mm = app?.cityView?.city ? app.cityView.model : null;
    const out = new Set();
    if (!mm) return out;
    for (const d of mm.placed || []) if (d && d.cell != null) out.add(d.cell);
    if ((mm.inCity || []).length && mm.city?.cell != null) out.add(mm.city.cell);
    return out;
  }

  // Name plates under the sites (screen space), skipping any that would overlap one already placed or a banner.
  function plaques(ctx, vp, o, list) {
    o.screen();
    const busy = districtCells();
    const placed = bannerRects(o, vp);
    // In the City View, the open metro's hexes carry district plaques, yield chips and site labels (drawn over the
    // map each frame), so no fort or wonder plate may stand on them: the dock lists those sites instead.
    const mm = app?.cityView?.city ? app.cityView.model : null;
    for (const tile of mm?.tiles || []) {
      if (tile?.x == null || tile?.y == null) continue;
      const [hx, hy] = o.toScreen(tile.x, tile.y);
      placed.push([hx - o.Rpx * 0.95, hy - o.Rpx, hx + o.Rpx * 0.95, hy + o.Rpx * 1.05]);
    }
    const scale = Math.min(1.2, 0.85 + o.Rpx / 200);
    const g = m.w.grid;
    for (const it of list) {
      if (!inVp(it, vp, 0)) continue;
      if (busy.size && (busy.has(it.drawCell) || busy.has(g.cellAt(it.x, it.y)))) continue;
      const [sx, sy] = o.toScreen(it.x, it.y);
      const size = siteSize(it, o.Rpx);
      // wonders.json names are translated data; a fort plate is its garrison town's name.
      const raw = it.data.short || it.data.name || "";
      const text = raw && it.kind !== "fort" ? t(raw) : raw;
      if (!text) continue;
      const kind = it.kind === "fort" ? "fort" : it.wkind;
      const y = sy + size * 0.42;
      const box = drawPlaque(ctx, text, sx, y, { kind, scale, measureOnly: true });
      if (placed.some((p) => box[0] < p[2] && p[0] < box[2] && box[1] < p[3] && p[1] < box[3])) continue;
      placed.push(box);
      drawPlaque(ctx, text, sx, y, { kind, scale });
    }
    o.world();
  }

  // Roads and rail as true lines from OpenStreetMap, at every zoom (a hex link bends in waves between hexes).
  const lineBox = (p) => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let k = 0; k < p.length; k += 2) { if (p[k] < x0) x0 = p[k]; if (p[k] > x1) x1 = p[k]; if (p[k + 1] < y0) y0 = p[k + 1]; if (p[k + 1] > y1) y1 = p[k + 1]; }
    return [x0, y0, x1, y1];
  };
  const strokeFlat = (P, p) => {
    P.moveTo(p[0], p[1]);
    for (let k = 2; k < p.length; k += 2) P.lineTo(p[k], p[k + 1]);
  };
  const vecVisible = (L, vp) => {
    const b = L.box || (L.box = lineBox(L.pts));
    return !(b[2] < vp.x0 || b[0] > vp.x1 || b[3] < vp.y0 || b[1] > vp.y1);
  };
  const roadLines = {
    id: "road-lines", z: 55, minRpx: 2,
    visible: () => !!on.roads && !!m.vector && (m.data.infrastructure?.road_lines || []).length > 0,
    sig: ver,
    draw(ctx, vp, w, o) {
      const s = vp.s;
      ctx.globalAlpha = lensAlpha(o);
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      const lines = m.data.infrastructure.road_lines;
      for (const cls of [1, 0]) {
        const wpx = cls === 0 ? Math.max(1.2, Math.min(7, o.Rpx * 0.16)) : Math.max(0.7, Math.min(4.5, o.Rpx * 0.09));
        const path = new Path2D();
        for (const L of lines) if (L.cls === cls && vecVisible(L, vp)) strokeFlat(path, L.pts);
        ctx.strokeStyle = "rgba(70,58,40,.75)";
        ctx.lineWidth = (wpx + 1.6) / s;
        ctx.stroke(path);
        ctx.strokeStyle = cls === 0 ? "#f0e6c8" : "#e4d8b6";
        ctx.lineWidth = wpx / s;
        ctx.stroke(path);
      }
      ctx.globalAlpha = 1;
    },
  };
  const RAIL_COLOUR = ["#c9a45c", "#8a8f98", "#7b5ea7"];
  const railLines = {
    id: "rail-lines", z: 56, minRpx: 2,
    visible: () => !!on.rail && !!m.vector && (m.data.infrastructure?.rail_lines || []).length > 0,
    sig: ver,
    draw(ctx, vp, w, o) {
      const s = vp.s;
      ctx.globalAlpha = lensAlpha(o);
      ctx.lineCap = "butt";
      ctx.lineJoin = "round";
      const lines = m.data.infrastructure.rail_lines;
      for (const tier of [1, 0, 2]) {
        const wpx = tier === 2 ? Math.max(1.4, Math.min(6, o.Rpx * 0.12)) : Math.max(1, Math.min(4.5, o.Rpx * 0.09));
        const path = new Path2D();
        for (const L of lines) if (L.tier === tier && vecVisible(L, vp)) strokeFlat(path, L.pts);
        ctx.strokeStyle = "rgba(30,34,40,.9)";
        ctx.lineWidth = (wpx + 1.8) / s;
        ctx.stroke(path);
        ctx.strokeStyle = RAIL_COLOUR[tier];
        ctx.lineWidth = wpx / s;
        ctx.stroke(path);
        if (o.Rpx > 10) {
          ctx.strokeStyle = "rgba(255,255,255,.7)";
          ctx.lineWidth = Math.max(0.6, wpx * 0.3) / s;
          ctx.setLineDash([6 / s, 6 / s]);
          ctx.stroke(path);
          ctx.setLineDash([]);
        }
      }
      if (o.Rpx > 14) {
        const r = Math.max(2.5, Math.min(5, o.Rpx * 0.06)) / s;
        ctx.fillStyle = "#fff";
        ctx.strokeStyle = "#7b5ea7";
        ctx.lineWidth = 1.6 / s;
        for (const st of m.data.infrastructure.stations || []) {
          if (st.x < vp.x0 || st.x > vp.x1 || st.y < vp.y0 || st.y > vp.y1) continue;
          ctx.beginPath();
          ctx.arc(st.x, st.y, r, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
    },
  };
  // Airports and ports as areas (OpenStreetMap outlines): at close zoom the aerodrome with its runways, taxiways, aprons
  // and terminals, and the harbour area, so a big airport or port is more than an icon.
  const bboxOf = (flats) => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const f of flats) for (let k = 0; k < f.length; k += 2) { x0 = Math.min(x0, f[k]); x1 = Math.max(x1, f[k]); y0 = Math.min(y0, f[k + 1]); y1 = Math.max(y1, f[k + 1]); }
    return [x0, y0, x1, y1];
  };
  const seenBox = (b, vp) => !(b[2] < vp.x0 || b[0] > vp.x1 || b[3] < vp.y0 || b[1] > vp.y1);
  const polyPath = (flats) => {
    const P = new Path2D();
    for (const f of flats || []) {
      if (f.length < 6) continue;
      P.moveTo(f[0], f[1]);
      for (let k = 2; k < f.length; k += 2) P.lineTo(f[k], f[k + 1]);
      P.closePath();
    }
    return P;
  };
  const linePath = (flats) => {
    const P = new Path2D();
    for (const f of flats || []) {
      if (f.length < 4) continue;
      P.moveTo(f[0], f[1]);
      for (let k = 2; k < f.length; k += 2) P.lineTo(f[k], f[k + 1]);
    }
    return P;
  };
  let areaVer = -1, areaItems = null;
  const prepAreas = () => {
    if (areaVer === m.version && areaItems) return areaItems;
    const infra = m.data.infrastructure;
    areaItems = { airports: [], ports: [] };
    for (const a of infra?.airport_areas || []) {
      areaItems.airports.push({
        bbox: bboxOf(a.outline), outline: polyPath(a.outline), aprons: polyPath(a.aprons), terminals: polyPath(a.terminals),
        taxiways: linePath(a.taxiways), taxiAreas: polyPath(a.taxiway_areas), runways: linePath(a.runways), runAreas: polyPath(a.runway_areas),
      });
    }
    for (const p of infra?.port_areas || []) areaItems.ports.push({ bbox: bboxOf(p.rings), path: polyPath(p.rings) });
    areaVer = m.version;
    return areaItems;
  };
  const areas = {
    id: "areas", z: 64, minRpx: 12,
    visible: () => !!on.hubs && !!m.data.infrastructure && ((m.data.infrastructure.airport_areas || []).length > 0 || (m.data.infrastructure.port_areas || []).length > 0),
    sig: ver,
    draw(ctx, vp, w, o) {
      if (o.lens || o.Rpx < 12) return;
      const { airports, ports } = prepAreas();
      const px = 1 / vp.s;
      ctx.save();
      ctx.lineJoin = "round";
      ctx.lineCap = "butt";
      for (const p of ports) {
        if (!seenBox(p.bbox, vp)) continue;
        ctx.fillStyle = "rgba(174,166,150,.94)"; // quay concrete
        ctx.fill(p.path, "evenodd");
        ctx.strokeStyle = "rgba(48,40,32,.8)";
        ctx.lineWidth = 1.1 * px;
        ctx.stroke(p.path);
      }
      for (const a of airports) {
        if (!seenBox(a.bbox, vp)) continue;
        ctx.fillStyle = "rgba(196,202,178,.92)";
        ctx.fill(a.outline, "evenodd");
        ctx.strokeStyle = "rgba(82,92,70,.85)";
        ctx.lineWidth = 1.1 * px;
        ctx.stroke(a.outline);
        ctx.fillStyle = "rgba(146,146,142,.95)";
        ctx.fill(a.aprons);
        ctx.fill(a.taxiAreas);
        ctx.strokeStyle = "rgba(120,120,116,.95)";
        ctx.lineWidth = Math.max(0.8 * px, 0.03);
        ctx.stroke(a.taxiways);
        ctx.fillStyle = "rgba(60,60,64,.98)";
        ctx.fill(a.runAreas);
        ctx.strokeStyle = "rgba(244,244,236,.9)";
        ctx.lineWidth = Math.max(3.2 * px, 0.1);
        ctx.stroke(a.runways);
        ctx.strokeStyle = "rgba(52,52,56,.98)";
        ctx.lineWidth = Math.max(2 * px, 0.065);
        ctx.stroke(a.runways);
        ctx.fillStyle = "rgba(222,200,160,1)";
        ctx.fill(a.terminals);
        ctx.strokeStyle = "rgba(110,84,56,.9)";
        ctx.lineWidth = 0.9 * px;
        ctx.stroke(a.terminals);
      }
      ctx.restore();
    },
  };
  return [roads, rail, roadLines, railLines, areas, protectedLand, restricted, hubs, forts, wonders, plates, trade];
}
