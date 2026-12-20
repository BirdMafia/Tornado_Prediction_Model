# Putting the website online (free)

The site is only static files, so it runs on GitHub Pages at no cost. Address
search happens in the visitor's browser with free public services, so there is
no server, account or API key to set up.

## One-time setup (about 1 minute)

1. On GitHub, open the repository's **Settings → Pages**.
2. Under **Build and deployment → Source**, choose **GitHub Actions**.
3. Open the **Actions** tab, pick **CI**, and press **Run workflow** on `main`
   (or just wait for the next push to `main`).

When the run finishes, the site is live at

    https://<your-user>.github.io/<repository-name>/

and the exact link shows on the run's **deploy** job. CI rebuilds and
republishes it from fresh NOAA data on every push to `main` and once a month.

Until step 2 is done, the **deploy** job fails with a message that Pages isn't
enabled. Everything else in CI still passes.

## Custom domain (optional, later)

1. Buy a domain (about $10 a year) from any registrar.
2. In **Settings → Pages → Custom domain**, enter it and follow GitHub's DNS
   instructions.
3. In **Settings → Secrets and variables → Actions → Variables**, add
   `SITE_URL` set to `https://your-domain`, so links and the sitemap use it.

## What the site calls from the browser

All free and keyless:

- US Census Geocoder and OpenStreetMap Nominatim: address, city and ZIP search
- National Weather Service API: live warnings
- OpenFreeMap: map tiles

## Running it on your computer

```bash
pip install -e .
stormrisk fetch && stormrisk build && stormrisk export-site
cd site && npm install && npm run build && npm run preview
```
