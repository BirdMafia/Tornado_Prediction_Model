# Putting the website online

The site is static files plus one small function for address search, so it
runs on Cloudflare Pages' free plan. CI already builds it from fresh NOAA data
every month; it only needs permission to publish.

## One-time setup (about 10 minutes)

1. Create a free account at [dash.cloudflare.com](https://dash.cloudflare.com/sign-up).
2. Copy your **Account ID** from the right side of the account home page.
3. Create an API token: **My Profile → API Tokens → Create Token → Custom
   token**, with the permission **Account → Cloudflare Pages → Edit**.
4. In GitHub, open the repository's **Settings → Secrets and variables →
   Actions** and add two repository secrets:
   - `CLOUDFLARE_API_TOKEN`: the token from step 3
   - `CLOUDFLARE_ACCOUNT_ID`: the ID from step 2
5. Run the **CI** workflow on `main` (Actions tab → CI → Run workflow).

The first run creates the `stormrisk` Pages project and publishes the site at
`https://stormrisk.pages.dev` (or a similar name if that one is taken).

## Custom domain (optional)

1. Buy a domain (about $10 a year) from any registrar, or from Cloudflare.
2. In Cloudflare: **Workers & Pages → stormrisk → Custom domains → Set up a
   domain**.
3. In GitHub: **Settings → Secrets and variables → Actions → Variables**, add
   `SITE_URL` set to `https://your-domain`, so canonical links and the sitemap
   use it.

## Running it on your computer

```bash
pip install -e .
stormrisk fetch && stormrisk build && stormrisk export-site
cd site && npm install && npm run build && npm run preview
```

Address search needs the Cloudflare function, so locally use a county name or
`latitude, longitude`. `npx wrangler pages dev dist` runs the function too.
