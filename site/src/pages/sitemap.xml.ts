import { loadAll } from "../lib/data.js";

export function GET({ site }: { site: URL }) {
  const { counties, states } = loadAll();
  const paths = [
    "/",
    "/states/",
    "/how-it-works/",
    ...states.map((s) => `/state/${s.slug}/`),
    ...counties.map((c) => `/county/${c.stateSlug}/${c.slug}/`),
  ];
  const body =
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    paths.map((p) => `  <url><loc>${new URL(p, site).href}</loc></url>`).join("\n") +
    `\n</urlset>\n`;
  return new Response(body, { headers: { "content-type": "application/xml" } });
}
