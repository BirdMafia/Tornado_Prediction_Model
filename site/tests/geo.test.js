import { test } from "node:test";
import assert from "node:assert/strict";
import {
  circlePolygon,
  distanceMiles,
  distanceToTrackMiles,
  parseCoordinates,
  percent,
  perYear,
  ratingLabel,
  slugify,
} from "../src/lib/geo.js";

test("distanceMiles: one degree of latitude is about 69 miles", () => {
  assert.ok(Math.abs(distanceMiles(35, -97, 36, -97) - 69.1) < 0.3);
});

test("distanceToTrackMiles finds the closest point along a track", () => {
  // Track runs east-west 10 miles south of the point.
  const south = 35 - 10 / 69.1;
  const d = distanceToTrackMiles(35, -97, south, -97.5, south, -96.5);
  assert.ok(Math.abs(d - 10) < 0.5, `got ${d}`);
  // A point track behaves like plain distance.
  assert.ok(Math.abs(distanceToTrackMiles(35, -97, 36, -97, 36, -97) - 69.1) < 0.3);
});

test("circlePolygon is closed and has the right radius", () => {
  const ring = circlePolygon(35, -97, 25, 36);
  assert.deepEqual(ring[0], ring[ring.length - 1]);
  for (const [lon, lat] of ring) assert.ok(Math.abs(distanceMiles(35, -97, lat, lon) - 25) < 0.05);
});

test("parseCoordinates accepts pairs and rejects addresses", () => {
  assert.deepEqual(parseCoordinates("35.34, -97.49"), { lat: 35.34, lon: -97.49 });
  assert.deepEqual(parseCoordinates("35.34 -97.49"), { lat: 35.34, lon: -97.49 });
  assert.equal(parseCoordinates("123 Main St, Moore, OK"), null);
  assert.equal(parseCoordinates("95, 10"), null);
});

test("formatting helpers", () => {
  assert.equal(slugify("Doña Ana"), "dona-ana");
  assert.equal(slugify("St. Louis city"), "st-louis-city");
  assert.equal(percent(0.734), "73%");
  assert.equal(percent(1), ">99%");
  assert.equal(percent(0.002), "<1%");
  assert.equal(perYear(1.3), "about 1.3 days a year");
  assert.equal(perYear(0.25), "about once every 4 years");
  assert.equal(perYear(0), "none recorded");
  assert.equal(perYear(0.9), "about once a year");
  assert.equal(ratingLabel(5, 1999), "F5");
  assert.equal(ratingLabel(4, 2013), "EF4");
  assert.equal(ratingLabel(-1, 2020), "Unrated");
});
