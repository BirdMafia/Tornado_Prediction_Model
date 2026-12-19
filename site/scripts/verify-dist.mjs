// Sanity checks on the built site, run in CI after `astro build`.
import { readFileSync, existsSync, readdirSync } from "node:fs";

const fail = (msg) => {
  console.error(`verify-dist: ${msg}`);
  process.exit(1);
};
const read = (p) => (existsSync(p) ? readFileSync(p, "utf-8") : fail(`missing ${p}`));

const home = read("dist/index.html");
if (!home.includes("How often do storms hit near you?")) fail("home page heading missing");
const county = read("dist/county/oklahoma/cleveland/index.html");
if (!county.includes("Cleveland County, OK")) fail("Cleveland County page looks wrong");
if (!/\d+%/.test(county)) fail("county page has no odds");
read("dist/check/index.html");
read("dist/how-it-works/index.html");
const sitemap = read("dist/sitemap.xml");
const urls = (sitemap.match(/<loc>/g) || []).length;
if (urls < 3000) fail(`sitemap has only ${urls} urls`);
const places = JSON.parse(read("dist/places.json"));
if (places.length < 3000) fail(`only ${places.length} places in the search index`);
if (!readdirSync("dist/data/cells").length) fail("no cell shards");
console.log(`verify-dist: ok (${urls} urls, ${places.length} places)`);
