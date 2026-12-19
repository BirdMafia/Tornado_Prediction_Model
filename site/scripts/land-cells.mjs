// Generates ../data/land_cells_r4.csv: every H3 resolution-4 cell that
// touches land in the contiguous US, with the state it falls in. The model
// uses it so lakes, ocean, Canada and Mexico stay out of the risk grid.
// Run: node scripts/land-cells.mjs   (only needed if the resolution changes)
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { feature } from "topojson-client";
import { geoContains } from "d3-geo";
import { polygonToCells, cellToLatLng, cellToBoundary } from "h3-js";
import { STATES } from "../src/lib/states.js";

const require = createRequire(import.meta.url);
const atlas = require("us-atlas/states-10m.json");
const states = feature(atlas, atlas.objects.states).features.filter((s) => STATES[String(s.id).padStart(2, "0")]);

const RES = 4;
const box = [[24, -125], [24, -66], [50, -66], [50, -125], [24, -125]];
const cells = polygonToCells(box, RES);

const stateAt = (lon, lat) => states.find((s) => geoContains(s, [lon, lat]));
const rows = ["cell,state"];
for (const cell of cells.sort()) {
  const [lat, lon] = cellToLatLng(cell);
  const points = [[lon, lat], ...cellToBoundary(cell, true).slice(0, 6)];
  const hits = points.map(([x, y]) => stateAt(x, y)).filter(Boolean);
  // Keep the cell when its center or any corner is on land, so shoreline
  // cells stay in and only open water drops out.
  if (!hits.length) continue;
  const winner = stateAt(lon, lat) ?? hits[0];
  rows.push(`${cell},${STATES[String(winner.id).padStart(2, "0")][0]}`);
}
writeFileSync(new URL("../../data/land_cells_r4.csv", import.meta.url), rows.join("\n") + "\n");
console.log(`wrote ${rows.length - 1} land cells`);
