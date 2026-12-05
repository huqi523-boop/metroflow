"use strict";

const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const num = (value) => value == null ? "—" : new Intl.NumberFormat("en", {maximumFractionDigits: 0}).format(value);
const clock = (minute) => [Math.floor(minute / 60), minute % 60].map((n) => String(n).padStart(2, "0")).join(":");
const kindName = (kind) => kind === "station" ? "Entries and exits" : "OD trips";
const content = $("content");
const filters = $("filters");
const pages = {
  overview: ["Ridership Overview", "Shanghai Metro Ridership Overview", "Explore network-wide entries and exits, station ridership, and workday patterns."],
  stations: ["Station Rankings", "Station Ridership Rankings", "Find the busiest stations by total entries and exits in the selected time window."],
  od: ["OD Analysis", "Origin–Destination Flows", "Compare trip volumes by origin and destination."],
  network: ["Metro Network", "Shanghai Metro Network", "Explore MetroFlow stations and connections on a map of Shanghai’s 2017 network."],
  versions: ["Releases and Sources", "Data Releases and Sources", "Inspect release history, source files, import batches, and checksums."],
  admin: ["Import and Maintenance", "Data Imports and Network Maintenance", "Upload data, review validation results, publish releases, and maintain station mappings."],
};
const icons = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  bars: '<path d="M4 20h16M6 16V9m6 7V4m6 12v-5"/>',
  route: '<circle cx="6" cy="6" r="2"/><circle cx="18" cy="18" r="2"/><path d="M6 8v6a4 4 0 0 0 4 4h6M10 6h8m-3-3 3 3-3 3"/>',
  map: '<path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2V5m6-2v16m6-14v16"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  settings: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="10" cy="18" r="2" fill="currentColor"/>',
  search: '<circle cx="10" cy="10" r="5.5"/><path d="m14 14 5 5"/>',
  user: '<circle cx="12" cy="8" r="3"/><path d="M5 20v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2"/>',
  enter: '<path d="M13 4h6v16h-6M4 12h11m-4-4 4 4-4 4"/>',
  exit: '<path d="M10 4H4v16h6m2-8h8m-4-4 4 4-4 4"/>',
  calendar: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M8 3v4m8-4v4M4 10h16m-12 4h2m4 0h2"/>',
};
const icon = (name) => '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + icons[name] + "</svg>";
document.querySelectorAll("[data-icon]").forEach((el) => { el.innerHTML = icon(el.dataset.icon); });
let catalog;
let session;
let page = "overview";
let requestId = 0;
let selectedStation = null;
let uploading = false;

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json", "X-Metro-Request": "1"}, body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error ?? "Request failed");
  return result;
}

const empty = (message) => '<div class="empty">' + esc(message) + "</div>";
const panel = (title, subtitle, body) => '<section class="panel"><h2>' + esc(title) + '</h2><p class="subtitle">' +
  esc(subtitle) + "</p>" + body + "</section>";
const table = (headers, records, message = "No data in the selected range.") => records.length ?
  '<div class="table-scroll"><table><thead><tr>' + headers.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" + records.map((r) => "<tr>" + r.map((cell) => "<td>" + cell + "</td>").join("") + "</tr>").join("") +
    "</tbody></table></div>" : empty(message);
const badge = (label, color = "") => '<span class="pill ' + color + '">' + esc(label) + "</span>";
const fmtRange = (r) => r.start ? r.start + " to " + r.end : "—";
const stationOptions = () => catalog.stations.map((s) => '<option value="' + s.id + '">' + esc(s.name) + " · " + s.id + "</option>").join("");

function notice(text, type = "") {
  $("notice").innerHTML = text ? '<div class="banner ' + type + '">' + esc(text) + "</div>" : "";
}

const processedPrefix = "[processed] ";
const isProcessed = (version) => !version.demo && version.label.startsWith(processedPrefix);
const releaseLabel = (version) => {
  const label = isProcessed(version) ? version.label.slice(processedPrefix.length) : version.label;
  const correctedFull = /^MetroFlow Corrected Full \d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2}$/;
  if (!version.demo && version.start && version.end && correctedFull.test(label)) {
    return "MetroFlow Corrected Full " + version.start + " to " + version.end;
  }
  return label;
};
const lineLabel = (id, name) => /^\d+\u53f7\u7ebf$/.test(name) ? "Line " + id : name;

function versionChanged() {
  const v = catalog.versions.find((item) => item.id === Number($("version").value));
  if (!v) return;
  $("start").value = v.start;
  $("end").value = v.end;
}

async function refreshCatalog(preferred) {
  const version = preferred ?? Number($("version").value);
  const station = $("station").value;
  catalog = await api("/api/catalog");
  $("version").innerHTML = catalog.versions.map((v) => '<option value="' + v.id + '">' + esc(releaseLabel(v)) + "</option>").join("");
  $("station").innerHTML = '<option value="0">All stations</option>' + stationOptions();
  if (station) $("station").value = station;
  const selected = catalog.versions.find((v) => v.id === version) ??
    catalog.versions.find(isProcessed) ?? catalog.versions[0];
  if (selected) {
    $("version").value = selected.id;
    if (selected.id !== version || preferred || !$("start").value) versionChanged();
  }
}

function chart(points, tick, label) {
  if (!points.length) return empty("No entry or exit data matches these filters.");
  const width = 650, left = 62, right = 633, top = 17, bottom = 190;
  const max = Math.max(1, ...points.flatMap((p) => [p.entries, p.exits]));
  const power = 10 ** Math.floor(Math.log10(max));
  const ceiling = Math.ceil(max / power) * power;
  const x = (i) => points.length === 1 ? (left + right) / 2 : left + (right - left) * i / (points.length - 1);
  const y = (n) => bottom - (bottom - top) * n / ceiling;
  const grid = Array.from({length: 5}, (_, i) => {
    const value = ceiling * i / 4;
    return '<line x1="' + left + '" x2="' + right + '" y1="' + y(value) + '" y2="' + y(value) +
      '" stroke="#eae6f2"/><text x="55" y="' + (y(value) + 3) + '" text-anchor="end">' + num(value) + "</text>";
  }).join("");
  const tickCount = Math.min(6, points.length);
  const shown = new Set(Array.from({length: tickCount}, (_, i) => Math.round(i * (points.length - 1) / Math.max(1, tickCount - 1))));
  const ticks = points.map((p, i) => shown.has(i) ? '<text x="' + x(i) + '" y="211" text-anchor="middle">' + esc(tick(p)) + "</text>" : "").join("");
  const lines = ["entries", "exits"].map((key, j) => {
    const color = j ? "#149989" : "#754be1";
    const line = points.map((p, i) => x(i) + "," + y(p[key])).join(" ");
    return (j || points.length < 2 ? "" : '<polygon fill="url(#flow-fill)" points="' + left + "," + bottom + " " + line + " " + right + "," + bottom + '"/>') +
      '<polyline fill="none" stroke="' + color + '" stroke-width="2.4" stroke-linejoin="round" points="' + line + '"/>' +
      points.map((p, i) => '<circle cx="' + x(i) + '" cy="' + y(p[key]) + '" r="' + (points.length > 40 ? 1.4 : 3) + '" fill="' +
        color + '"><title>' + esc(tick(p)) + " · " + (j ? "Exits " : "Entries ") + num(p[key]) + "</title></circle>").join("");
  }).join("");
  return '<div class="legend"><span><i></i>Entries</span><span><i class="mint"></i>Exits</span></div>' +
    '<svg class="chart" role="img" aria-label="' + esc(label) + '" viewBox="0 0 ' + width + ' 220"><defs><linearGradient id="flow-fill" x2="0" y2="1"><stop stop-color="#a784f8" stop-opacity=".27"/><stop offset="1" stop-color="#a784f8" stop-opacity=".02"/></linearGradient></defs>' +
    grid + lines + ticks + "</svg>";
}

function bars(items, name, value, tint = () => "") {
  if (!items.length) return empty("No records match these filters.");
  const max = Math.max(1, ...items.map(value));
  return items.map((item) => '<div class="bar-row"><header><strong>' + esc(name(item)) + '</strong><span>' +
    num(value(item)) + '</span></header><div class="bar-track"><span class="' + tint(item) + '" style="width:' +
    (100 * value(item) / max) + '%"></span></div></div>').join("");
}

function renderOverview(data) {
  const total = (key) => data.trend.length ? data.trend.reduce((sum, d) => sum + d[key], 0) : null;
  const metrics = [
    ["enter", "Total entries", total("entries"), "Trips matching the current filters"],
    ["exit", "Total exits", total("exits"), "Trips matching the current filters"],
    ["calendar", "Ridership coverage", data.trend.length, "Days with records"],
    ["map", "Stations in the network", catalog.stations.length, "Historical network · current station catalog"],
  ];
  const cards = metrics.map(([glyph, title, value, caption]) => '<div class="panel kpi"><div class="metric-icon">' +
    icon(glyph) + "</div><small>" + title + "</small><strong>" + num(value) + "</strong><span>" + caption + "</span></div>").join("");
  const groups = data.comparison.map((r) => [r.workday ? "Workday" : "Non-workday", num(r.days), num(r.entries), num(r.exits)]);
  const comparison = table(["Day type", "Days covered", "Average daily entries", "Average daily exits"], groups);
  content.innerHTML = '<div class="kpis">' + cards + '</div><div class="panels">' +
    panel("Daily Ridership Trend", "Trips by local date in Shanghai", chart(data.trend, (r) => r.day.slice(5), "Daily entries and exits")) +
    panel("Top 5 Busiest Stations", "Ranked by combined entries and exits", bars(data.ranking.slice(0, 5), (r) => r.name, (r) => r.entries + r.exits)) +
    '</div><div class="panels">' +
    panel("10-Minute Ridership Profile", "Trips per time slot, summed across selected days", chart(data.profile, (r) => clock(r.minute), "Entries and exits by 10-minute time slot").replaceAll("flow-fill", "profile-fill")) +
    panel("Workdays and Non-workdays", "Daily averages use days with records in each category of the official calendar.", comparison) + "</div>";
}

function renderStations(data) {
  const records = data.ranking.map((r, i) => [i + 1, esc(r.name), r.id, num(r.entries), num(r.exits), num(r.entries + r.exits)]);
  content.innerHTML = panel("Top 20 Stations by Ridership", "Total trips for the selected release, dates, and times.",
    table(["Rank", "Station", "Station ID", "Entries", "Exits", "Total"], records));
}

function renderODHeatmap(heatmap) {
  const root = document.getElementById("od-heatmap");
  if (!root || !heatmap?.periods?.length) return;
  const canvas = root.querySelector("canvas");
  const tooltip = root.querySelector(".heatmap-tooltip");
  const status = root.querySelector(".heatmap-status");
  const buttons = [...root.querySelectorAll("[data-heat-period]")];
  const context = canvas.getContext("2d");
  let active = 0;
  let selected = null;

  function draw() {
    const period = heatmap.periods[active];
    const width = 920, height = 900, left = 180, top = 108, right = 32, bottom = 142;
    const plotWidth = width - left - right;
    const plotHeight = height - top - bottom;
    const count = heatmap.stations.length;
    const cellWidth = plotWidth / count;
    const cellHeight = plotHeight / count;
    canvas.width = width;
    canvas.height = height;
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, width, height);
    context.fillStyle = "#5d307f";
    context.font = "600 16px system-ui, sans-serif";
    context.fillText(period.label + " OD Heatmap", left, 32);
    context.fillStyle = "#716a80";
    context.font = "12px system-ui, sans-serif";
    context.fillText(period.start + " to " + period.end + " · Total: " + num(period.total_trips) +
      " trips · " + num(period.nonzero_cells) + " directed station pairs", left, 54);
    context.fillText("X: Destination · Y: Origin · Color: Log trip volume", left, 76);
    context.strokeStyle = "#ded9e8";
    context.strokeRect(left, top, plotWidth, plotHeight);

    const maxLog = Math.log1p(Math.max(1, period.max_trips));
    for (const [origin, destination, trips] of period.matrix) {
      const related = selected == null || origin === selected || destination === selected;
      const strength = Math.log1p(trips) / maxLog;
      context.fillStyle = related
        ? "rgba(117,75,225," + (0.1 + 0.86 * strength) + ")"
        : "rgba(117,75,225,0.018)";
      context.fillRect(left + destination * cellWidth, top + origin * cellHeight,
        cellWidth + 0.34, cellHeight + 0.34);
    }

    const labelStep = Math.max(1, Math.ceil(count / 12));
    context.fillStyle = "#625b72";
    context.font = "10px system-ui, sans-serif";
    for (let index = 0; index < count; index += labelStep) {
      const label = heatmap.stations[index].name;
      const short = label.length > 24 ? label.slice(0, 22) + "..." : label;
      context.textAlign = "right";
      context.fillText(short, left - 8, top + (index + 0.68) * cellHeight);
      context.save();
      context.translate(left + (index + 0.5) * cellWidth, top + plotHeight + 8);
      context.rotate(-Math.PI / 4);
      context.textAlign = "right";
      context.fillText(short, 0, 0);
      context.restore();
    }
    context.textAlign = "left";
    context.fillStyle = "#5d307f";
    context.font = "600 12px system-ui, sans-serif";
    context.fillText("High volume", width - right - 70, 54);
    context.fillStyle = "rgba(117,75,225,0.9)";
    context.fillRect(width - right - 40, 42, 36, 14);
    status.textContent = period.label + " · " + (period.source === "summary" ? "Release summary" :
      period.source === "daily" ? "Daily summary" : "Calculated from detailed records") + (selected == null ? "" :
      " · Highlighted: " + heatmap.stations[selected].name);
    buttons.forEach((button) => button.classList.toggle("active", button.dataset.heatPeriod === period.key));
  }

  function geometry() {
    const count = heatmap.stations.length;
    return {left: 180, top: 108, right: 32, bottom: 142, count,
      width: canvas.width - 212, height: canvas.height - 250};
  }

  function point(event) {
    const box = canvas.getBoundingClientRect();
    const x = (event.clientX - box.left) * canvas.width / box.width;
    const y = (event.clientY - box.top) * canvas.height / box.height;
    const plot = geometry();
    if (x < plot.left || x > plot.left + plot.width || y < plot.top || y > plot.top + plot.height) return null;
    return {
      x, y,
      row: Math.min(plot.count - 1, Math.floor((y - plot.top) * plot.count / plot.height)),
      col: Math.min(plot.count - 1, Math.floor((x - plot.left) * plot.count / plot.width)),
    };
  }

  canvas.addEventListener("mousemove", (event) => {
    const hit = point(event);
    if (!hit) {
      tooltip.hidden = true;
      return;
    }
    const period = heatmap.periods[active];
    const key = hit.row * heatmap.stations.length + hit.col;
    const trips = period.lookup.get(key) ?? 0;
    tooltip.innerHTML = "<strong>" + esc(heatmap.stations[hit.row].name) + " → " +
      esc(heatmap.stations[hit.col].name) + "</strong><span>" + num(trips) + " trips</span>";
    tooltip.hidden = false;
    tooltip.style.left = Math.min(event.clientX - root.getBoundingClientRect().left + 14,
      root.clientWidth - 230) + "px";
    tooltip.style.top = event.clientY - root.getBoundingClientRect().top + 14 + "px";
  });
  canvas.addEventListener("mouseleave", () => { tooltip.hidden = true; });
  canvas.addEventListener("click", (event) => {
    const hit = point(event);
    if (!hit) return;
    selected = selected === hit.col ? null : hit.col;
    draw();
  });
  buttons.forEach((button) => button.addEventListener("click", () => {
    active = heatmap.periods.findIndex((period) => period.key === button.dataset.heatPeriod);
    selected = null;
    draw();
  }));
  for (const period of heatmap.periods) {
    period.lookup = new Map(period.matrix.map(([origin, destination, trips]) =>
      [origin * heatmap.stations.length + destination, trips]));
  }
  draw();
}

function renderOD(data, peak, heatmap) {
  if (peak) {
    const periods = peak.periods ?? [];
    const heatmapMarkup = heatmap ? panel("OD Heatmap",
      "Destinations are on the horizontal axis and origins are on the vertical axis. Click a cell to highlight flows involving a station. Color uses a logarithmic scale.",
      '<div class="heatmap-toolbar"><button type="button" data-heat-period="morning">Morning peak</button>' +
      '<button type="button" data-heat-period="evening">Evening peak</button><span class="heatmap-status"></span></div>' +
      '<div class="heatmap-frame"><canvas aria-label="Morning and evening peak OD heatmap"></canvas>' +
      '<div class="heatmap-tooltip" hidden></div></div>').replace(
        '<section class="panel">', '<section class="panel" id="od-heatmap">') : "";
    const periodPanels = periods.map((period) => panel(
      period.label + " · Top 8 bidirectional pairs",
      period.start + " to " + period.end + " · Total in both directions: " + num(period.total_trips) +
        " trips across " + num(period.pair_count) + " station pairs",
      bars(period.top_pairs.slice(0, 8), (r) => r.a_name + " to " + r.b_name,
        (r) => r.total, () => period.key === "morning" ? "" : "mint")
    )).join("");
    const pairRecords = periods.flatMap((period) => period.top_pairs.slice(0, 10).map((r, i) => [
      i + 1, esc(period.label), esc(r.a_name + " to " + r.b_name), num(r.forward), num(r.reverse),
      num(r.total), num(r.imbalance)
    ]));
    const netRecords = periods.flatMap((period) =>
      [...period.net_in.slice(0, 5), ...period.net_out.slice(0, 5)].map((r) => [
        esc(period.label), esc(r.name), num(r.inbound), num(r.outbound),
        r.net > 0 ? badge("Net inflow " + num(r.net), "green") : badge("Net outflow " + num(-r.net))
      ])
    );
    content.innerHTML = heatmapMarkup + '<div class="panels">' + periodPanels + "</div>" +
      '<div class="panels">' + panel("Bidirectional OD Comparison", "Compare traffic in both directions for each station pair. The gap is the difference between the two volumes.",
        table(["Rank", "Period", "Station pair", "Forward", "Reverse", "Two-way total", "Directional gap"], pairRecords)) +
      panel("Peak Net Flows", "Net flow is arrivals minus departures. The table shows the five largest inflows and outflows.",
        table(["Period", "Station", "Arrivals", "Departures", "Net flow"], netRecords)) + "</div>" +
      '<div class="panels">' + panel("Top 20 OD Pairs", "Each direction is ranked separately.",
        table(["Rank", "Origin", "Destination", "trips"],
          data.od.map((r, i) => [i + 1, esc(r.origin), esc(r.destination), num(r.trips)]))) +
      panel("Top 8 Directions", "Aggregated from the published OD data.",
        bars(data.od.slice(0, 8), (r) => r.origin + " to " + r.destination,
          (r) => r.trips, () => "mint")) + "</div>";
    renderODHeatmap(heatmap);
    return;
  }
  const names = (r) => r.origin + " → " + r.destination;
  const records = data.od.map((r, i) => [i + 1, esc(r.origin), esc(r.destination), num(r.trips)]);
  const version = catalog.versions.find((v) => v.id === Number($("version").value));
  const coverage = version?.od_start ? "OD coverage: " + version.od_start + " to " + version.od_end + "." : "This release has no OD data.";
  content.innerHTML = '<div class="panels">' + panel("Top 20 OD Pairs", "Each direction is ranked separately.",
    '<p class="subtitle">' + esc(coverage) + '</p>' + table(["Rank", "Origin", "Destination", "trips"], records)) + panel("Top 8 Directions", "Aggregated from the published OD data.",
    bars(data.od.slice(0, 8), names, (r) => r.trips, () => "mint")) + "</div>";
}

function renderVersions(data) {
  const versions = catalog.versions.map((r) => [esc(releaseLabel(r)), r.demo ? badge("Demo") : isProcessed(r) ? badge("Processed estimates") : badge("Production", "green"),
    "Entries and exits: " + (r.station_start ? r.station_start + " to " + r.station_end : "Unavailable") +
    "<br>OD: " + (r.od_start ? r.od_start + " to " + r.od_end : "Unavailable"), num(r.days), esc(r.created + " UTC")]);
  const lineage = data?.lineage.map((r) => ["#" + r.id, kindName(r.kind), esc(r.filename),
    '<span class="source-text">' + esc(r.source) + "</span>", fmtRange(r) + " · " + r.days + " days", "<code>" + esc(r.sha256) + "</code>"]) ?? [];
  content.innerHTML = '<div class="stack">' + panel("Release History", "Releases inherit or replace batches by data type and date. Published snapshots remain available for queries.",
    table(["Release", "Environment", "Date coverage", "Days covered", "Published at"], versions)) +
    panel("Source Batches for the Selected Range", "Source files are listed for the selected dates and day type. Time and station filters apply within each partition.",
      table(["Batch", "Type", "Source file", "Source", "Date coverage", "SHA-256"], lineage)) +
    panel("References", "Ridership uses the revised dataset. Stations and the workday calendar come from the project repository.",
      '<a href="' + catalog.sources.paper + '" target="_blank" rel="noopener">Scientific Data article</a> · <a href="' +
      catalog.sources.github + '" target="_blank" rel="noopener">Metadata on GitHub</a> · <a href="' + catalog.sources.dataset +
      '" target="_blank" rel="noopener">Revised dataset on Figshare</a>') + "</div>";
}

function projectStation({lon, lat}) {
  const radians = Math.max(-85.05112878, Math.min(85.05112878, lat)) * Math.PI / 180;
  return {x: (lon + 180) / 360, y: (1 - Math.asinh(Math.tan(radians)) / Math.PI) / 2};
}

function createNetworkMap(element, stations, edges, select) {
  const locations = new Map(stations.map((s) => [s.id, projectStation(s)]));
  const tiles = element.querySelector(".map-tiles");
  const overlay = element.querySelector("svg");
  const warning = element.querySelector(".map-warning");
  const tileNodes = new Map();
  const tileSize = 256;
  const minZoom = 8, maxZoom = 18;
  const bounds = [...locations.values()].reduce((b, p) => ({
    left: Math.min(b.left, p.x), right: Math.max(b.right, p.x),
    top: Math.min(b.top, p.y), bottom: Math.max(b.bottom, p.y),
  }), {left: 1, right: 0, top: 1, bottom: 0});
  let center, selected;
  let zoom = 10, frame = 0;
  const size = () => tileSize * 2 ** zoom;
  const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

  function draw() {
    frame = 0;
    const {clientWidth: width, clientHeight: height} = element;
    const world = size();
    const left = center.x * world - width / 2, top = center.y * world - height / 2;
    const visibleTiles = new Set();
    const tileZoom = Math.floor(zoom);
    const scaledTile = tileSize * 2 ** (zoom - tileZoom);
    const tileCount = 2 ** tileZoom;
    for (let y = Math.max(0, Math.floor(top / scaledTile)); y < Math.min(tileCount, Math.ceil((top + height) / scaledTile)); y++) {
      for (let x = Math.max(0, Math.floor(left / scaledTile)); x < Math.min(tileCount, Math.ceil((left + width) / scaledTile)); x++) {
        const key = tileZoom + "/" + x + "/" + y;
        visibleTiles.add(key);
        let tile = tileNodes.get(key);
        if (!tile) {
          tile = document.createElement("img");
          tile.alt = "";
          tile.draggable = false;
          tile.addEventListener("load", updateTileStatus);
          tile.addEventListener("error", updateTileStatus);
          tileNodes.set(key, tile);
          tiles.append(tile);
          tile.src = "https://tile.openstreetmap.org/" + key + ".png";
        }
        tile.style.width = tile.style.height = scaledTile + .5 + "px";
        tile.style.transform = "translate(" + (x * scaledTile - left) + "px," + (y * scaledTile - top) + "px)";
      }
    }
    for (const [key, tile] of tileNodes) {
      if (!visibleTiles.has(key)) {
        tile.remove();
        tileNodes.delete(key);
      }
    }
    updateTileStatus();
    const point = ({x, y}) => ({x: x * world - left, y: y * world - top});
    const segments = edges.map(({a, b}) => {
      const start = point(locations.get(a)), end = point(locations.get(b));
      return "M" + start.x + "," + start.y + "L" + end.x + "," + end.y;
    }).join(" ");
    const onScreen = stations.map((s) => ({...s, ...point(locations.get(s.id))}))
      .filter(({x, y}) => x >= -8 && x <= width + 8 && y >= -8 && y <= height + 8);
    const ordered = onScreen.sort((a, b) => Number(b.id === selected) - Number(a.id === selected));
    const labelBoxes = [];
    const labels = [], markers = [];
    for (const s of ordered) {
      const active = s.id === selected;
      markers.push('<circle data-station="' + s.id + '" cx="' + s.x + '" cy="' + s.y + '" r="' +
        (active ? 6 : 4) + '" class="' + (active ? "selected" : "") + '"><title>' + esc(s.name) + "</title></circle>");
      if (!active && zoom < 12) continue;
      const labelX = s.x + (active ? 10 : 8);
      const labelWidth = s.name.length * 7 + 4;
      const flip = labelX + labelWidth > width;
      const x = flip ? s.x - (active ? 10 : 8) : labelX;
      const box = {left: flip ? x - labelWidth : x, right: flip ? x : x + labelWidth, top: s.y - 9, bottom: s.y + 9};
      if (!active && labelBoxes.some((b) => box.left < b.right && box.right > b.left && box.top < b.bottom && box.bottom > b.top)) continue;
      labelBoxes.push(box);
      labels.push('<text data-station="' + s.id + '" x="' + x + '" y="' + s.y + '" text-anchor="' +
        (flip ? "end" : "start") + '" dominant-baseline="central">' + esc(s.name) + "</text>");
    }
    overlay.innerHTML = '<path class="network-outline" d="' + segments + '"/><path class="network-path" d="' + segments +
      '"/>' + markers.reverse().join("") + labels.join("");
    element.querySelector('[data-map="in"]').disabled = zoom >= maxZoom;
    element.querySelector('[data-map="out"]').disabled = zoom <= minZoom;
  }

  function updateTileStatus() {
    const visible = [...tileNodes.values()];
    warning.hidden = !visible.length || visible.some((tile) => !tile.complete || tile.naturalWidth);
  }

  function redraw() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function fit() {
    center = {x: (bounds.left + bounds.right) / 2, y: (bounds.top + bounds.bottom) / 2};
    const scale = Math.min(
      Math.max(1, element.clientWidth - 52) / Math.max(.000001, bounds.right - bounds.left),
      Math.max(1, element.clientHeight - 52) / Math.max(.000001, bounds.bottom - bounds.top),
    );
    zoom = clamp(Math.log2(scale / tileSize), minZoom, maxZoom);
    redraw();
  }

  function setZoom(next, x = element.clientWidth / 2, y = element.clientHeight / 2) {
    const previous = size();
    zoom = clamp(next, minZoom, maxZoom);
    center.x += (x - element.clientWidth / 2) * (1 / previous - 1 / size());
    center.y += (y - element.clientHeight / 2) * (1 / previous - 1 / size());
    redraw();
  }

  function pan(dx, dy) {
    center.x = clamp(center.x - dx / size(), 0, 1);
    center.y = clamp(center.y - dy / size(), 0, 1);
    redraw();
  }

  element.querySelector('[data-map="in"]').onclick = () => setZoom(zoom + 1);
  element.querySelector('[data-map="out"]').onclick = () => setZoom(zoom - 1);
  element.querySelector('[data-map="fit"]').onclick = fit;
  element.addEventListener("wheel", (event) => {
    if (event.target.closest(".map-controls, .map-credit")) return;
    event.preventDefault();
    const rect = element.getBoundingClientRect();
    setZoom(zoom - Math.sign(event.deltaY) * .5, event.clientX - rect.left, event.clientY - rect.top);
  }, {passive: false});
  element.addEventListener("keydown", (event) => {
    const moves = {ArrowLeft: [70, 0], ArrowRight: [-70, 0], ArrowUp: [0, 70], ArrowDown: [0, -70]};
    if (event.target !== element) return;
    if (Object.hasOwn(moves, event.key)) pan(...moves[event.key]);
    else if (event.key === "+" || event.key === "=") setZoom(zoom + 1);
    else if (event.key === "-") setZoom(zoom - 1);
    else return;
    event.preventDefault();
  });

  const pointers = new Map();
  let pressedStation, moved;
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  element.onpointerdown = (event) => {
    if (event.button !== 0 || event.target.closest(".map-controls, .map-credit") || pointers.size >= 2) return;
    if (!pointers.size) {
      pressedStation = event.target.dataset.station;
      moved = false;
    } else {
      moved = true;
    }
    pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
    element.setPointerCapture(event.pointerId);
  };
  element.onpointermove = (event) => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    const next = {x: event.clientX, y: event.clientY};
    if (!moved && distance(previous, next) < 4) return;
    moved = true;
    pointers.set(event.pointerId, next);
    if (pointers.size === 2) {
      const other = [...pointers.entries()].find(([id]) => id !== event.pointerId)[1];
      const rect = element.getBoundingClientRect();
      pan((next.x - previous.x) / 2, (next.y - previous.y) / 2);
      setZoom(zoom + Math.log2(Math.max(1, distance(next, other)) / Math.max(1, distance(previous, other))),
        (next.x + other.x) / 2 - rect.left, (next.y + other.y) / 2 - rect.top);
    } else {
      pan(next.x - previous.x, next.y - previous.y);
    }
  };
  element.onpointerup = (event) => {
    if (pointers.delete(event.pointerId) && !moved && pressedStation) select(pressedStation);
  };
  element.onpointercancel = element.onlostpointercapture = (event) => pointers.delete(event.pointerId);
  const observer = new ResizeObserver(redraw);
  observer.observe(element);
  fit();
  return {
    select(id, focus) {
      selected = id;
      if (focus) {
        center = {...locations.get(id)};
        zoom = Math.max(zoom, 13);
      }
      redraw();
    },
    dispose() {
      observer.disconnect();
      cancelAnimationFrame(frame);
    },
  };
}

let networkMap;

function renderNetworkLegacy() {
  const stations = catalog.stations;
  const map = new Map(stations.map((s) => [s.id, s]));
  content.innerHTML = '<div class="panels network-panels">' + panel("Shanghai Metro Map", num(stations.length) + " stations · " + num(catalog.edges.length) + " connections",
    '<p class="map-help" id="map-help">Scroll or pinch to zoom. Drag to pan. Click a station for details.</p>' +
    '<div id="network-map" class="map" role="region" aria-label="Interactive Shanghai Metro map" aria-describedby="map-help" tabindex="0">' +
    '<div class="map-tiles" aria-hidden="true"></div><svg class="map-overlay" aria-hidden="true"></svg>' +
    '<div class="map-controls"><button type="button" data-map="in" aria-label="Zoom in">+</button>' +
    '<button type="button" data-map="out" aria-label="Zoom out">−</button>' +
    '<button type="button" data-map="fit">Fit map</button></div>' +
    '<span class="map-warning" hidden>The base map is unavailable. The metro network is still visible.</span>' +
    '<a class="map-credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a></div>') +
    panel("Station Details", "Select a station on the map or from the list.",
    '<label class="field">Station<select id="network-station">' + stationOptions() + '</select></label><div id="station-detail"></div>') + "</div>";
  function show(id, focus = false) {
    selectedStation = Number(id);
    const s = map.get(selectedStation);
    if (!s) return;
    $("network-station").value = s.id;
    networkMap.select(s.id, focus);
    const neighbors = catalog.edges.flatMap(({a, b}) => a === s.id ? [b] : b === s.id ? [a] : []);
    $("station-detail").innerHTML = "<h3>" + esc(s.name) + '</h3><p class="muted">Station ID ' + s.id + " · " +
      s.lon.toFixed(4) + "°E / " + s.lat.toFixed(4) + "°N</p>" +
      table(["Adjacent stations", "Station ID"], neighbors.map((id) => [esc(map.get(id).name), id]), "No adjacent stations.") +
      '<p><button id="query-station" class="button">View station ridership</button></p>';
    $("query-station").onclick = () => { $("station").value = s.id; go("stations"); };
  }
  networkMap = createNetworkMap($("network-map"), stations, catalog.edges, show);
  $("network-station").onchange = (e) => show(e.target.value, true);
  show(selectedStation || stations[0]?.id);
}

function renderNetwork() {
  const stations = catalog.stations;
  const stationMap = new Map(stations.map((station) => [station.id, station]));
  const memberships = new Map();
  const lineStations = new Map(catalog.lines.map((line) => [line.id, []]));
  for (const item of catalog.station_lines) {
    memberships.set(item.station_id, [...(memberships.get(item.station_id) ?? []), item.line_id]);
    lineStations.get(item.line_id)?.push(item);
  }
  for (const items of lineStations.values()) items.sort((a, b) => a.station_order - b.station_order);
  const lineMap = new Map(catalog.lines.map((line) => [line.id, line]));
  const edgeKey = (a, b) => a < b ? a + ":" + b : b + ":" + a;
  function railEdges(lineId = 0) {
    const found = new Map();
    const lines = lineId ? [lineId] : catalog.lines.map((line) => line.id);
    for (const id of lines) {
      const items = lineStations.get(id) ?? [];
      for (let index = 0; index < items.length - 1; index++) {
        const a = items[index].station_id, b = items[index + 1].station_id;
        found.set(edgeKey(a, b), {a, b});
      }
    }
    return [...found.values()];
  }
  let currentEdges = railEdges();
  const stationSelect = () => stations.map((station) =>
    '<option value="' + station.id + '">' + esc(station.name) + " · " + station.id + "</option>").join("");
  content.innerHTML = '<div class="panels network-panels">' + panel("Shanghai Metro Map",
    num(stations.length) + " stations · 14 lines · 55 transfer stations",
    '<label class="field">Line filter<select id="network-line"><option value="0">All lines</option>' +
      catalog.lines.map((line) => '<option value="' + line.id + '">' + esc(lineLabel(line.id, line.name)) +
        " · " + line.station_count + " stations</option>").join("") + "</select></label>" +
    '<p class="map-help" id="map-help">Scroll or pinch to zoom. Drag to pan. Click a station to see its lines and connections.</p>' +
    '<div id="network-map" class="map" role="region" aria-label="Interactive Shanghai Metro map" aria-describedby="map-help" tabindex="0">' +
    '<div class="map-tiles" aria-hidden="true"></div><svg class="map-overlay" aria-hidden="true"></svg>' +
    '<div class="map-controls"><button type="button" data-map="in" aria-label="Zoom in">+</button>' +
    '<button type="button" data-map="out" aria-label="Zoom out">−</button>' +
    '<button type="button" data-map="fit">Fit map</button></div>' +
    '<span class="map-warning" hidden>The base map is unavailable. The metro network is still visible.</span>' +
    '<a class="map-credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a></div>') +
    panel("Lines and Transfers", "See which lines serve a station and find a route with the fewest transfers.",
      '<label class="field">Station<select id="network-station">' + stationSelect() + '</select></label>' +
      '<div id="station-detail"></div><hr class="divider">' +
      '<form id="route-form" class="route-form"><div class="form-row">' +
      '<label class="field">Origin<select name="from">' + stationSelect() + '</select></label>' +
      '<label class="field">Destination<select name="to">' + stationSelect() + '</select></label>' +
      '</div><button class="button primary" type="submit">Find route</button></form>' +
      '<div id="route-result"></div>') + "</div>";

  function detail(id, focus = false) {
    selectedStation = Number(id);
    const station = stationMap.get(selectedStation);
    if (!station) return;
    $("network-station").value = station.id;
    networkMap?.select(station.id, focus);
    const lines = (memberships.get(station.id) ?? []).map((lineId) =>
      badge(lineLabel(lineId, lineMap.get(lineId).name), lineId === 1 ? "red" : ""));
    const neighbors = currentEdges.flatMap(({a, b}) => a === station.id ? [b] : b === station.id ? [a] : []);
    $("station-detail").innerHTML = "<h3>" + esc(station.name) + '</h3><p class="muted">Station ID ' + station.id +
      " · " + station.lon.toFixed(4) + "°E / " + station.lat.toFixed(4) + "°N</p>" +
      '<div class="line-pills">' + lines.join("") + (lines.length > 1 ? badge("Transfer station", "green") : "") + "</div>" +
      table(["Adjacent stations", "Station ID"], neighbors.map((id) => [esc(stationMap.get(id).name), id]), "No adjacent stations on the selected line.") +
      '<p><button id="query-station" class="button">View station ridership</button></p>';
    $("query-station").onclick = () => { $("station").value = station.id; go("stations"); };
  }

  function mount(lineId = 0) {
    networkMap?.dispose();
    const visible = lineId ? new Set((lineStations.get(lineId) ?? []).map((item) => item.station_id)) : null;
    const mapStations = visible ? stations.filter((station) => visible.has(station.id)) : stations;
    currentEdges = railEdges(lineId);
    networkMap = createNetworkMap($("network-map"), mapStations, currentEdges, detail);
    detail((visible && mapStations.some((station) => station.id === selectedStation))
      ? selectedStation : mapStations[0]?.id);
  }

  $("network-line").onchange = (event) => mount(Number(event.target.value));
  $("network-station").onchange = (event) => detail(event.target.value, true);
  $("route-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    const result = $("route-result");
    result.innerHTML = '<p class="muted">Finding route…</p>';
    try {
      const route = await api("/api/route?from=" + data.get("from") + "&to=" + data.get("to"));
      const legs = route.legs.map((leg, index) => [
        index + 1, '<span class="line-swatch" style="background:' + esc(leg.color) + '"></span>' + esc(lineLabel(leg.line_id, leg.line_name)),
        esc(leg.stations[0].name), esc(leg.stations.at(-1).name), num(leg.stations.length - 1)
      ]);
      result.innerHTML = '<p class="route-summary">Route: ' + num(route.hops) + " stops, " +
        num(route.transfers) + " transfers</p>" +
        table(["Leg", "Line", "Origin", "Destination", "Stops"], legs);
    } catch (error) {
      result.innerHTML = '<p class="form-message">' + esc(error.message) + "</p>";
    }
  };
  mount();
}

function loginForm() {
  content.innerHTML = panel("Sign In", session.configured ? "Your role grants access to imports, publishing, or network maintenance." :
    "For first-time setup, run python app.py init-admin in the project directory.",
  '<p><a href="https://doi.org/10.6084/m9.figshare.33436675" target="_blank" rel="noopener">Download the revised MetroFlow dataset (May–August 2017)</a></p>' +
  '<form id="login-form" class="admin-form"><label class="field">Username<input type="text" name="username" value="admin" autocomplete="username" required></label>' +
  '<label class="field">Password<input type="password" name="password" autocomplete="current-password" required></label>' +
  '<p class="form-message" role="status"></p><button class="button primary">Sign in</button></form>');
  $("login-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      session = {...session, ...await api("/api/login", Object.fromEntries(new FormData(form)))};
      accountLabel();
      go("admin");
    } catch (error) {
      form.querySelector(".form-message").textContent = error.message;
    }
  };
}

function adminForm(action, title, fields) {
  return '<form class="network-form"><h3>' + title + '</h3><input type="hidden" name="action" value="' + action + '">' +
    '<div class="form-row">' + fields + '<button class="button">Save</button></div><p class="form-message" role="status"></p></form>';
}

const input = (name, label, type = "text", extra = "") => '<label class="field">' + label + '<input required name="' +
  name + '" type="' + type + '" ' + extra + "></label>";

async function renderAdmin(id) {
  if (!session.user) return loginForm();
  const can = (capability) => session.user.capabilities.includes(capability);
  const [{batches, aliases, network_log: log}, usersData] = await Promise.all([
    api("/api/batches"),
    session.admin ? api("/api/users") : Promise.resolve({users: []}),
  ]);
  if (id !== requestId) return;
  const batchRows = batches.map((b) => [
    b.status === "ready" && !b.demo ? '<label class="check"><input type="checkbox" name="batch" value="' + b.id + '"> #' + b.id + "</label>" : "#" + b.id,
    esc(b.filename), kindName(b.kind), fmtRange(b), num(b.rows),
    b.status === "ready" ? badge(b.demo ? "Demo" : "Passed", "green") : badge(b.errors + " errors", "red"),
    b.issues.length ? '<details><summary>View errors</summary>' + b.issues.map((e) => "<div>Line " + e.line + " · " + esc(e.message) + "</div>").join("") + "</details>" :
      b.audit ? "Reconciled · " + num(b.audit.stored_rows) + " rows / " + num(b.audit.stored_total) + " trips" : "—",
  ]);
  const usersPanel = session.admin ? panel("Users and Roles", "Administrators can create operator and reviewer accounts. Passwords must be at least 10 characters.",
    '<form id="user-form"><div class="form-row">' +
    input("username", "Username") +
    input("password", "Initial password", "password", 'minlength="10"') +
    '<label class="field">Role<select name="role"><option value="operator">Data operator</option>' +
    '<option value="reviewer">Release reviewer</option><option value="admin">Administrator</option></select></label>' +
    '<button class="button primary">Create user</button></div><p class="form-message" role="status"></p></form>' +
    table(["ID", "Username", "Role", "Status"], usersData.users.map((user) => [
      user.id, esc(user.username), esc({admin: "Administrator", operator: "Data operator", reviewer: "Release reviewer"}[user.role]),
      user.active ? badge("Active", "green") : badge("Disabled", "red")
    ]))) : "";
  content.innerHTML = '<div class="stack">' + panel("Published Ridership Dataset", "The revised MetroFlow dataset covers May 1 to August 31, 2017, in 10-minute intervals. Use the ZIP file to import entries and exits or OD trips separately.",
    '<a class="button" href="https://ndownloader.figshare.com/files/68207551" target="_blank" rel="noopener">Download MetroFlow.zip (about 1.13 GB)</a> ' +
    '<a href="https://doi.org/10.6084/m9.figshare.33436675" target="_blank" rel="noopener">Dataset and documentation</a>') +
    panel("1 · Upload and Validation", "Accepts CSV, CSV.GZ, and MetroFlow ZIP files with original field names. A batch can be published after all rows pass validation.",
    '<form id="import-form"><div class="form-row"><label class="field">Data type<select name="kind"><option value="station">Entries and exits</option><option value="od">OD trips</option></select></label>' +
    input("source", "Source or DOI", "text", 'value="' + catalog.sources.dataset + '"') +
    '<label class="field wide">Source file<input type="file" name="file" accept=".csv,.gz,.zip" required></label></div>' +
    '<div class="form-row">' + input("start", "Import start date", "date", 'value="2017-05-15"') +
    input("end", "Import end date", "date", 'value="2017-05-28"') +
    '<button class="button primary">Upload and validate</button></div>' +
    '<p class="subtitle">Choose a single day or a continuous range. Import large files locally. After validation, select a batch to publish.</p>' +
    '<p><a href="/api/template?kind=station">Download entry and exit template</a> · <a href="/api/template?kind=od">Download OD template</a></p>' +
    '<progress id="upload-progress" max="100" hidden></progress><p class="form-message" role="status"></p></form>') +
    panel("2 · Batch Review and Publishing", "A new batch replaces the full day for the same data type. Check date coverage and record counts before publishing. Selected batches of the same type cannot overlap.",
      '<form id="publish-form">' + table(["Select", "File", "Type", "Date", "Records", "Validation", "Issues"], batchRows) +
      '<div class="form-row">' + input("label", "New release name", "text", 'maxlength="100" placeholder="e.g. MetroFlow Corrected v1"') +
      '<button class="button primary">Publish release</button></div><p class="form-message" role="status"></p></form>') +
    panel("3 · Network and Calendar Maintenance", "Station IDs link to historical ridership. Register aliases for source codes before retrying a batch rejected for unknown stations.",
      adminForm("station", "Add or update station", input("id", "Station ID", "number", 'min="1"') + input("name", "Station name") +
        input("lon", "Longitude", "number", 'min="-180" max="180" step="any"') + input("lat", "Latitude", "number", 'min="-90" max="90" step="any"')) +
      adminForm("edge", "Edit connections", input("a", "Station A", "number", 'min="1"') + input("b", "Station B", "number", 'min="1"') +
        '<label class="check"><input type="checkbox" name="remove"> Remove connection</label>') +
      adminForm("alias", "Add or update station alias", input("code", "Source code") + input("id", "Canonical station ID", "number", 'min="1"')) +
      adminForm("calendar", "Edit workday calendar", input("start", "Start date", "date") + input("end", "End date", "date") +
        '<label class="field">Day type<select name="workday"><option value="1">Workday</option><option value="0">Non-workday</option></select></label>') +
      '<h3>Station Aliases</h3>' + table(["Source code", "Canonical station ID"], aliases.map((r) => [esc(r.code), r.station_id]), "No aliases yet.") +
      '<h3>Recent Changes</h3>' + table(["Time (UTC)", "Action"], log.map((r) => [esc(r.created), esc(r.detail)]), "No maintenance records yet.")) +
    usersPanel + "</div>";
  if (can("import")) $("import-form").onsubmit = upload;
  else $("import-form").closest(".panel").remove();
  if (can("publish")) $("publish-form").onsubmit = publishVersion;
  else $("publish-form").closest(".panel").remove();
  if (can("network")) content.querySelectorAll(".network-form").forEach((form) => { form.onsubmit = saveNetwork; });
  else content.querySelectorAll(".network-form").forEach((form) => form.remove());
  if (session.admin) {
    $("user-form").onsubmit = async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      try {
        await api("/api/users", Object.fromEntries(new FormData(form)));
        await go("admin");
        notice("User created.", "success");
      } catch (error) {
        form.querySelector(".form-message").textContent = error.message;
      }
    };
  }
}

function upload(event) {
  event.preventDefault();
  if (uploading) return;
  const form = event.currentTarget;
  const data = new FormData(form);
  const file = data.get("file");
  const msg = form.querySelector(".form-message");
  const progress = $("upload-progress");
  const button = form.querySelector("button");
  const xhr = new XMLHttpRequest();
  if (data.get("start") > data.get("end")) {
    msg.textContent = "The start date must be on or before the end date.";
    return;
  }
  const params = new URLSearchParams({kind: data.get("kind"), source: data.get("source"),
    start: data.get("start"), end: data.get("end")});
  uploading = true;
  button.disabled = true;
  progress.hidden = false;
  progress.value = 0;
  msg.textContent = "Uploading…";
  xhr.open("POST", "/api/import?" + params);
  xhr.setRequestHeader("X-Metro-Request", "1");
  xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
  xhr.responseType = "json";
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) progress.value = 100 * e.loaded / e.total; };
  xhr.upload.onload = () => { progress.removeAttribute("value"); msg.textContent = "Upload complete. Validating and saving records…"; };
  xhr.onload = async () => {
    uploading = false;
    button.disabled = false;
    progress.hidden = true;
    const r = xhr.response;
    if (xhr.status !== 200 || !r) {
      if (page === "admin") notice(r?.error ?? "Upload failed.", "error");
      return;
    }
    if (page === "admin") {
      await refreshCatalog();
      await go("admin");
      notice(r.status === "ready" ? "Batch #" + r.id + " passed validation and is ready to publish." :
        "Batch #" + r.id + " was rejected. Review the issues, correct the file, and upload it again.", r.status === "ready" ? "success" : "error");
    }
  };
  xhr.onerror = () => {
    uploading = false; button.disabled = false; progress.hidden = true; msg.textContent = "Connection interrupted. Try again.";
  };
  xhr.send(file);
}

async function publishVersion(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const msg = form.querySelector(".form-message");
  const button = form.querySelector("button");
  const batches = data.getAll("batch").map(Number);
  if (!batches.length) { msg.textContent = "Select at least one validated batch."; return; }
  button.disabled = true;
  try {
    const result = await api("/api/publish", {label: data.get("label"), batches});
    await refreshCatalog(result.version);
    await go("versions");
    notice("Release #" + result.version + " published.", "success");
  } catch (error) {
    msg.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

async function saveNetwork(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const msg = form.querySelector(".form-message");
  try {
    await api("/api/network", Object.fromEntries(new FormData(form)));
    await refreshCatalog();
    if (page === "admin") {
      await go("admin");
      notice("Network or calendar updated.", "success");
    }
  } catch (error) {
    msg.textContent = error.message;
  }
}

async function go(next) {
  networkMap?.dispose();
  networkMap = undefined;
  const id = ++requestId;
  page = next;
  const [tab, title, description] = pages[page];
  $("crumb").textContent = tab;
  $("page-title").textContent = title;
  $("page-description").textContent = description;
  document.querySelectorAll("#nav button").forEach((button) => {
    const active = button.dataset.tab === page;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page"); else button.removeAttribute("aria-current");
  });
  notice("");
  const version = catalog.versions.find((v) => v.id === Number($("version").value));
  filters.hidden = !version || ["network", "admin"].includes(page);
  content.innerHTML = '<div class="panel empty">Loading data…</div>';
  try {
    if (page === "network") return renderNetwork();
    if (page === "admin") return await renderAdmin(id);
    if (!version) {
      if (page === "versions") return renderVersions();
      content.innerHTML = '<div class="panel empty">No releases yet. Use Import and Maintenance to upload and publish ridership data.</div>';
      return;
    }
    const params = new URLSearchParams(new FormData(filters));
    if (page === "od") params.set("od", "1");
    const [data, peak, heatmap] = page === "od"
      ? await Promise.all([api("/api/query?" + params), api("/api/peak?" + params),
          api("/api/heatmap?" + params)])
      : [await api("/api/query?" + params), null, null];
    if (id !== requestId) return;
    if (version.demo) notice("Demo data. Stations and the workday calendar come from MetroFlow. Ridership values are simulated.");
    else if (isProcessed(version)) {
      notice("This release includes estimates for low-coverage dates and smoothed outliers.");
    } else if (data.low_coverage.length) {
      notice("This date range includes low-coverage days: " + data.low_coverage.join(", ") + ".");
    }
    if (page === "od") renderOD(data, peak, heatmap);
    else ({overview: renderOverview, stations: renderStations, versions: renderVersions})[page](data);
  } catch (error) {
    if (id === requestId) {
      notice(error.message, "error");
      content.innerHTML = '<div class="panel empty">The query could not be completed.</div>';
    }
  }
}

function accountLabel() {
  const roles = {admin: "Administrator", operator: "Data operator", reviewer: "Release reviewer"};
  $("account-label").textContent = session.user
    ? session.user.username + " · " + roles[session.user.role] + " · Sign out"
    : "Guest · Sign in";
}

async function boot() {
  [, session] = await Promise.all([refreshCatalog(), api("/api/session")]);
  accountLabel();
  $("nav").onclick = (e) => { const tab = e.target.closest("[data-tab]")?.dataset.tab; if (tab) go(tab); };
  $("account").onclick = async () => {
    if (!session.user) return go("admin");
    try { session = {...session, ...await api("/api/logout", {})}; accountLabel(); await go("overview"); }
    catch (error) { notice(error.message, "error"); }
  };
  $("version").onchange = () => { versionChanged(); go(page); };
  filters.onsubmit = (e) => { e.preventDefault(); go(page); };
  go("overview");
}

boot().catch((error) => { notice(error.message, "error"); content.innerHTML = '<div class="panel empty">Could not load MetroFlow.</div>'; });
