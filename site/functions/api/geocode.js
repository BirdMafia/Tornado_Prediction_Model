// Cloudflare Pages Function: GET /api/geocode?q=<US address>
// Proxies the free US Census Bureau geocoder (no key needed), trims the
// answer to what the site needs, and caches it at the edge for a day.
const CENSUS =
  "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?benchmark=Public_AR_Current&format=json&address=";

export async function onRequestGet({ request, waitUntil }) {
  const q = new URL(request.url).searchParams.get("q")?.trim() ?? "";
  if (q.length < 3 || q.length > 200) return json({ error: "Enter a US street address." }, 400);

  const cache = caches.default;
  const key = new Request(`https://geocode.cache/${encodeURIComponent(q.toLowerCase())}`);
  const hit = await cache.match(key);
  if (hit) return hit;

  let data;
  try {
    const res = await fetch(CENSUS + encodeURIComponent(q), { cf: { cacheTtl: 86400 } });
    if (!res.ok) return json({ error: "The address service is unavailable." }, 502);
    data = await res.json();
  } catch {
    return json({ error: "The address service is unavailable." }, 502);
  }
  const matches = (data?.result?.addressMatches ?? []).slice(0, 5).map((m) => ({
    label: m.matchedAddress,
    lat: m.coordinates.y,
    lon: m.coordinates.x,
  }));
  const response = json({ matches }, 200, { "cache-control": "public, max-age=86400" });
  waitUntil(cache.put(key, response.clone()));
  return response;
}

function json(body, status = 200, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", ...headers },
  });
}
