// Search index of every county page: [name, state abbreviation, url].
import { loadAll } from "../lib/data.js";
import { url } from "../lib/paths.js";

export function GET() {
  const { counties } = loadAll();
  const rows = counties.map((c) => [c.name, c.abbr, url(`/county/${c.stateSlug}/${c.slug}/`)]);
  return new Response(JSON.stringify(rows), { headers: { "content-type": "application/json" } });
}
