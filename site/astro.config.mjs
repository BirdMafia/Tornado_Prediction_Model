import { defineConfig } from "astro/config";

// Set SITE_URL in CI once the domain is chosen, so canonical links and the
// sitemap use it.
export default defineConfig({
  site: process.env.SITE_URL || "https://stormrisk.pages.dev",
  trailingSlash: "always",
  build: { format: "directory" },
});
