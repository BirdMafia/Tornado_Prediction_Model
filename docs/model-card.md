# Model card: Storm Risk v0.1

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

1. **Grid.** H3 resolution 4 hexagons (about 1,770 km²). Only cells with a
   report in or next to them are kept, which leaves out ocean, Canada and
   Mexico so smoothing doesn't drag coasts and borders down.
2. **Hits.** Tornado tracks are sampled every 5 km. A cell is "hit" in a year
   if any sample or report point lies within 25 miles of its center.
3. **Raw odds.** Share of years in the fitting period with a hit.
4. **Smoothing.** A Gaussian kernel over neighboring cells. Its width is tuned
   on training years only: fit on the first two thirds, score on the last
   third, pick the width with the lowest Brier score.
5. **Range.** Whole years are resampled 200 times, and the 10th to 90th
   percentile of the result is reported. Storm years are lumpy (one outbreak
   can dominate), so resampling years is more honest than resampling reports.

Fitting periods start where reporting became consistent: 1995 for all
tornadoes, 1975 for EF2+, 2004 for hail and wind.

## Evaluation

All years from 2013 onward are held out. They are not used to fit or tune
anything. Each cell's predicted odds are scored against what happened in
every held-out year.

Tornado results from the bundled 1950–2023 file:

| Hazard | Smoothing | Brier | Skill vs national avg | Skill vs raw history | AUC | Mean predicted | Mean observed |
|---|---|---|---|---|---|---|---|
| Any tornado | 50 km | 0.1479 | 28.6% | 2.4% | 0.834 | 32.4% | 29.1% |
| Strong tornado (EF2+) | 100 km | 0.0563 | 10.5% | 2.5% | 0.835 | 8.1% | 6.7% |

**Reading this.** The map is much better than one national number and a bit
better than each cell's raw history, which shows the smoothing helps. The
model slightly over-predicts in the held-out years (32.4% vs 29.1% for any
tornado). Part of that is real year-to-year variation, and for EF2+ part is
the 2007 switch to the Enhanced Fujita scale, which rates fewer tornadoes as
strong. The calibration table in `out/evaluation.md` shows where the gap is.

Hail and wind results come from the full NOAA download and appear in the CI
job summary and `out/evaluation.md`.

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
