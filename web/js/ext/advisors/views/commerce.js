// Commerce advisor: the road and rail network, seaports and airports of the kingdom.
import { esc, fin } from "../core/util.js";
import { int } from "../core/fmt.js";
import { createTable } from "../core/table.js";
import { section, tiles, segmented } from "../core/view.js";
import { focusPoint } from "../core/frame.js";
import { t } from "../../../i18n.js";

export async function mount(ctx) {
  const { app, el, link } = ctx;
  const infra = await app.loadData("infrastructure");
  if (!infra) {
    el.innerHTML = `<p class="adv-empty pad">${esc(t("No transport data is available."))}</p>`;
    return {};
  }
  const network = infra.totals?.network || {};
  el.insertAdjacentHTML("beforeend", tiles([
    { label: t("Motorways"), value: fin(network.motorway_km) ? `${int(network.motorway_km)} km` : "-", sub: t("mapped length") },
    { label: t("Trunk roads"), value: fin(network.trunk_km) ? `${int(network.trunk_km)} km` : "-", sub: t("mapped length") },
    { label: t("Railways"), value: fin(network.rail_km) ? `${int(network.rail_km)} km` : "-", sub: t("mapped length") },
    { label: t("Airports"), value: int((infra.airports || []).length), sub: t.plural((infra.ports || []).length, { one: "{n} seaport", other: "{n} seaports" }) },
  ]));

  const hubsBody = section(el, { title: t("Ports and airports"), note: esc(t("Seaports and airports with scheduled service, as mapped. No traffic figures are shown.")) });
  let hubMode = "ports";
  const hubsHost = document.createElement("div");
  segmented(hubsBody, {
    label: t("Show"), value: hubMode,
    options: [{ value: "ports", label: t("Seaports") }, { value: "airports", label: t("Airports") }],
    onChange: (value) => { hubMode = value; drawHubs(); },
  });
  hubsBody.appendChild(hubsHost);
  let hubTable = null;
  function drawHubs() {
    hubsHost.innerHTML = "";
    const ports = hubMode === "ports";
    const rows = ports ? infra.ports || [] : infra.airports || [];
    hubTable = createTable(hubsHost, {
      caption: ports ? t("Seaports") : t("Airports"), rows, maxHeight: 360, rank: true,
      columns: [
        { key: "name", label: ports ? t("Port") : t("Airport"), align: "l", width: "minmax(0,1.6fr)", value: (r) => t(r.name), text: (r) => t(r.name) },
        { key: "code", label: ports ? t("Region") : t("Code"), align: "l", width: "64px", value: (r) => (ports ? r.state : r.iata || r.icao), text: (r) => (ports ? r.state : r.iata || r.icao) || "-" },
      ],
      sort: { key: "name", dir: "asc" },
      onHover: (r) => link.hover(r ? { cells: new Set([r.cell]), dimOthers: true, label: t(r.name) } : null),
      onClick: fly,
    });
  }
  function fly(item) {
    focusPoint(app, item.x, item.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }
  drawHubs();

  return {
    onMapHover(event) {
      if (event.layer === "hubs" && event.item?.data?.id) hubTable?.setHot(event.item.data.id);
    },
    onEscape() { return false; },
  };
}
