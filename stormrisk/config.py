"""Hazard definitions and model settings.

Every probability this project publishes answers one question:
"In a given year, what are the odds that at least one <hazard> is reported
within 25 miles of this spot?" That is the same framing the NOAA Storm
Prediction Center uses for its outlooks and climatologies, so the numbers can
be checked against an official source.
"""

from __future__ import annotations

from dataclasses import dataclass

MILES_TO_KM = 1.609344
RADIUS_MILES = 25.0
RADIUS_KM = RADIUS_MILES * MILES_TO_KM

# H3 resolution 4 cells are about 1,770 km^2 (edge ~26 km): fine enough for a
# 25-mile neighborhood, coarse enough that the whole country fits in a few
# thousand cells and the site needs no database.
H3_RESOLUTION = 4

# Contiguous US bounding box (lat, lon). Alaska, Hawaii and Puerto Rico have
# too few reports for a stable estimate and are left out for now.
CONUS_BOUNDS = ((24.0, -125.0), (50.0, -66.0))

# Years held out to score the model. Nothing from these years is used to fit
# or tune it.
TEST_START_YEAR = 2013

# Smoothing widths (km) tried during tuning. 0 means "no smoothing".
SIGMA_GRID_KM = (0.0, 25.0, 50.0, 75.0, 100.0, 150.0, 200.0)

# Bootstrap resamples for the uncertainty range.
BOOTSTRAP_SAMPLES = 200
INTERVAL = (0.10, 0.90)


@dataclass(frozen=True)
class Hazard:
    key: str
    label: str
    source: str  # "torn", "hail" or "wind" (SPC file family)
    min_mag: float | None
    # First year used for fitting. Reporting practices changed a lot over the
    # decades (far fewer weak tornadoes and hail reports were logged before
    # Doppler radar and storm-spotter networks), so mixing eras would bias the
    # estimate low.
    start_year: int
    track: bool  # tornadoes have a path; hail and wind are points


HAZARDS: tuple[Hazard, ...] = (
    Hazard("tornado", "Any tornado", "torn", 0, 1995, True),
    Hazard("sig_tornado", "Strong tornado (EF2+)", "torn", 2, 1975, True),
    Hazard("hail", "Hail 1 inch or larger", "hail", 1.0, 2004, False),
    Hazard("sig_hail", "Hail 2 inches or larger", "hail", 2.0, 2004, False),
    Hazard("wind", "Damaging wind (58 mph+)", "wind", None, 2004, False),
    Hazard("sig_wind", "Severe wind (75 mph+)", "wind", 65.0, 2004, False),
)

HAZARDS_BY_KEY = {h.key: h for h in HAZARDS}
