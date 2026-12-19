import { test } from "node:test";
import assert from "node:assert/strict";
import { onRequestGet } from "../functions/api/geocode.js";

const store = new Map();
globalThis.caches = {
  default: {
    match: async (req) => store.get(req.url),
    put: async (req, res) => store.set(req.url, res),
  },
};

test("geocode trims the Census answer and caches it", async () => {
  let calls = 0;
  globalThis.fetch = async (url) => {
    calls++;
    assert.match(String(url), /onelineaddress.*address=1%20Main/);
    return new Response(
      JSON.stringify({
        result: { addressMatches: [{ matchedAddress: "1 MAIN ST, MOORE, OK, 73160", coordinates: { x: -97.48, y: 35.33 } }] },
      }),
    );
  };
  const pending = [];
  const ctx = { request: new Request("https://x/api/geocode?q=1 Main St Moore OK"), waitUntil: (p) => pending.push(p) };
  const res = await onRequestGet(ctx);
  await Promise.all(pending);
  assert.equal(res.status, 200);
  assert.deepEqual(await res.json(), { matches: [{ label: "1 MAIN ST, MOORE, OK, 73160", lat: 35.33, lon: -97.48 }] });
  await onRequestGet(ctx);
  assert.equal(calls, 1);
});

test("geocode rejects empty queries", async () => {
  const res = await onRequestGet({ request: new Request("https://x/api/geocode?q=a"), waitUntil() {} });
  assert.equal(res.status, 400);
});
