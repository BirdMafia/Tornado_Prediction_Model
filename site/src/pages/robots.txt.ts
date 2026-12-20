import { url } from "../lib/paths.js";

export function GET({ site }: { site: URL }) {
  return new Response(`User-agent: *\nAllow: /\nSitemap: ${new URL(url("/sitemap.xml"), site).href}\n`, {
    headers: { "content-type": "text/plain" },
  });
}
