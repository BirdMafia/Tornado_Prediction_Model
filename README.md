# Storm Risk

**How likely is a tornado, large hail or damaging wind near this address?**
Storm Risk answers that from 70+ years of NOAA severe weather reports, with
the uncertainty shown and the method tested on years the model never saw.

> Status: **v0.2**: data pipeline, risk model, held-out evaluation, command
> line, and the website (address search, map of nearby tornado tracks, live
> warnings, a page for every county and state). Paid reports and an API come
> next (v0.3).

```
$ stormrisk lookup 35.34 -97.49
Storm risk near 35.3400, -97.4900 (OK)
Chance of at least one report within 25 miles in a typical year:

  Any tornado                   68.3%  (range 64.8–72.0%, 1.2 days a year, 2.4x US average)
  Strong tornado (EF2+)         21.4%  (range 19.3–23.7%, 0.3 days a year, 2.7x US average)
  Hail 1 inch or larger         99.5%  (range 99.2–99.8%, 6.8 days a year, 3.4x US average)
  Hail 2 inches or larger       59.4%  (range 55.3–64.3%, 1.0 days a year, 3.8x US average)
  Damaging wind (58 mph+)      100.0%  (range 100.0–100.0%, 10.1 days a year, 2.4x US average)
  Severe wind (75 mph+)         67.5%  (range 63.0–72.0%, 1.3 days a year, 2.9x US average)

Recorded history within that radius:
  Any tornado                    334 since 1950, latest 2025-07-12, peak month May
  Strong tornado (EF2+)          101 since 1950, latest 2024-11-03, peak month May
  Hail 1 inch or larger         1878 since 1955, latest 2025-11-19, peak month May
  Hail 2 inches or larger        268 since 1956, latest 2025-10-23, peak month May
  Damaging wind (58 mph+)       1675 since 1955, latest 2025-09-19, peak month Jun
  Severe wind (75 mph+)          207 since 1955, latest 2024-11-03, peak month May
  Strongest tornado: (E)F5 on 1999-05-03 (36 deaths)

Historical odds, not a forecast or insurance advice. Source: NOAA Storm Prediction Center.
```

## What it measures

For every hexagon (about 1,770 km²) over the contiguous US, the share of
years with at least one report within 25 miles, and the average number of
days a year that happens, for six hazards:

| Hazard | Reports used | Fitted on |
|---|---|---|
| Any tornado | SPC tornado tracks | 1995 onward |
| Strong tornado (EF2+) | SPC tornado tracks | 1975 onward |
| Hail 1 inch or larger | SPC hail reports | 2004 onward |
| Hail 2 inches or larger | SPC hail reports | 2004 onward |
| Damaging wind (58 mph+) | SPC wind reports | 2004 onward |
| Severe wind (75 mph+) | SPC wind reports | 2004 onward |

"Within 25 miles" is the same framing the NOAA Storm Prediction Center uses,
so the numbers can be checked against an official source. Older years are
left out where reporting was much thinner (far fewer weak tornadoes and hail
reports were logged before Doppler radar and spotter networks), because
mixing eras would bias the odds low.

## Is it any good?

Full NOAA data through 2025. Tuned and fitted only on years up to 2012, then
scored on 2013–2025, which the model never saw:

| Hazard | Smoothing | Brier | Error removed vs one national number | vs raw local history | AUC | Mean predicted | Mean observed |
|---|---|---|---|---|---|---|---|
| Any tornado | 75 km | 0.152 | 28.4% | 2.4% | 0.83 | 33.6% | 30.5% |
| Strong tornado (EF2+) | 150 km | 0.062 | 10.5% | 2.0% | 0.83 | 8.5% | 7.5% |
| Hail 1 inch or larger | 50 km | 0.123 | 48.4% | 1.9% | 0.90 | 63.9% | 61.0% |
| Hail 2 inches or larger | 150 km | 0.121 | 23.4% | 5.5% | 0.83 | 18.9% | 19.6% |
| Damaging wind (58 mph+) | 25 km | 0.091 | 53.0% | 3.1% | 0.93 | 71.5% | 74.1% |
| Severe wind (75 mph+) | 75 km | 0.159 | 22.2% | 6.2% | 0.80 | 27.1% | 28.6% |

The full report, including calibration tables, is written to
`out/evaluation.md` on every build and to the CI job summary.
See the [model card](docs/model-card.md) for the method, limits and the story
of the original model.

## Quick start

Works on Windows, macOS and Linux with Python 3.11 or newer.

```bash
pip install -e .
stormrisk fetch          # download the newest NOAA SPC files (tornado, hail, wind)
stormrisk build          # fit, test on held-out years, export out/risk_cells.json
stormrisk lookup 41.88 -87.63
stormrisk lookup 41.88 -87.63 --json
```

No internet? `stormrisk build --only-seed` uses the tornado file bundled in
`data/seed/`.

## Website

`site/` is an [Astro](https://astro.build) site with
[MapLibre](https://maplibre.org) maps, built entirely from the files that
`stormrisk export-site` writes, so it needs no database or server:

- **Address page** (`/check/`): odds cards, live National Weather Service
  warnings, a map of every tornado track within 25 miles, monthly pattern,
  strongest and most recent tornado, nearby hail and wind reports.
- **3,100+ county pages** and **49 state pages**, pre-rendered for search
  engines, plus a sitemap.
- **How it works**: method, held-out scores and the original model's story.
- Address, city and ZIP search runs in the browser with the free US Census
  geocoder and OpenStreetMap Nominatim (`site/src/lib/geocode.js`).
- Hosted free on GitHub Pages; CI publishes it from `main`.

```bash
stormrisk export-site          # writes site/public/data/
cd site && npm install && npm run build && npm run preview
```

See [docs/deploy.md](docs/deploy.md) to put it online.

## Output

`stormrisk build` writes to `out/`:

- `risk_cells.json`: every cell's odds and range per hazard, plus state and
  national averages. This is what the website will load; no database needed.
- `evaluation.json` and `evaluation.md`: held-out scores, tuning results and
  calibration tables.
- `reports.csv.gz`: the cleaned reports, used for local history in lookups.

CI rebuilds everything from fresh NOAA data once a month.

## Project layout

```
stormrisk/          the package: sources, model, pipeline, lookup, site data, CLI
site/               the website (Astro, MapLibre), hosted on GitHub Pages
tests/              unit and end-to-end tests on synthetic data
data/seed/          bundled SPC tornado file (1950–2023)
docs/model-card.md  method, evaluation and limits
legacy/             the original 2024 class project, kept for reference
```

## Roadmap

- **v0.2** Website: address search, map, county and state pages, live
  warnings, "How it works" page. *(done)*
- **v0.3** Paid detailed report for a home purchase, and a pay-per-use API.
- Later: city pages, Alaska and Hawaii, storm shelter and weather radio guides.

## Data and license

Severe weather reports come from the
[NOAA Storm Prediction Center](https://www.spc.noaa.gov/wcm/) and are in the
public domain. Code is MIT licensed. This project gives historical odds, not
forecasts, and is not insurance or safety advice. For warnings, follow the
National Weather Service.

The original tornado-strength model was built in 2024 by Yusuf Sarigul with
Team DAK (Trace Hodge, William Lan, Citlali Lopez, Josh McCoy); it lives in
[`legacy/`](legacy/).
