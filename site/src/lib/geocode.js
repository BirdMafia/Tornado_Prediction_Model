// Address lookup that runs entirely in the browser, so the site needs no
// server. Two free public services, no API keys:
//  - US Census Geocoder: best for street addresses. It doesn't allow normal
//    cross-site requests, but it supports JSONP, which works from any page.
//  - OpenStreetMap Nominatim: handles cities, ZIP codes and place names.
//    Usage policy: at most one request a second, which a search box respects.

const CENSUS =
  "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?benchmark=Public_AR_Current&format=jsonp";
const NOMINATIM = "https://nominatim.openstreetmap.org/search?format=jsonv2&countrycodes=us&limit=3&q=";

export function looksLikeStreetAddress(q) {
  return /^\s*\d+\s+\S+/.test(q) && !/^\s*\d{5}(-\d{4})?\s*$/.test(q);
}

export function parseCensus(data) {
  return (data?.result?.addressMatches ?? []).map((m) => ({
    label: m.matchedAddress,
    lat: Number(m.coordinates.y),
    lon: Number(m.coordinates.x),
  }));
}

export function parseNominatim(rows) {
  return (rows ?? [])
    .map((r) => ({
      label: String(r.display_name ?? "").replace(/, United States$/, ""),
      lat: Number(r.lat),
      lon: Number(r.lon),
    }))
    .filter((m) => Number.isFinite(m.lat) && Number.isFinite(m.lon));
}

function jsonp(url, timeoutMs = 10000) {
  return new Promise((resolve, reject) => {
    const name = `__stormrisk_cb_${Date.now()}_${Math.floor(Math.random() * 1e6)}`;
    const script = document.createElement("script");
    const done = (fn, value) => {
      clearTimeout(timer);
      delete window[name];
      script.remove();
      fn(value);
    };
    const timer = setTimeout(() => done(reject, new Error("timeout")), timeoutMs);
    window[name] = (data) => done(resolve, data);
    script.onerror = () => done(reject, new Error("network"));
    script.src = `${url}&callback=${name}`;
    document.head.append(script);
  });
}

async function census(q) {
  return parseCensus(await jsonp(`${CENSUS}&address=${encodeURIComponent(q)}`));
}

async function nominatim(q) {
  const res = await fetch(NOMINATIM + encodeURIComponent(q), { headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(String(res.status));
  return parseNominatim(await res.json());
}

/** Returns [{label, lat, lon}], best match first. Throws only if every service failed. */
export async function geocode(q) {
  const order = looksLikeStreetAddress(q) ? [census, nominatim] : [nominatim, census];
  let failures = 0;
  for (const service of order) {
    try {
      const matches = await service(q);
      if (matches.length) return matches;
    } catch {
      failures++;
    }
  }
  if (failures === order.length) throw new Error("unavailable");
  return [];
}
