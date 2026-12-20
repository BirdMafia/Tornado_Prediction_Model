import { test } from "node:test";
import assert from "node:assert/strict";
import { looksLikeStreetAddress, parseCensus, parseNominatim } from "../src/lib/geocode.js";

test("street addresses go to the Census geocoder first", () => {
  assert.equal(looksLikeStreetAddress("123 Main St, Moore, OK"), true);
  assert.equal(looksLikeStreetAddress("Moore, OK"), false);
  assert.equal(looksLikeStreetAddress("73160"), false);
});

test("parseCensus reads matches and survives empty answers", () => {
  const data = {
    result: { addressMatches: [{ matchedAddress: "1 MAIN ST, MOORE, OK, 73160", coordinates: { x: -97.48, y: 35.33 } }] },
  };
  assert.deepEqual(parseCensus(data), [{ label: "1 MAIN ST, MOORE, OK, 73160", lat: 35.33, lon: -97.48 }]);
  assert.deepEqual(parseCensus({}), []);
  assert.deepEqual(parseCensus(null), []);
});

test("parseNominatim converts strings and drops bad rows", () => {
  const rows = [
    { display_name: "Moore, Cleveland County, Oklahoma, United States", lat: "35.3395", lon: "-97.4867" },
    { display_name: "Broken", lat: "x", lon: "y" },
  ];
  assert.deepEqual(parseNominatim(rows), [
    { label: "Moore, Cleveland County, Oklahoma", lat: 35.3395, lon: -97.4867 },
  ]);
  assert.deepEqual(parseNominatim(undefined), []);
});
