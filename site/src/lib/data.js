// Build-time data access. Runs in Node during `astro build` only.
import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { feature } from "topojson-client";
import { geoCentroid } from "d3-geo";
import { latLngToCell, gridDisk, cellToLatLng } from "h3-js";
import { createRequire } from "node:module";
import { slugify, distanceMiles } from "./geo.js";
import { STATES, countyNoun } from "./states.js";

const require = createRequire(import.meta.url);
// Paths are relative to the site folder, where `astro build` runs.
const DATA_DIR = resolve(process.cwd(), "public/data") + "/";
const LEGACY = resolve(process.cwd(), "../legacy/reevaluation.json");

function readJson(path) {
  if (!existsSync(path)) {
    throw new Error(`Missing ${path}. Run \`stormrisk build\` and \`stormrisk export-site\` first.`);
  }
  return JSON.parse(readFileSync(path, "utf-8"));
}

let cache;

export function loadAll() {
  if (cache) return cache;
  const risk = readJson(DATA_DIR + "risk.json");
  const countyData = readJson(DATA_DIR + "counties.json");
  const evaluation = readJson(DATA_DIR + "evaluation.json");
  const legacy = existsSync(LEGACY) ? JSON.parse(readFileSync(LEGACY, "utf-8")) : null;
  const atlas = require("us-atlas/counties-10m.json");
  const shapes = feature(atlas, atlas.objects.counties).features;
  const stateShapes = feature(atlas, atlas.objects.states).features;

  const counties = [];
  for (const shape of shapes) {
    const fips = String(shape.id).padStart(5, "0");
    const stateFips = fips.slice(0, 2);
    if (!STATES[stateFips]) continue;
    const [abbr, stateName] = STATES[stateFips];
    const independentCity = ["51", "24", "29"].includes(stateFips) && Number(fips.slice(2)) >= 500;
    const base = shape.properties.name;
    const name = independentCity ? `${base} city` : `${base} ${countyNoun(stateFips)}`;
    const [lon, lat] = geoCentroid(shape);
    counties.push({
      fips,
      stateFips,
      abbr,
      stateName,
      name,
      slug: slugify(independentCity ? `${base} city` : base),
      stateSlug: slugify(stateName),
      lat,
      lon,
      shape,
      stats: countyData.counties[fips] ?? null,
      risk: riskAt(risk, lat, lon),
    });
  }
  counties.sort((a, b) => a.stateName.localeCompare(b.stateName) || a.name.localeCompare(b.name));

  const states = Object.entries(STATES).map(([fips, [abbr, name]]) => ({
    fips,
    abbr,
    name,
    slug: slugify(name),
    shape: stateShapes.find((s) => String(s.id).padStart(2, "0") === fips),
    average: risk.state_average[abbr] ?? null,
    counties: [],
  }));
  // Object keys like "10" sort before "01" in JS, so order by name explicitly.
  states.sort((a, b) => a.name.localeCompare(b.name));
  const stateByFips = Object.fromEntries(states.map((s) => [s.fips, s]));
  for (const c of counties) stateByFips[c.stateFips].counties.push(c);

  cache = { risk, counties, states, evaluation, legacy, years: countyData.years };
  return cache;
}

/** Risk row for the cell containing (or nearest to) a point, as {column: value}. */
export function riskAt(risk, lat, lon) {
  const cell = latLngToCell(lat, lon, risk.h3_resolution);
  let row = risk.cells[cell];
  if (!row) {
    const near = gridDisk(cell, 2).filter((c) => risk.cells[c]);
    if (!near.length) return null;
    near.sort((a, b) => {
      const [alat, alon] = cellToLatLng(a);
      const [blat, blon] = cellToLatLng(b);
      return distanceMiles(lat, lon, alat, alon) - distanceMiles(lat, lon, blat, blon);
    });
    row = risk.cells[near[0]];
  }
  return Object.fromEntries(risk.columns.map((c, i) => [c, row[i]]));
}
