# Model card: Storm Risk v0.2

## The question

What is the chance that at least one tornado, hail or damaging wind report
falls within 25 miles of a place in a given year?

This is a historical (climatological) estimate. It does not forecast a
particular day or season.

## Data

NOAA Storm Prediction Center severe report database
([spc.noaa.gov/wcm](https://www.spc.noaa.gov/wcm/)): tornado tracks since 1950,
hail and wind reports since 1955. Cleaning:

- Tornadoes: only whole-track rows (`sg = 1`), so a tornado that crossed state
  lines is counted once. Missing end points become single-point tracks.
- Unknown ratings (`-9`) are kept for "any" hazards and dropped from
  magnitude-filtered ones.
- Reports outside the contiguous US box are dropped.

## Method

1. **Grid.** H3 resolution 4 hexagons (about 1,770 km²) that touch US land
   in the lower 48 (`data/land_cells_r4.csv`, made from Census state
   outlines). Open water, Canada and Mexico are left out, because their zero
   report counts would drag shoreline and border estimates down when smoothed.
2. **Hits.** Tornado tracks are sampled every 5 km. A cell is "hit" in a year
   if any sample or report point lies within 25 miles of its center.
3. **Raw odds.** Share of years in the fitting period with a hit.
4. **Smoothing.** A Gaussian kernel over neighboring cells. Its width is tuned
   on training years only: fit on the first two thirds, score on the last
   third, pick the width with the lowest Brier score.
5. **Storm days.** The same smoothing is applied to the average number of
   days a year with a report nearby. Odds stop at 100% in the busiest places,
   but storm days keep telling them apart, so "x US average" uses storm days.
6. **Range.** Whole years are resampled 200 times, and the 10th to 90th
   percentile of the result is reported. Storm years are lumpy (one outbreak
   can dominate), so resampling years is more honest than resampling reports.

Fitting periods start where reporting became consistent: 1995 for all
tornadoes, 1975 for EF2+, 2004 for hail and wind.

## Evaluation

All years from 2013 onward are held out. They are not used to fit or tune
anything. Each cell's predicted odds are scored against what happened in
every held-out year.

Full NOAA data through 2025, scored on 2013–2025:

| Hazard | Smoothing | Brier | Error removed vs one national number | vs raw local history | AUC | Mean predicted | Mean observed |
|---|---|---|---|---|---|---|---|
| Any tornado | 75 km | 0.152 | 28.4% | 2.4% | 0.83 | 33.6% | 30.5% |
| Strong tornado (EF2+) | 150 km | 0.062 | 10.5% | 2.0% | 0.83 | 8.5% | 7.5% |
| Hail 1 inch or larger | 50 km | 0.123 | 48.4% | 1.9% | 0.90 | 63.9% | 61.0% |
| Hail 2 inches or larger | 150 km | 0.121 | 23.4% | 5.5% | 0.83 | 18.9% | 19.6% |
| Damaging wind (58 mph+) | 25 km | 0.091 | 53.0% | 3.1% | 0.93 | 71.5% | 74.1% |
| Severe wind (75 mph+) | 75 km | 0.159 | 22.2% | 6.2% | 0.80 | 27.1% | 28.6% |

**Reading this.** The map is much better than one national number and a bit
better than each cell's raw history, which shows the smoothing helps. Tornado
odds are slightly too high in the held-out years (33.6% predicted vs 30.5%
observed for any tornado), and wind odds slightly too low. Part of that is real year-to-year variation, and for EF2+ part is
the 2007 switch to the Enhanced Fujita scale, which rates fewer tornadoes as
strong. The calibration table in `out/evaluation.md` shows where the gap is.

## Limits

- Reports are not storms. Areas with more people log more reports, so rural
  risk is understated, especially for hail and wind.
- The past is used as a guide to the future. Shifts in where storms happen
  (such as the eastward shift of tornado activity in recent decades) show up
  only slowly.
- A 25-mile neighborhood is not a specific house. Odds that a tornado hits one
  building are far lower.
- Alaska, Hawaii and territories are not covered yet.

## What happened to the original model

The 2024 class project (`legacy/mldak.py`) trained a Random Forest to
predict a tornado's EF rating from where and when it touched down. Its
README claimed about 90% accuracy. Re-running it (`legacy/reevaluate.py`)
showed three problems:

1. **Data leak.** The model was tuned and trained on every row, then tested
   on 20% of those same rows.
2. **Shifted labels.** EF0 alone was labeled "EF0-EF1", EF1 was labeled
   "EF2", and so on.
3. **No baseline.** About 47% of tornadoes are EF0, so guessing "EF0" every
   time already scores 47%.

| Test | Accuracy | Balanced accuracy | Always guess EF0 |
|---|---|---|---|
| Original method (leaky) | 68.6% | 74.4% | 46.7% |
| Honest random split | 52.5% | 45.7% | 46.7% |
| Honest time split (test 2013–2023) | 50.9% | 31.4% | 50.3% |

Even the leaky method gave 68.6%, not 90%, with today's data. Tested honestly
on future years, the model beats always guessing EF0 by less than one point:
where and when a tornado touches down says very little about how strong it
will be. That is why this project now answers a question the data can
support, and that people actually ask.
