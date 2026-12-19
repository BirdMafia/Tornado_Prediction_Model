import h3
import numpy as np
import pandas as pd

from stormrisk import config
from stormrisk.model import (
    Grid,
    annual_probability,
    bootstrap_interval,
    build_grid,
    haversine_km,
    hit_matrix,
    sample_tracks,
    smoothing_matrix,
)


def line_grid(n=5, spacing_deg=1.0):
    lat = np.full(n, 35.0)
    lon = -100.0 + spacing_deg * np.arange(n)
    cells = np.array([h3.latlng_to_cell(a, b, 4) for a, b in zip(lat, lon)])
    return Grid(cells=cells, lat=lat, lon=lon, state=np.array(["OK"] * n))


def report(lat, lon, year, elat=None, elon=None):
    return {
        "family": "torn", "year": year, "month": 5, "day": 1, "mag": 1,
        "slat": lat, "slon": lon, "elat": lat if elat is None else elat,
        "elon": lon if elon is None else elon, "state": "OK",
    }


def test_haversine_known_distance():
    # One degree of latitude is about 111 km.
    assert abs(haversine_km(35.0, -97.0, 36.0, -97.0) - 111.2) < 0.5


def test_sample_tracks_spacing():
    df = pd.DataFrame([report(35, -100, 2000, 35, -99), report(36, -100, 2000)])
    pts = sample_tracks(df, step_km=5)
    # ~91 km track -> ceil(91/5)+1 points; the point report gives one.
    assert (pts["report"] == 1).sum() == 1
    assert (pts["report"] == 0).sum() == int(np.ceil(haversine_km(35, -100, 35, -99) / 5)) + 1


def test_hit_matrix_respects_radius_and_year():
    grid = line_grid()
    df = pd.DataFrame([report(35.0, -100.0, 2001), report(35.0, -97.9, 2002)])
    hits = hit_matrix(grid, df, np.array([2000, 2001, 2002]))
    assert hits.shape == (5, 3)
    assert hits[0, 1] and not hits[1, 1]  # 1 degree of longitude is ~91 km > 40 km
    assert not hits[:, 0].any()
    # -97.9 is ~9 km from the cell at -98 (index 2), but ~100 km from -99.
    assert hits[2, 2] and not hits[1, 2]


def test_long_track_hits_every_cell_it_crosses():
    grid = line_grid()
    df = pd.DataFrame([report(35.0, -100.0, 2000, 35.0, -96.0)])
    assert hit_matrix(grid, df, np.array([2000])).all()


def test_smoothing_rows_sum_to_one_and_identity_at_zero():
    grid = line_grid()
    w = smoothing_matrix(grid, 100)
    assert np.allclose(np.asarray(w.sum(axis=1)).ravel(), 1)
    assert (w.diagonal() > 0).all()
    w0 = smoothing_matrix(grid, 0)
    assert np.allclose(w0.toarray(), np.eye(5))


def test_annual_probability_and_interval():
    hits = np.zeros((5, 10), dtype=bool)
    hits[0, :5] = True
    grid = line_grid()
    w = smoothing_matrix(grid, 0)
    p = annual_probability(hits, w)
    assert p[0] == 0.5 and p[1:].sum() == 0
    lo, hi = bootstrap_interval(hits, w, samples=100)
    assert lo[0] <= 0.5 <= hi[0] and lo[0] < hi[0]


def test_build_grid_keeps_cells_near_reports(reports):
    grid = build_grid(reports)
    assert len(grid) > 100
    (lat0, lon0), (lat1, lon1) = config.CONUS_BOUNDS
    assert grid.lat.min() >= lat0 - 1 and grid.lat.max() <= lat1 + 1
    # A cell in the middle of the Atlantic is never included.
    assert h3.latlng_to_cell(35.0, -60.0, 4) not in set(grid.cells)
    assert "OK" in set(grid.state) and "" not in set(grid.state)
    # Lake Michigan and Lake Erie are not land.
    assert h3.latlng_to_cell(43.5, -87.0, 4) not in set(grid.cells)
    assert h3.latlng_to_cell(42.2, -81.2, 4) not in set(grid.cells)


def test_build_grid_from_reports_at_other_resolutions(reports):
    grid = build_grid(reports, resolution=3)
    assert len(grid) > 20
    assert set(grid.state) <= {"OK", ""}
