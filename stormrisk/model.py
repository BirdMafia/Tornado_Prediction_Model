"""The storm risk model.

For each hexagon cell we ask: in what share of years was at least one report
of this hazard within 25 miles of the cell's center? That share is the
historical annual probability. Raw shares are noisy for a single cell, so they
are smoothed with a Gaussian kernel over neighboring cells. How much to smooth
is chosen by testing on years the model did not see, never by eye.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.spatial import cKDTree

from . import config

EARTH_RADIUS_KM = 6371.0088
TRACK_STEP_KM = 5.0


# --------------------------------------------------------------------------- geometry

def to_unit_xyz(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    lat_r, lon_r = np.radians(lat), np.radians(lon)
    cos_lat = np.cos(lat_r)
    return np.column_stack([cos_lat * np.cos(lon_r), cos_lat * np.sin(lon_r), np.sin(lat_r)])


def chord(km: float) -> float:
    """Straight-line distance on the unit sphere for a surface distance in km."""
    return 2.0 * np.sin(km / (2.0 * EARTH_RADIUS_KM))


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def sample_tracks(reports: pd.DataFrame, step_km: float = TRACK_STEP_KM) -> pd.DataFrame:
    """Points every ``step_km`` along each straight start-to-end track.

    Returns columns ``report`` (row position in ``reports``), ``lat``, ``lon``.
    Hail and wind reports have identical start and end, so they give one point.
    """
    slat, slon = reports["slat"].to_numpy(float), reports["slon"].to_numpy(float)
    elat, elon = reports["elat"].to_numpy(float), reports["elon"].to_numpy(float)
    length = haversine_km(slat, slon, elat, elon)
    n = np.maximum(1, np.ceil(length / step_km).astype(int) + 1)
    idx = np.repeat(np.arange(len(reports)), n)
    # Position 0..1 along each track.
    starts = np.repeat(np.cumsum(n) - n, n)
    frac = (np.arange(n.sum()) - starts) / np.maximum(np.repeat(n, n) - 1, 1)
    lat = slat[idx] + (elat[idx] - slat[idx]) * frac
    lon = slon[idx] + (elon[idx] - slon[idx]) * frac
    return pd.DataFrame({"report": idx, "lat": lat, "lon": lon})


# --------------------------------------------------------------------------- grid

@dataclass
class Grid:
    cells: np.ndarray  # H3 ids (str)
    lat: np.ndarray
    lon: np.ndarray
    state: np.ndarray  # most common state of nearby reports ("" if none)

    def __len__(self) -> int:
        return len(self.cells)

    @property
    def xyz(self) -> np.ndarray:
        return to_unit_xyz(self.lat, self.lon)

    def index(self) -> dict[str, int]:
        return {c: i for i, c in enumerate(self.cells)}


LAND_CELLS = Path(__file__).resolve().parent.parent / "data" / "land_cells_r4.csv"


def build_grid(reports: pd.DataFrame, resolution: int = config.H3_RESOLUTION) -> Grid:
    """Land cells of the contiguous US, each with its state.

    The list comes from ``data/land_cells_r4.csv`` (made from US Census state
    outlines by ``site/scripts/land-cells.mjs``). Keeping lakes, ocean,
    Canada and Mexico out matters: their zero report counts would drag
    shoreline and border estimates down when smoothed. For other resolutions,
    cells with reports in them (plus small inland holes) are used instead.
    """
    if resolution == 4 and LAND_CELLS.exists():
        land = pd.read_csv(LAND_CELLS, dtype=str, keep_default_na=False)
        cells = land["cell"].to_numpy()
        states = land["state"].to_numpy()
    else:
        cells, states = _cells_from_reports(reports, resolution)
    centers = np.array([h3.cell_to_latlng(c) for c in cells]) if len(cells) else np.empty((0, 2))
    return Grid(cells=np.asarray(cells), lat=centers[:, 0], lon=centers[:, 1], state=np.asarray(states))


def _cells_from_reports(reports: pd.DataFrame, resolution: int) -> tuple[np.ndarray, np.ndarray]:
    (lat0, lon0), (lat1, lon1) = config.CONUS_BOUNDS
    box = h3.LatLngPoly([(lat0, lon0), (lat0, lon1), (lat1, lon1), (lat1, lon0)])
    in_box = set(h3.polygon_to_cells(box, resolution))

    inside = reports["slat"].between(lat0, lat1) & reports["slon"].between(lon0, lon1)
    pts = reports.loc[inside, ["slat", "slon", "state"]]
    report_cells = [h3.latlng_to_cell(a, b, resolution) for a, b in zip(pts["slat"], pts["slon"])]
    counts = pd.DataFrame({"cell": report_cells, "state": pts["state"].to_numpy()})

    covered: set[str] = set(counts["cell"].unique()) & in_box
    for _ in range(2):
        candidates = {n for c in covered for n in h3.grid_ring(c, 1)} - covered
        covered |= {
            c for c in candidates if c in in_box and sum(n in covered for n in h3.grid_ring(c, 1)) >= 4
        }
    cells = np.array(sorted(covered))

    # Most common state among reports in each cell's 1-ring.
    by_cell = counts.groupby(["cell", "state"]).size()
    state_votes: dict[str, dict[str, int]] = {}
    for (cell, state), n in by_cell.items():
        for neighbor in h3.grid_disk(cell, 1):
            votes = state_votes.setdefault(neighbor, {})
            votes[state] = votes.get(state, 0) + int(n)
    states = np.array(
        [max(state_votes[c].items(), key=lambda kv: kv[1])[0] if c in state_votes else "" for c in cells]
    )
    return cells, states


# --------------------------------------------------------------------------- hits

def select_hazard(reports: pd.DataFrame, hazard: config.Hazard) -> pd.DataFrame:
    sel = reports[reports["family"] == hazard.source]
    if hazard.min_mag is not None:
        sel = sel[sel["mag"] >= hazard.min_mag]
    return sel


def hit_days(
    grid: Grid,
    reports: pd.DataFrame,
    years: np.ndarray,
    radius_km: float = config.RADIUS_KM,
) -> np.ndarray:
    """Count (cells x years) of distinct days with a report within ``radius_km`` of the cell center."""
    days = np.zeros((len(grid), len(years)), dtype=np.int32)
    if reports.empty or len(grid) == 0:
        return days
    year_pos = {int(y): i for i, y in enumerate(years)}
    reports = reports[reports["year"].isin(list(year_pos))].reset_index(drop=True)
    if reports.empty:
        return days
    pts = sample_tracks(reports)
    tree = cKDTree(grid.xyz)
    found = tree.query_ball_point(
        to_unit_xyz(pts["lat"].to_numpy(), pts["lon"].to_numpy()), chord(radius_km)
    )
    lengths = np.fromiter((len(f) for f in found), dtype=np.int64, count=len(found))
    if lengths.sum() == 0:
        return days
    cells = np.concatenate([np.asarray(f, dtype=np.int64) for f in found if f])
    rep = np.repeat(pts["report"].to_numpy(), lengths)
    year = reports["year"].to_numpy(dtype=np.int64)[rep]
    month = reports["month"].fillna(0).to_numpy(dtype=np.int64)[rep]
    day = reports["day"].fillna(0).to_numpy(dtype=np.int64)[rep]
    date_code = year * 10000 + month * 100 + day
    pairs = np.unique(np.column_stack([cells, date_code]), axis=0)
    ypos = np.searchsorted(np.asarray(years), pairs[:, 1] // 10000)
    np.add.at(days, (pairs[:, 0], ypos), 1)
    return days


def hit_matrix(
    grid: Grid,
    reports: pd.DataFrame,
    years: np.ndarray,
    radius_km: float = config.RADIUS_KM,
) -> np.ndarray:
    """Boolean (cells x years): was any report within ``radius_km`` of the cell center?"""
    return hit_days(grid, reports, years, radius_km) > 0


# --------------------------------------------------------------------------- smoothing

def smoothing_matrix(grid: Grid, sigma_km: float) -> sparse.csr_matrix:
    """Row-normalized Gaussian weights between cells, cut off at 3 sigma."""
    n = len(grid)
    if sigma_km <= 0 or n == 0:
        return sparse.identity(n, format="csr")
    tree = cKDTree(grid.xyz)
    dist = tree.sparse_distance_matrix(tree, chord(3 * sigma_km), output_type="coo_matrix")
    off_diag = dist.row != dist.col
    rows, cols = dist.row[off_diag], dist.col[off_diag]
    # Convert chord length back to surface km.
    km = 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(dist.data[off_diag] / 2, 0, 1))
    w = sparse.coo_matrix((np.exp(-0.5 * (km / sigma_km) ** 2), (rows, cols)), shape=(n, n))
    w = (w + sparse.identity(n)).tocsr()  # each cell counts itself with weight 1
    row_sums = np.asarray(w.sum(axis=1)).ravel()
    return sparse.diags(1.0 / row_sums) @ w


def annual_probability(hits: np.ndarray, weights: sparse.csr_matrix) -> np.ndarray:
    """Smoothed share of years with at least one hit."""
    if hits.shape[1] == 0:
        return np.zeros(hits.shape[0])
    return np.asarray(weights @ hits.mean(axis=1)).ravel()


def bootstrap_interval(
    hits: np.ndarray,
    weights: sparse.csr_matrix,
    samples: int = config.BOOTSTRAP_SAMPLES,
    interval: tuple[float, float] = config.INTERVAL,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Range of the estimate when the set of years is resampled.

    Storm years are lumpy (one outbreak year can dominate), so resampling whole
    years gives an honest sense of how much the estimate could move.
    """
    n_years = hits.shape[1]
    if n_years == 0:
        zeros = np.zeros(hits.shape[0])
        return zeros, zeros
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_years, size=(samples, n_years))
    year_weights = np.zeros((n_years, samples))
    for b in range(samples):
        year_weights[:, b] = np.bincount(draws[b], minlength=n_years) / n_years
    raw = hits.astype(float) @ year_weights  # cells x samples
    smoothed = np.asarray(weights @ raw)
    lo, hi = np.quantile(smoothed, interval, axis=1)
    return lo, hi
