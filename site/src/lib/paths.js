// The site may be served from a sub-path (GitHub Pages project sites live at
// /<repo-name>/), so every internal link goes through url().
export const BASE = import.meta.env.BASE_URL.replace(/\/$/, "");

export function url(path) {
  return BASE + path;
}
