// Small geometry and formatting helpers shared by the browser and the build.
// Plain JavaScript so Node's built-in test runner can load it directly.

export const EARTH_RADIUS_MI = 3958.7613;
export const RADIUS_MILES = 25;

const toRad = (d) => (d * Math.PI) / 180;

/** Great-circle distance in miles. */
export function distanceMiles(lat1, lon1, lat2, lon2) {
  const a =
    Math.sin(toRad(lat2 - lat1) / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lon2 - lon1) / 2) ** 2;
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Closest distance in miles from a point to a straight start-to-end track. */
export function distanceToTrackMiles(lat, lon, slat, slon, elat, elon) {
  const length = distanceMiles(slat, slon, elat, elon);
  const steps = Math.max(1, Math.ceil(length / 2));
  let best = Infinity;
  for (let i = 0; i <= steps; i++) {
    const f = i / steps;
    const d = distanceMiles(lat, lon, slat + (elat - slat) * f, slon + (elon - slon) * f);
    if (d < best) best = d;
  }
  return best;
}

/** A closed ring of [lon, lat] points approximating a circle. */
export function circlePolygon(lat, lon, radiusMiles, points = 72) {
  const ring = [];
  const angular = radiusMiles / EARTH_RADIUS_MI;
  const lat1 = toRad(lat);
  const lon1 = toRad(lon);
  for (let i = 0; i <= points; i++) {
    const bearing = (2 * Math.PI * i) / points;
    const lat2 = Math.asin(
      Math.sin(lat1) * Math.cos(angular) + Math.cos(lat1) * Math.sin(angular) * Math.cos(bearing),
    );
    const lon2 =
      lon1 +
      Math.atan2(
        Math.sin(bearing) * Math.sin(angular) * Math.cos(lat1),
        Math.cos(angular) - Math.sin(lat1) * Math.sin(lat2),
      );
    ring.push([(lon2 * 180) / Math.PI, (lat2 * 180) / Math.PI]);
  }
  return ring;
}

/** Parse "35.3, -97.5" style input. Returns null if it isn't a coordinate pair. */
export function parseCoordinates(text) {
  const m = String(text)
    .trim()
    .match(/^(-?\d{1,2}(?:\.\d+)?)\s*[,\s]\s*(-?\d{1,3}(?:\.\d+)?)$/);
  if (!m) return null;
  const lat = Number(m[1]);
  const lon = Number(m[2]);
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  return { lat, lon };
}

export function slugify(text) {
  return String(text)
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function percent(p) {
  if (p == null || Number.isNaN(p)) return "–";
  const v = p * 100;
  if (v >= 99.5) return ">99%";
  if (v < 0.5) return v === 0 ? "0%" : "<1%";
  return `${Math.round(v)}%`;
}

export function perYear(days) {
  if (days == null) return "";
  if (days >= 10) return `about ${Math.round(days)} days a year`;
  if (days >= 1) return `about ${days.toFixed(1)} days a year`;
  if (days >= 0.1) {
    const every = Math.round(1 / days);
    return every <= 1 ? "about once a year" : `about once every ${every} years`;
  }
  if (days > 0) return "less than once every 10 years";
  return "none recorded";
}

export function ratingLabel(mag, year) {
  if (mag == null || mag < 0) return "Unrated";
  // The Enhanced Fujita scale replaced the Fujita scale in February 2007.
  return `${year >= 2007 ? "EF" : "F"}${mag}`;
}

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const RATING_COLORS = ["#6baed6", "#41ab5d", "#fdae61", "#f46d43", "#d73027", "#7f0000"];

export function ratingColor(mag) {
  return mag == null || mag < 0 ? "#9e9e9e" : RATING_COLORS[Math.min(mag, 5)];
}
