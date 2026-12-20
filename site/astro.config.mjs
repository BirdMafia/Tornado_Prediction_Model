import { defineConfig } from "astro/config";

// SITE_URL and BASE_PATH are set in CI. On GitHub Pages a project site lives
// at https://<user>.github.io/<repo>/, so BASE_PATH is "/<repo>". With a
// custom domain, set SITE_URL to it and leave BASE_PATH empty.
export default defineConfig({
  site: process.env.SITE_URL || "http://localhost:4321",
  base: process.env.BASE_PATH || "/",
  trailingSlash: "always",
  build: { format: "directory" },
});
