"use strict";

const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[c]);
const num = (value) => value == null ? "—" : new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 0}).format(value);
const clock = (minute) => [Math.floor(minute / 60), minute % 60].map((n) => String(n).padStart(2, "0")).join(":");
const kindName = (kind) => kind === "station" ? "进出站" : "OD 客流";
const content = $("content");
const filters = $("filters");
const pages = {
  overview: ["客流总览", "上海轨道交通客流总览", "查询全网进出站趋势、站点客流和工作日差异。"],
  stations: ["车站排行", "车站客流排行", "按进站与出站人次之和排序，查看所选时段内的繁忙车站。"],
  od: ["OD 分析", "热门起讫站对", "按出发站到到达站的客流人次汇总，比较出行方向。"],
  network: ["轨道线网", "上海地铁线网", "在上海地图上查看 2017 年的 MetroFlow 站点与邻接关系。"],
  versions: ["版本与溯源", "版本发布与数据溯源", "查看历史发布版本及对应源文件、导入批次和校验值。"],
  admin: ["导入与维护", "数据导入与线网维护", "上传统一模板，检查异常，发布数据版本并维护站点匹配。"],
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
  if (!response.ok) throw new Error(result.error ?? "请求失败");
  return result;
}

const empty = (message) => '<div class="empty">' + esc(message) + "</div>";
const panel = (title, subtitle, body) => '<section class="panel"><h2>' + esc(title) + '</h2><p class="subtitle">' +
  esc(subtitle) + "</p>" + body + "</section>";
const table = (headers, records, message = "当前范围没有数据。") => records.length ?
  '<div class="table-scroll"><table><thead><tr>' + headers.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" + records.map((r) => "<tr>" + r.map((cell) => "<td>" + cell + "</td>").join("") + "</tr>").join("") +
    "</tbody></table></div>" : empty(message);
const badge = (label, color = "") => '<span class="pill ' + color + '">' + esc(label) + "</span>";
const fmtRange = (r) => r.start ? r.start + " ～ " + r.end : "—";
const stationOptions = () => catalog.stations.map((s) => '<option value="' + s.id + '">' + esc(s.name) + " · " + s.id + "</option>").join("");

function notice(text, type = "") {
  $("notice").innerHTML = text ? '<div class="banner ' + type + '">' + esc(text) + "</div>" : "";
}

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
  $("version").innerHTML = catalog.versions.map((v) => '<option value="' + v.id + '">' + esc(v.label) + "</option>").join("");
  $("station").innerHTML = '<option value="0">全网车站</option>' + stationOptions();
  if (station) $("station").value = station;
  if (catalog.versions.some((v) => v.id === version)) $("version").value = version;
  if (!version || preferred || !$("start").value) versionChanged();
}

function chart(points, tick, label) {
  if (!points.length) return empty("当前筛选条件下没有进出站数据。");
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
        color + '"><title>' + esc(tick(p)) + " · " + (j ? "出站 " : "进站 ") + num(p[key]) + "</title></circle>").join("");
  }).join("");
  return '<div class="legend"><span><i></i>进站</span><span><i class="mint"></i>出站</span></div>' +
    '<svg class="chart" role="img" aria-label="' + esc(label) + '" viewBox="0 0 ' + width + ' 220"><defs><linearGradient id="flow-fill" x2="0" y2="1"><stop stop-color="#a784f8" stop-opacity=".27"/><stop offset="1" stop-color="#a784f8" stop-opacity=".02"/></linearGradient></defs>' +
    grid + lines + ticks + "</svg>";
}

function bars(items, name, value, tint = () => "") {
  if (!items.length) return empty("当前筛选条件下没有记录。");
  const max = Math.max(1, ...items.map(value));
  return items.map((item) => '<div class="bar-row"><header><strong>' + esc(name(item)) + '</strong><span>' +
    num(value(item)) + '</span></header><div class="bar-track"><span class="' + tint(item) + '" style="width:' +
    (100 * value(item) / max) + '%"></span></div></div>').join("");
}

function renderOverview(data) {
  const total = (key) => data.trend.length ? data.trend.reduce((sum, d) => sum + d[key], 0) : null;
  const metrics = [
    ["enter", "累计进站", total("entries"), "人次 · 当前筛选"],
    ["exit", "累计出站", total("exits"), "人次 · 当前筛选"],
    ["calendar", "客流覆盖", data.trend.length, "有记录的日期"],
    ["map", "线网车站", catalog.stations.length, "历史网络 · 当前站点目录"],
  ];
  const cards = metrics.map(([glyph, title, value, caption]) => '<div class="panel kpi"><div class="metric-icon">' +
    icon(glyph) + "</div><small>" + title + "</small><strong>" + num(value) + "</strong><span>" + caption + "</span></div>").join("");
  const groups = data.comparison.map((r) => [r.workday ? "工作日" : "非工作日", num(r.days), num(r.entries), num(r.exits)]);
  const comparison = table(["日期类型", "覆盖天数", "日均进站", "日均出站"], groups);
  content.innerHTML = '<div class="kpis">' + cards + '</div><div class="panels">' +
    panel("日度客流趋势", "按上海本地日期汇总 · 人次", chart(data.trend, (r) => r.day.slice(5), "日度进出站趋势")) +
    panel("繁忙车站 TOP 5", "按进站与出站合计排序 · 人次", bars(data.ranking.slice(0, 5), (r) => r.name, (r) => r.entries + r.exits)) +
    '</div><div class="panels">' +
    panel("10 分钟客流分布", "同一开始时刻跨日加总 · 人次", chart(data.profile, (r) => clock(r.minute), "10 分钟进出站分布").replaceAll("flow-fill", "profile-fill")) +
    panel("工作日与非工作日", "按官方工作日日历分类，日均分母为该类实际有记录的天数。", comparison) + "</div>";
}

function renderStations(data) {
  const records = data.ranking.map((r, i) => [i + 1, esc(r.name), r.id, num(r.entries), num(r.exits), num(r.entries + r.exits)]);
  content.innerHTML = panel("车站客流 TOP 20", "所选版本、日期和时段内累计的人次。",
    table(["排名", "车站", "站点 ID", "进站", "出站", "合计"], records));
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
    context.font = "600 16px Microsoft YaHei, sans-serif";
    context.fillText(period.label + " OD 热力图", left, 32);
    context.fillStyle = "#716a80";
    context.font = "12px Microsoft YaHei, sans-serif";
    context.fillText(period.start + " 至 " + period.end + " · 合计 " + num(period.total_trips) +
      " 人次 · " + num(period.nonzero_cells) + " 个有向站对", left, 54);
    context.fillText("横轴：到达站　纵轴：出发站　颜色为对数客流", left, 76);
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
    context.font = "10px Microsoft YaHei, sans-serif";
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
    context.font = "600 12px Microsoft YaHei, sans-serif";
    context.fillText("高频", width - right - 70, 54);
    context.fillStyle = "rgba(117,75,225,0.9)";
    context.fillRect(width - right - 40, 42, 36, 14);
    status.textContent = period.label + " · " + (period.source === "summary" ? "版本汇总" :
      period.source === "daily" ? "日期汇总" : "明细计算") + (selected == null ? "" :
      " · 已高亮 " + heatmap.stations[selected].name);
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
      esc(heatmap.stations[hit.col].name) + "</strong><span>" + num(trips) + " 人次</span>";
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
    const heatmapMarkup = heatmap ? panel("OD 热力图",
      "横轴为到达站，纵轴为出发站；颜色采用对数刻度，点击矩阵可高亮一个车站的相关流向。",
      '<div class="heatmap-toolbar"><button type="button" data-heat-period="morning">早高峰</button>' +
      '<button type="button" data-heat-period="evening">晚高峰</button><span class="heatmap-status"></span></div>' +
      '<div class="heatmap-frame"><canvas aria-label="早晚高峰 OD 热力图"></canvas>' +
      '<div class="heatmap-tooltip" hidden></div></div>').replace(
        '<section class="panel">', '<section class="panel" id="od-heatmap">') : "";
    const periodPanels = periods.map((period) => panel(
      period.label + "双向站对 TOP 8",
      period.start + " 至 " + period.end + "，双向合计 " + num(period.total_trips) +
        " 人次，共 " + num(period.pair_count) + " 对车站",
      bars(period.top_pairs.slice(0, 8), (r) => r.a_name + " 至 " + r.b_name,
        (r) => r.total, () => period.key === "morning" ? "" : "mint")
    )).join("");
    const pairRecords = periods.flatMap((period) => period.top_pairs.slice(0, 10).map((r, i) => [
      i + 1, esc(period.label), esc(r.a_name + " 至 " + r.b_name), num(r.forward), num(r.reverse),
      num(r.total), num(r.imbalance)
    ]));
    const netRecords = periods.flatMap((period) =>
      [...period.net_in.slice(0, 5), ...period.net_out.slice(0, 5)].map((r) => [
        esc(period.label), esc(r.name), num(r.inbound), num(r.outbound),
        r.net > 0 ? badge("净流入 " + num(r.net), "green") : badge("净流出 " + num(-r.net))
      ])
    );
    content.innerHTML = heatmapMarkup + '<div class="panels">' + periodPanels + "</div>" +
      '<div class="panels">' + panel("双向 OD 对比", "同一对车站按两个方向合并，方向差为两侧客流差值。",
        table(["排名", "时段", "站对", "正向", "反向", "双向合计", "方向差"], pairRecords)) +
      panel("高峰净流向", "净流入为到达本站客流减去从本站出发客流，显示两个方向各自前 5 名。",
        table(["时段", "车站", "流入", "流出", "净流向"], netRecords)) + "</div>" +
      '<div class="panels">' + panel("OD 站对 TOP 20", "按方向汇总，同一对车站的两个方向分别计算。",
        table(["排名", "出发站", "到达站", "人次"],
          data.od.map((r, i) => [i + 1, esc(r.origin), esc(r.destination), num(r.trips)]))) +
      panel("热门方向 TOP 8", "按已发布 OD 数据汇总。",
        bars(data.od.slice(0, 8), (r) => r.origin + " 至 " + r.destination,
          (r) => r.trips, () => "mint")) + "</div>";
    renderODHeatmap(heatmap);
    return;
  }
  const names = (r) => r.origin + " → " + r.destination;
  const records = data.od.map((r, i) => [i + 1, esc(r.origin), esc(r.destination), num(r.trips)]);
  const version = catalog.versions.find((v) => v.id === Number($("version").value));
  const coverage = version?.od_start ? "本版本 OD 覆盖 " + version.od_start + " ～ " + version.od_end + "。" : "本版本尚未发布 OD 数据。";
  content.innerHTML = '<div class="panels">' + panel("OD 站对 TOP 20", "按方向汇总，同一对车站的两个方向分别计算。",
    '<p class="subtitle">' + esc(coverage) + '</p>' + table(["排名", "出发站", "到达站", "人次"], records)) + panel("热门方向 TOP 8", "按已发布 OD 数据汇总。",
    bars(data.od.slice(0, 8), names, (r) => r.trips, () => "mint")) + "</div>";
}

function renderVersions(data) {
  const versions = catalog.versions.map((r) => [esc(r.label), r.demo ? badge("演示") : badge("正式", "green"),
    "进出站 " + (r.station_start ? r.station_start + " ～ " + r.station_end : "暂无") +
    "<br>OD " + (r.od_start ? r.od_start + " ～ " + r.od_end : "暂无"), num(r.days), esc(r.created + " UTC")]);
  const lineage = data?.lineage.map((r) => ["#" + r.id, kindName(r.kind), esc(r.filename),
    '<span class="source-text">' + esc(r.source) + "</span>", fmtRange(r) + " · " + r.days + " 天", "<code>" + esc(r.sha256) + "</code>"]) ?? [];
  content.innerHTML = '<div class="stack">' + panel("发布历史", "正式版本按数据类型和自然日继承或替换批次，已发布快照可重新查询。",
    table(["版本", "环境", "覆盖日期", "覆盖天数", "发布时间"], versions)) +
    panel("查询范围的分区来源", "按所选日期及日历条件列出版本的来源文件。时刻和车站筛选在分区内生效。",
      table(["批次", "类型", "原始文件", "来源", "日期覆盖", "SHA-256"], lineage)) +
    panel("数据参考", "客流采用修正版；站点与工作日日历来自项目仓库。",
      '<a href="' + catalog.sources.paper + '" target="_blank" rel="noopener">Scientific Data 论文</a> · <a href="' +
      catalog.sources.github + '" target="_blank" rel="noopener">GitHub 元数据</a> · <a href="' + catalog.sources.dataset +
      '" target="_blank" rel="noopener">Figshare 修正版</a>') + "</div>";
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
  content.innerHTML = '<div class="panels network-panels">' + panel("上海线网地图", num(stations.length) + " 个站点 · " + num(catalog.edges.length) + " 条邻接连接",
    '<p class="map-help" id="map-help">滚轮或双指缩放，拖动平移。放大后显示更多站名，点击站点查看详情。</p>' +
    '<div id="network-map" class="map" role="region" aria-label="上海地铁交互地图" aria-describedby="map-help" tabindex="0">' +
    '<div class="map-tiles" aria-hidden="true"></div><svg class="map-overlay" aria-hidden="true"></svg>' +
    '<div class="map-controls"><button type="button" data-map="in" aria-label="放大">+</button>' +
    '<button type="button" data-map="out" aria-label="缩小">−</button>' +
    '<button type="button" data-map="fit">全网</button></div>' +
    '<span class="map-warning" hidden>底图暂时无法加载，仍可查看线网。</span>' +
    '<a class="map-credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a></div>') +
    panel("站点详情", "通过地图或下拉列表选择车站。",
    '<label class="field">车站<select id="network-station">' + stationOptions() + '</select></label><div id="station-detail"></div>') + "</div>";
  function show(id, focus = false) {
    selectedStation = Number(id);
    const s = map.get(selectedStation);
    if (!s) return;
    $("network-station").value = s.id;
    networkMap.select(s.id, focus);
    const neighbors = catalog.edges.flatMap(({a, b}) => a === s.id ? [b] : b === s.id ? [a] : []);
    $("station-detail").innerHTML = "<h3>" + esc(s.name) + '</h3><p class="muted">站点 ID ' + s.id + " · " +
      s.lon.toFixed(4) + "°E / " + s.lat.toFixed(4) + "°N</p>" +
      table(["邻接车站", "站点 ID"], neighbors.map((id) => [esc(map.get(id).name), id]), "无邻接记录。") +
      '<p><button id="query-station" class="button">查询本站客流</button></p>';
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
  content.innerHTML = '<div class="panels network-panels">' + panel("上海线网地图",
    num(stations.length) + " 个车站 · 14 条线路 · 55 个换乘站",
    '<label class="field">线路筛选<select id="network-line"><option value="0">全部线路</option>' +
      catalog.lines.map((line) => '<option value="' + line.id + '">' + esc(line.name) +
        " · " + line.station_count + " 站</option>").join("") + "</select></label>" +
    '<p class="map-help" id="map-help">滚轮或双指缩放，拖动平移。点击站点查看线路和邻接关系。</p>' +
    '<div id="network-map" class="map" role="region" aria-label="上海地铁交互地图" aria-describedby="map-help" tabindex="0">' +
    '<div class="map-tiles" aria-hidden="true"></div><svg class="map-overlay" aria-hidden="true"></svg>' +
    '<div class="map-controls"><button type="button" data-map="in" aria-label="放大">+</button>' +
    '<button type="button" data-map="out" aria-label="缩小">−</button>' +
    '<button type="button" data-map="fit">全网</button></div>' +
    '<span class="map-warning" hidden>底图暂时无法加载，仍可查看线网。</span>' +
    '<a class="map-credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a></div>') +
    panel("线路与换乘", "查看站点所属线路，并查询两个车站之间换乘次数最少的路径。",
      '<label class="field">车站<select id="network-station">' + stationSelect() + '</select></label>' +
      '<div id="station-detail"></div><hr class="divider">' +
      '<form id="route-form" class="route-form"><div class="form-row">' +
      '<label class="field">起点<select name="from">' + stationSelect() + '</select></label>' +
      '<label class="field">终点<select name="to">' + stationSelect() + '</select></label>' +
      '</div><button class="button primary" type="submit">计算换乘路径</button></form>' +
      '<div id="route-result"></div>') + "</div>";

  function detail(id, focus = false) {
    selectedStation = Number(id);
    const station = stationMap.get(selectedStation);
    if (!station) return;
    $("network-station").value = station.id;
    networkMap?.select(station.id, focus);
    const lines = (memberships.get(station.id) ?? []).map((lineId) =>
      badge(lineMap.get(lineId).name, lineId === 1 ? "red" : ""));
    const neighbors = currentEdges.flatMap(({a, b}) => a === station.id ? [b] : b === station.id ? [a] : []);
    $("station-detail").innerHTML = "<h3>" + esc(station.name) + '</h3><p class="muted">站点 ID ' + station.id +
      " · " + station.lon.toFixed(4) + "°E / " + station.lat.toFixed(4) + "°N</p>" +
      '<div class="line-pills">' + lines.join("") + (lines.length > 1 ? badge("换乘站", "green") : "") + "</div>" +
      table(["邻接车站", "站点 ID"], neighbors.map((id) => [esc(stationMap.get(id).name), id]), "当前线路无邻接记录。") +
      '<p><button id="query-station" class="button">查询本站客流</button></p>';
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
    result.innerHTML = '<p class="muted">正在计算路径…</p>';
    try {
      const route = await api("/api/route?from=" + data.get("from") + "&to=" + data.get("to"));
      const legs = route.legs.map((leg, index) => [
        index + 1, '<span class="line-swatch" style="background:' + esc(leg.color) + '"></span>' + esc(leg.line_name),
        esc(leg.stations[0].name), esc(leg.stations.at(-1).name), num(leg.stations.length - 1)
      ]);
      result.innerHTML = '<p class="route-summary">全程 ' + num(route.hops) + " 站，" +
        num(route.transfers) + " 次换乘</p>" +
        table(["段", "线路", "起点", "终点", "站数"], legs);
    } catch (error) {
      result.innerHTML = '<p class="form-message">' + esc(error.message) + "</p>";
    }
  };
  mount();
}

function loginForm() {
  content.innerHTML = panel("用户登录", session.configured ? "按账号角色获得导入、发布或线网维护权限。" :
    "首次使用请在项目目录运行 python app.py init-admin，设置密码后即可登录。",
  '<p><a href="https://doi.org/10.6084/m9.figshare.33436675" target="_blank" rel="noopener">下载正式 MetroFlow 修正版（2017 年 5—8 月）</a></p>' +
  '<form id="login-form" class="admin-form"><label class="field">用户名<input type="text" name="username" value="admin" autocomplete="username" required></label>' +
  '<label class="field">密码<input type="password" name="password" autocomplete="current-password" required></label>' +
  '<p class="form-message" role="status"></p><button class="button primary">登录</button></form>');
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
    '<div class="form-row">' + fields + '<button class="button">保存</button></div><p class="form-message" role="status"></p></form>';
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
    b.status === "ready" ? badge(b.demo ? "演示" : "通过", "green") : badge(b.errors + " 项错误", "red"),
    b.issues.length ? '<details><summary>查看错误</summary>' + b.issues.map((e) => "<div>第 " + e.line + " 行 · " + esc(e.message) + "</div>").join("") + "</details>" :
      b.audit ? "对账通过 · " + num(b.audit.stored_rows) + " 行 / " + num(b.audit.stored_total) + " 人次" : "—",
  ]);
  const usersPanel = session.admin ? panel("用户与角色", "管理员可创建操作员和发布审核员，密码至少 10 位。",
    '<form id="user-form"><div class="form-row">' +
    input("username", "用户名") +
    input("password", "初始密码", "password", 'minlength="10"') +
    '<label class="field">角色<select name="role"><option value="operator">数据操作员</option>' +
    '<option value="reviewer">发布审核员</option><option value="admin">管理员</option></select></label>' +
    '<button class="button primary">创建用户</button></div><p class="form-message" role="status"></p></form>' +
    table(["ID", "用户名", "角色", "状态"], usersData.users.map((user) => [
      user.id, esc(user.username), esc({admin: "管理员", operator: "数据操作员", reviewer: "发布审核员"}[user.role]),
      user.active ? badge("启用", "green") : badge("停用", "red")
    ]))) : "";
  content.innerHTML = '<div class="stack">' + panel("正式客流数据", "MetroFlow 修正版覆盖 2017-05-01 至 2017-08-31，10 分钟粒度。下载后可直接选择 ZIP，分别导入进出站和 OD。",
    '<a class="button" href="https://ndownloader.figshare.com/files/68207551" target="_blank" rel="noopener">下载 MetroFlow.zip（约 1.13 GB）</a> ' +
    '<a href="https://doi.org/10.6084/m9.figshare.33436675" target="_blank" rel="noopener">数据发布页与说明</a>') +
    panel("1 · 上传与质量检查", "支持 CSV、CSV.GZ、MetroFlow ZIP 及原始字段。全部行通过后才允许发布。",
    '<form id="import-form"><div class="form-row"><label class="field">数据类型<select name="kind"><option value="station">进出站</option><option value="od">OD 客流</option></select></label>' +
    input("source", "来源或 DOI", "text", 'value="' + catalog.sources.dataset + '"') +
    '<label class="field wide">原始文件<input type="file" name="file" accept=".csv,.gz,.zip" required></label></div>' +
    '<div class="form-row">' + input("start", "导入开始日期", "date", 'value="2017-05-15"') +
    input("end", "导入结束日期", "date", 'value="2017-05-28"') +
    '<button class="button primary">上传并审核</button></div>' +
    '<p class="subtitle">可选单日或任意连续日期。大文件建议在本地平台导入，审核完成后选择批次发布，查询页会自动显示新版本的日期范围。</p>' +
    '<p><a href="/api/template?kind=station">下载进出站模板</a> · <a href="/api/template?kind=od">下载 OD 模板</a></p>' +
    '<progress id="upload-progress" max="100" hidden></progress><p class="form-message" role="status"></p></form>') +
    panel("2 · 审核批次与发布", "同类型、同日期的新版批次会替换该日整天数据。发布前请核对覆盖范围与记录数。选择多个批次时不能有同类日期重叠。",
      '<form id="publish-form">' + table(["选择批次", "文件", "类型", "日期", "记录数", "审核结果", "异常明细"], batchRows) +
      '<div class="form-row">' + input("label", "新版本名称", "text", 'maxlength="100" placeholder="例如 MetroFlow Corrected v1"') +
      '<button class="button primary">发布版本</button></div><p class="form-message" role="status"></p></form>') +
    panel("3 · 线网及日历维护", "站点 ID 用于关联历史客流。可登记来源编码别名，随后重传因未知车站被拒绝的批次。",
      adminForm("station", "新增或更新站点", input("id", "站点 ID", "number", 'min="1"') + input("name", "站名") +
        input("lon", "经度", "number", 'min="-180" max="180" step="any"') + input("lat", "纬度", "number", 'min="-90" max="90" step="any"')) +
      adminForm("edge", "维护邻接关系", input("a", "站点 A", "number", 'min="1"') + input("b", "站点 B", "number", 'min="1"') +
        '<label class="check"><input type="checkbox" name="remove"> 删除连接</label>') +
      adminForm("alias", "添加或修正站点别名", input("code", "来源编码") + input("id", "正式站点 ID", "number", 'min="1"')) +
      adminForm("calendar", "配置工作日历", input("start", "开始日期", "date") + input("end", "结束日期", "date") +
        '<label class="field">日期类型<select name="workday"><option value="1">工作日</option><option value="0">非工作日</option></select></label>') +
      '<h3>站点别名</h3>' + table(["来源编码", "正式站点 ID"], aliases.map((r) => [esc(r.code), r.station_id]), "暂无别名。") +
      '<h3>最近维护记录</h3>' + table(["时间（UTC）", "操作"], log.map((r) => [esc(r.created), esc(r.detail)]), "暂无维护记录。")) +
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
        notice("用户已创建。", "success");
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
    msg.textContent = "开始日期不能晚于结束日期。";
    return;
  }
  const params = new URLSearchParams({kind: data.get("kind"), source: data.get("source"),
    start: data.get("start"), end: data.get("end")});
  uploading = true;
  button.disabled = true;
  progress.hidden = false;
  progress.value = 0;
  msg.textContent = "正在上传…";
  xhr.open("POST", "/api/import?" + params);
  xhr.setRequestHeader("X-Metro-Request", "1");
  xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
  xhr.responseType = "json";
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) progress.value = 100 * e.loaded / e.total; };
  xhr.upload.onload = () => { progress.removeAttribute("value"); msg.textContent = "文件已上传，正在逐行检查并写入数据库…"; };
  xhr.onload = async () => {
    uploading = false;
    button.disabled = false;
    progress.hidden = true;
    const r = xhr.response;
    if (xhr.status !== 200 || !r) {
      if (page === "admin") notice(r?.error ?? "上传失败。", "error");
      return;
    }
    if (page === "admin") {
      await refreshCatalog();
      await go("admin");
      notice(r.status === "ready" ? "批次 #" + r.id + " 通过审核，可选择发布。" :
        "批次 #" + r.id + " 被拒绝。请查看异常明细，修正后重传。", r.status === "ready" ? "success" : "error");
    }
  };
  xhr.onerror = () => {
    uploading = false; button.disabled = false; progress.hidden = true; msg.textContent = "连接中断，请重试。";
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
  if (!batches.length) { msg.textContent = "请至少选择一个审核通过的批次。"; return; }
  button.disabled = true;
  try {
    const result = await api("/api/publish", {label: data.get("label"), batches});
    await refreshCatalog(result.version);
    await go("versions");
    notice("版本 #" + result.version + " 已发布。", "success");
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
      notice("线网或日历已更新。", "success");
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
  content.innerHTML = '<div class="panel empty">正在读取数据库…</div>';
  try {
    if (page === "network") return renderNetwork();
    if (page === "admin") return await renderAdmin(id);
    if (!version) {
      if (page === "versions") return renderVersions();
      content.innerHTML = '<div class="panel empty">当前没有发布版本，请在“导入与维护”中上传并发布客流数据。</div>';
      return;
    }
    const params = new URLSearchParams(new FormData(filters));
    if (page === "od") params.set("od", "1");
    const [data, peak, heatmap] = page === "od"
      ? await Promise.all([api("/api/query?" + params), api("/api/peak?" + params),
          api("/api/heatmap?" + params)])
      : [await api("/api/query?" + params), null, null];
    if (id !== requestId) return;
    if (version.demo) notice("演示数据 · 站点与工作日日历来自 MetroFlow，图表中的客流为模拟值。");
    else if (data.low_coverage.length) notice("所选日期包含论文标记的缺数日 " + data.low_coverage.join("、") + "。可在“更多筛选”中排除。");
    if (page === "od") renderOD(data, peak, heatmap);
    else ({overview: renderOverview, stations: renderStations, versions: renderVersions})[page](data);
  } catch (error) {
    if (id === requestId) {
      notice(error.message, "error");
      content.innerHTML = '<div class="panel empty">查询未完成。</div>';
    }
  }
}

function accountLabel() {
  const roles = {admin: "管理员", operator: "数据操作员", reviewer: "发布审核员"};
  $("account-label").textContent = session.user
    ? session.user.username + " · " + roles[session.user.role] + " · 退出"
    : "访客 · 登录";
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

boot().catch((error) => { notice(error.message, "error"); content.innerHTML = '<div class="panel empty">平台启动失败。</div>'; });
