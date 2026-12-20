// Client-side report for one location: /check/?lat=..&lon=..&label=..
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { latLngToCell, cellToParent, gridDisk, gridRingUnsafe, cellToLatLng, cellToBoundary } from "h3-js";
import {
  RADIUS_MILES,
  MONTHS,
  circlePolygon,
  distanceMiles,
  distanceToTrackMiles,
  percent,
  perYear,
  ratingColor,
  ratingLabel,
} from "../lib/geo.js";
import { url } from "../lib/paths.js";

const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
// Bundlers don't find MapLibre's web worker on their own; point at it.
maplibregl.setWorkerUrl(workerUrl);
const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else node.setAttribute(k, v);
  }
  for (const child of children) node.append(child instanceof Node ? child : String(child));
  return node;
}

async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) return null;
  return res.json();
}

function nearestCell(cells, lat, lon, resolution) {
  const cell = latLngToCell(lat, lon, resolution);
  if (cells[cell]) return cell;
  for (const k of [1, 2]) {
    let ring;
    try {
      ring = gridRingUnsafe(cell, k);
    } catch {
      ring = gridDisk(cell, k);
    }
    const hits = ring.filter((c) => cells[c]);
    if (hits.length) {
      return hits.sort((a, b) => {
        const [alat, alon] = cellToLatLng(a);
        const [blat, blon] = cellToLatLng(b);
        return distanceMiles(lat, lon, alat, alon) - distanceMiles(lat, lon, blat, blon);
      })[0];
    }
  }
  return null;
}

async function loadCells(lat, lon, resolution) {
  // Cells live in res-2 shards; load the shard for this point and its neighbors
  // so cells just across a shard edge are found too.
  const home = cellToParent(latLngToCell(lat, lon, resolution), 2);
  const shards = await Promise.all(gridDisk(home, 1).map((s) => getJson(url(`/data/cells/${s}.json`))));
  return Object.assign({}, ...shards.filter(Boolean));
}

async function loadTracks(lat, lon) {
  const home = latLngToCell(lat, lon, 3);
  const tiles = await Promise.all(gridDisk(home, 1).map((t) => getJson(url(`/data/tracks/${t}.json`))));
  const seen = new Set();
  const near = [];
  for (const rows of tiles.filter(Boolean)) {
    for (const t of rows) {
      const key = t.join("|");
      if (seen.has(key)) continue;
      seen.add(key);
      const [, , , , slat, slon, elat, elon] = t;
      if (distanceToTrackMiles(lat, lon, slat, slon, elat, elon) <= RADIUS_MILES) near.push(t);
    }
  }
  return near; // [year, month, day, rating, slat, slon, elat, elon, deaths, injuries, miles, yards]
}

function ratioBadge(ratio) {
  if (ratio == null || !Number.isFinite(ratio)) return null;
  const cls = ratio >= 1.5 ? "high" : ratio >= 0.75 ? "mid" : "low";
  return el("span", { class: `ratio ${cls}` }, `${ratio.toFixed(1)}× the US average`);
}

function renderCards(meta, row) {
  const cards = $("risk-cards");
  cards.replaceChildren();
  for (const h of meta.hazards) {
    const p = row[h.key];
    const days = row[`${h.key}_days`];
    const national = meta.national_average[`${h.key}_days`];
    const card = el(
      "div",
      { class: "risk-card" },
      el("h3", {}, h.label),
      el("div", { class: "odds" }, percent(p)),
      el(
        "div",
        { class: "range" },
        `chance in a typical year (likely ${percent(row[`${h.key}_lo`])}–${percent(row[`${h.key}_hi`])})`,
      ),
      el("div", { class: "meter" }, el("span", { style: `width:${Math.min(100, p * 100)}%` })),
      el("div", { class: "days" }, perYear(days)),
    );
    const badge = ratioBadge(national ? days / national : null);
    if (badge) card.append(badge);
    cards.append(card);
  }
  const span = meta.hazards.map((h) => `${h.label} since ${h.years[0]}`).join("; ");
  $("odds-note").textContent =
    `Share of years with at least one report within ${RADIUS_MILES} miles. Years used: ${span}.`;
}

function stat(value, label) {
  return el("div", { class: "stat" }, el("b", {}, value), el("span", {}, label));
}

function fmtDate(y, m, d) {
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function renderTornadoes(tracks, firstYear) {
  const strong = tracks.filter((t) => t[3] >= 2);
  const deaths = tracks.reduce((s, t) => s + t[8], 0);
  const injuries = tracks.reduce((s, t) => s + t[9], 0);
  $("tornado-stats").replaceChildren(
    stat(tracks.length.toLocaleString("en-US"), `tornadoes within ${RADIUS_MILES} miles since ${firstYear}`),
    stat(strong.length.toLocaleString("en-US"), "rated EF2 or stronger"),
    stat(deaths.toLocaleString("en-US"), "deaths"),
    stat(injuries.toLocaleString("en-US"), "injuries"),
  );

  const months = Array(12).fill(0);
  for (const t of tracks) if (t[1] >= 1) months[t[1] - 1]++;
  const max = Math.max(1, ...months);
  $("month-bars").replaceChildren(
    ...months.map((n, i) =>
      el("div", { style: `height:${(n / max) * 100}%`, title: `${MONTHS[i]}: ${n}` }),
    ),
  );
  $("month-labels").replaceChildren(...MONTHS.map((m) => el("span", {}, m[0])));

  const notable = $("notable");
  notable.replaceChildren();
  if (!tracks.length) {
    notable.append(el("p", { class: "muted" }, "No tornadoes recorded within 25 miles."));
    return;
  }
  const byStrength = [...tracks].sort((a, b) => b[3] - a[3] || b[8] - a[8] || a[0] - b[0]);
  const byDate = [...tracks].sort((a, b) => b[0] - a[0] || b[1] - a[1] || b[2] - a[2]);
  const describe = (t) =>
    `${ratingLabel(t[3], t[0])} on ${fmtDate(t[0], t[1], t[2])}` +
    (t[10] ? `, ${t[10]} mile path` : "") +
    (t[8] ? `, ${t[8]} ${t[8] === 1 ? "death" : "deaths"}` : "");
  notable.append(
    el("p", {}, el("strong", {}, "Strongest: "), describe(byStrength[0])),
    el("p", {}, el("strong", {}, "Most recent: "), describe(byDate[0])),
  );
}

function renderOther(meta, history) {
  const others = meta.hazards.filter((h) => !h.key.includes("tornado"));
  $("other-section").classList.toggle("hidden", others.length === 0);
  const items = [];
  for (const h of meta.hazards.filter((h) => !h.key.includes("tornado"))) {
    const entry = history[h.key];
    if (!entry) {
      items.push(stat("0", `${h.label.toLowerCase()} reports`));
      continue;
    }
    const [count, first, latest] = entry;
    items.push(
      stat(count.toLocaleString("en-US"), `${h.label.toLowerCase()} reports since ${first}, latest ${latest}`),
    );
  }
  $("other-stats").replaceChildren(...items);
}

async function renderAlerts(lat, lon) {
  const box = $("alerts");
  try {
    const res = await fetch(`https://api.weather.gov/alerts/active?point=${lat.toFixed(4)},${lon.toFixed(4)}`, {
      headers: { Accept: "application/geo+json" },
    });
    if (!res.ok) throw new Error(String(res.status));
    const data = await res.json();
    const alerts = (data.features ?? []).map((f) => f.properties);
    box.replaceChildren();
    if (!alerts.length) {
      box.append(
        el(
          "div",
          { class: "alert none" },
          el("h3", {}, "No active warnings or watches here right now"),
          el("span", { class: "small" }, "Source: National Weather Service, checked just now."),
        ),
      );
      return;
    }
    for (const a of alerts) {
      const isWarning = /warning/i.test(a.event);
      const ends = a.ends || a.expires;
      box.append(
        el(
          "div",
          { class: `alert${isWarning ? "" : " watch"}` },
          el("h3", {}, a.event),
          el("div", {}, a.headline ?? ""),
          ends ? el("div", { class: "small muted" }, `Until ${new Date(ends).toLocaleString()}`) : "",
        ),
      );
    }
  } catch {
    box.replaceChildren(
      el(
        "p",
        { class: "muted" },
        "Couldn't reach the National Weather Service. ",
        el("a", { href: `https://forecast.weather.gov/MapClick.php?lat=${lat}&lon=${lon}` }, "Check weather.gov"),
        ".",
      ),
    );
  }
}

function renderMap(lat, lon, tracks, cells, meta) {
  const container = $("map");
  let map;
  try {
    map = new maplibregl.Map({
      container,
      style: MAP_STYLE,
      center: [lon, lat],
      zoom: 8.3,
      attributionControl: { compact: true },
      cooperativeGestures: true,
    });
  } catch {
    container.replaceChildren(el("p", { class: "muted", style: "padding:1rem" }, "The map couldn't load."));
    return;
  }
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }));

  const col = meta.columns.indexOf("tornado");
  const hexes = {
    type: "FeatureCollection",
    features: Object.entries(cells).map(([cell, c]) => ({
      type: "Feature",
      properties: { p: c.risk[col] },
      geometry: { type: "Polygon", coordinates: [cellToBoundary(cell, true)] },
    })),
  };
  const lines = {
    type: "FeatureCollection",
    features: tracks
      .sort((a, b) => a[3] - b[3])
      .map((t) => ({
        type: "Feature",
        properties: {
          color: ratingColor(t[3]),
          width: 1.5 + Math.max(0, t[3]) * 0.9,
          label: `${ratingLabel(t[3], t[0])} · ${fmtDate(t[0], t[1], t[2])}`,
        },
        geometry:
          t[4] === t[6] && t[5] === t[7]
            ? { type: "Point", coordinates: [t[5], t[4]] }
            : { type: "LineString", coordinates: [[t[5], t[4]], [t[7], t[6]]] },
      })),
  };
  const ring = {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [circlePolygon(lat, lon, RADIUS_MILES)] },
  };

  const addLayers = () => {
    map.addSource("hexes", { type: "geojson", data: hexes });
    map.addLayer({
      id: "hexes",
      type: "fill",
      source: "hexes",
      paint: {
        "fill-color": ["interpolate", ["linear"], ["get", "p"], 0, "#fff7e6", 0.3, "#fdb863", 0.6, "#e66101", 0.9, "#7f2704"],
        "fill-opacity": 0.2,
      },
    });
    map.addSource("ring", { type: "geojson", data: ring });
    map.addLayer({ id: "ring", type: "line", source: "ring", paint: { "line-color": "#14213d", "line-width": 2, "line-dasharray": [2, 2] } });
    map.addSource("tracks", { type: "geojson", data: lines });
    map.addLayer({
      id: "tracks",
      type: "line",
      source: "tracks",
      filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": ["get", "color"], "line-width": ["get", "width"], "line-opacity": 0.85 },
    });
    map.addLayer({
      id: "touchdowns",
      type: "circle",
      source: "tracks",
      filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-color": ["get", "color"], "circle-radius": 3.5, "circle-stroke-color": "#fff", "circle-stroke-width": 1 },
    });
    new maplibregl.Marker({ color: "#14213d" }).setLngLat([lon, lat]).addTo(map);
    for (const layer of ["tracks", "touchdowns"]) {
      map.on("click", layer, (e) => {
        new maplibregl.Popup().setLngLat(e.lngLat).setText(e.features[0].properties.label).addTo(map);
      });
    }
  };
  // If the base map can't load (offline or blocked), switch to a plain
  // background so the tracks and odds still show.
  let added = false;
  let fallback = false;
  const tryAdd = () => {
    if (!added && map.isStyleLoaded()) {
      added = true;
      addLayers();
    }
  };
  const useFallback = () => {
    if (added || fallback) return;
    fallback = true;
    map.setStyle({
      version: 8,
      sources: {},
      layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef2f5" } }],
    });
  };
  map.on("load", tryAdd);
  map.on("style.load", tryAdd);
  map.on("error", () => {
    if (!map.isStyleLoaded()) useFallback();
  });
  setTimeout(useFallback, 8000);

  $("legend").replaceChildren(
    ...[0, 1, 2, 3, 4, 5].map((m) => el("span", {}, el("i", { style: `background:${ratingColor(m)}` }), `(E)F${m}`)),
    el("span", {}, "Shading: yearly tornado odds · dashed ring: 25 miles"),
  );
}

export async function renderReport() {
  const params = new URLSearchParams(location.search);
  const lat = Number(params.get("lat"));
  const lon = Number(params.get("lon"));
  const label = params.get("label") || `${lat.toFixed(3)}, ${lon.toFixed(3)}`;
  if (!params.has("lat") || !Number.isFinite(lat) || !Number.isFinite(lon)) {
    $("place-sub").textContent = "Search for an address below to see its storm risk.";
    return;
  }
  document.title = `Storm risk near ${label} | Storm Risk`;
  $("place-title").textContent = `Storm risk near ${label}`;

  const meta = await getJson(url("/data/risk-meta.json"));
  const cells = await loadCells(lat, lon, meta.h3_resolution);
  const cell = nearestCell(cells, lat, lon, meta.h3_resolution);
  if (!cell) {
    $("place-sub").textContent = `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    $("not-covered").classList.remove("hidden");
    return;
  }
  const row = Object.fromEntries(meta.columns.map((c, i) => [c, cells[cell].risk[i]]));
  const state = row.state;
  $("place-sub").textContent =
    `${lat.toFixed(4)}, ${lon.toFixed(4)}` + (state ? ` · ${state}` : "") +
    ` · within ${RADIUS_MILES} miles`;
  $("report").classList.remove("hidden");

  renderCards(meta, row);
  renderOther(meta, cells[cell].history || {});
  renderAlerts(lat, lon);
  const tracks = await loadTracks(lat, lon);
  renderTornadoes(tracks, meta.data_years?.torn?.min ?? 1950);
  renderMap(lat, lon, tracks, cells, meta);

  $("share").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      $("share-status").textContent = " Link copied.";
    } catch {
      $("share-status").textContent = ` ${location.href}`;
    }
  });
}
