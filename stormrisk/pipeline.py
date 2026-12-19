"""Fit, test and export the storm risk grid."""

from __future__ import annotations

import datetime as dt
import gzip
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__, config
from .model import (
    Grid,
    annual_probability,
    bootstrap_interval,
    build_grid,
    hit_days,
    select_hazard,
    smoothing_matrix,
)

EPS = 1e-4


# --------------------------------------------------------------------------- scoring

def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def log_loss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(p, EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def roc_auc(p: np.ndarray, y: np.ndarray) -> float | None:
    pos, neg = y.sum(), (1 - y).sum()
    if pos == 0 or neg == 0:
        return None
    ranks = pd.Series(p).rank(method="average").to_numpy()
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def reliability(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    """Predicted vs observed frequency, in equal-count bins of the prediction."""
    order = np.argsort(p, kind="stable")
    rows = []
    for chunk in np.array_split(order, bins):
        if len(chunk) == 0:
            continue
        rows.append(
            {
                "predicted": round(float(p[chunk].mean()), 4),
                "observed": round(float(y[chunk].mean()), 4),
                "n": int(len(chunk)),
            }
        )
    return rows


def score(p_cells: np.ndarray, hits: np.ndarray) -> dict:
    """Score one probability per cell against every (cell, year) outcome."""
    n_years = hits.shape[1]
    p = np.repeat(p_cells, n_years)
    y = hits.reshape(-1).astype(float)
    return {
        "brier": round(brier(p, y), 5),
        "log_loss": round(log_loss(p, y), 5),
        "auc": None if (a := roc_auc(p, y)) is None else round(a, 4),
        "mean_predicted": round(float(p.mean()), 4),
        "mean_observed": round(float(y.mean()), 4),
    }


def skill(model: float, reference: float) -> float | None:
    if reference == 0:
        return None
    return round(1 - model / reference, 4)


# --------------------------------------------------------------------------- evaluation

@dataclass
class HazardResult:
    key: str
    label: str
    fit_years: list[int]
    train_years: list[int]
    test_years: list[int]
    sigma_km: float
    tuning: dict[str, float] = field(default_factory=dict)
    test: dict = field(default_factory=dict)
    baselines: dict = field(default_factory=dict)
    brier_skill: dict = field(default_factory=dict)
    reliability: list[dict] = field(default_factory=list)


class WeightCache:
    def __init__(self, grid: Grid):
        self.grid = grid
        self._cache: dict[float, object] = {}

    def __call__(self, sigma: float):
        if sigma not in self._cache:
            self._cache[sigma] = smoothing_matrix(self.grid, sigma)
        return self._cache[sigma]


def split_years(start: int, last: int, test_start: int) -> tuple[np.ndarray, np.ndarray]:
    train = np.arange(start, min(test_start, last + 1))
    test = np.arange(max(test_start, start), last + 1)
    return train, test


def evaluate_hazard(
    hazard: config.Hazard,
    grid: Grid,
    reports: pd.DataFrame,
    weights: WeightCache,
    last_year: int,
    test_start: int = config.TEST_START_YEAR,
    sigma_grid: tuple[float, ...] = config.SIGMA_GRID_KM,
) -> tuple[HazardResult, np.ndarray]:
    """Tune and test on held-out years. Returns the result and the full-period storm-day counts."""
    selected = select_hazard(reports, hazard)
    all_years = np.arange(hazard.start_year, last_year + 1)
    days = hit_days(grid, selected, all_years)
    hits = days > 0
    train, test = split_years(hazard.start_year, last_year, test_start)
    tr = hits[:, : len(train)]
    te = hits[:, len(train):]

    # Tune the smoothing width inside the training years only: fit on the
    # first two thirds, check on the last third.
    cut = max(1, int(round(len(train) * 2 / 3)))
    fit_part, val_part = tr[:, :cut], tr[:, cut:]
    tuning = {}
    for sigma in sigma_grid:
        p = annual_probability(fit_part, weights(sigma))
        tuning[str(sigma)] = brier(np.repeat(p, val_part.shape[1]), val_part.reshape(-1).astype(float))
    best_sigma = float(min(tuning, key=tuning.get)) if val_part.shape[1] else sigma_grid[0]

    result = HazardResult(
        key=hazard.key,
        label=hazard.label,
        fit_years=[int(all_years[0]), int(all_years[-1])],
        train_years=[int(train[0]), int(train[-1])] if len(train) else [],
        test_years=[int(test[0]), int(test[-1])] if len(test) else [],
        sigma_km=best_sigma,
        tuning={k: round(v, 6) for k, v in tuning.items()},
    )
    if te.shape[1] == 0:
        return result, days

    p_model = annual_probability(tr, weights(best_sigma))
    p_raw = annual_probability(tr, weights(0.0))
    p_flat = np.full(len(grid), tr.mean())
    result.test = score(p_model, te)
    result.baselines = {"raw_cell_history": score(p_raw, te), "national_average": score(p_flat, te)}
    result.brier_skill = {
        "vs_national_average": skill(result.test["brier"], result.baselines["national_average"]["brier"]),
        "vs_raw_cell_history": skill(result.test["brier"], result.baselines["raw_cell_history"]["brier"]),
    }
    result.reliability = reliability(np.repeat(p_model, te.shape[1]), te.reshape(-1).astype(float))
    return result, days


# --------------------------------------------------------------------------- build

def build(reports: pd.DataFrame, out_dir: Path, test_start: int = config.TEST_START_YEAR) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    grid = build_grid(reports)
    weights = WeightCache(grid)
    last_year_by_family = reports.groupby("family")["year"].max().to_dict()

    results: list[HazardResult] = []
    columns: list[str] = []
    values: list[np.ndarray] = []
    for hazard in config.HAZARDS:
        if hazard.source not in last_year_by_family:
            continue
        last_year = int(last_year_by_family[hazard.source])
        result, days = evaluate_hazard(hazard, grid, reports, weights, last_year, test_start)
        results.append(result)
        # Final estimate uses every year of the modern era, test years included.
        w = weights(result.sigma_km)
        hits = days > 0
        p = annual_probability(hits, w)
        lo, hi = bootstrap_interval(hits, w)
        # Average number of days a year with a report nearby. Unlike the
        # yes/no odds, this keeps separating places where storms come every year.
        per_year = np.asarray(w @ days.mean(axis=1)).ravel()
        columns += [hazard.key, f"{hazard.key}_lo", f"{hazard.key}_hi", f"{hazard.key}_days"]
        values += [p, lo, hi, per_year]

    table = np.column_stack(values) if values else np.empty((len(grid), 0))
    national = {
        c: round(float(table[:, i].mean()), 4)
        for i, c in enumerate(columns)
        if not c.endswith(("_lo", "_hi"))
    }
    states: dict[str, dict[str, float]] = {}
    for state in sorted(set(grid.state) - {""}):
        mask = grid.state == state
        states[state] = {
            c: round(float(table[mask, i].mean()), 4)
            for i, c in enumerate(columns)
            if not c.endswith(("_lo", "_hi"))
        }

    generated = dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()
    risk = {
        "version": __version__,
        "generated": generated,
        "h3_resolution": config.H3_RESOLUTION,
        "radius_miles": config.RADIUS_MILES,
        "columns": ["state"] + columns,
        "hazards": [
            {"key": r.key, "label": r.label, "years": r.fit_years, "sigma_km": r.sigma_km}
            for r in results
        ],
        "national_average": national,
        "state_average": states,
        "cells": {
            cell: [grid.state[i]] + [round(float(v), 4) for v in table[i]]
            for i, cell in enumerate(grid.cells)
        },
    }
    (out_dir / "risk_cells.json").write_text(json.dumps(risk, separators=(",", ":")), encoding="utf-8")

    evaluation = {
        "version": __version__,
        "generated": generated,
        "question": f"Chance of at least one report within {config.RADIUS_MILES:g} miles in a year",
        "test_start_year": test_start,
        "cells": len(grid),
        "hazards": [asdict(r) for r in results],
    }
    (out_dir / "evaluation.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    (out_dir / "evaluation.md").write_text(render_markdown(evaluation), encoding="utf-8")

    with gzip.open(out_dir / "reports.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        reports.to_csv(fh, index=False)
    return evaluation


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def render_markdown(evaluation: dict) -> str:
    lines = [
        "# Storm risk model: held-out evaluation",
        "",
        f"Question: {evaluation['question']}.",
        f"Grid: {evaluation['cells']:,} H3 cells over the contiguous US. "
        f"Test years start in {evaluation['test_start_year']} and are never used for fitting or tuning.",
        "",
        "Brier score: lower is better. Skill: share of the baseline's error removed (higher is better).",
        "",
        "| Hazard | Train | Test | Smoothing | Brier | Skill vs national avg | Skill vs raw cell history "
        "| AUC | Predicted | Observed |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for h in evaluation["hazards"]:
        if not h["test"]:
            continue
        lines.append(
            f"| {h['label']} | {h['train_years'][0]}–{h['train_years'][1]} "
            f"| {h['test_years'][0]}–{h['test_years'][1]} | {h['sigma_km']:g} km "
            f"| {h['test']['brier']:.4f} | {_pct(h['brier_skill']['vs_national_average'])} "
            f"| {_pct(h['brier_skill']['vs_raw_cell_history'])} | {h['test']['auc']} "
            f"| {_pct(h['test']['mean_predicted'])} | {_pct(h['test']['mean_observed'])} |"
        )
    lines += [
        "",
        "Predicted and Observed are the average yearly chance across all cells. A gap between them "
        "shows drift between eras, mostly in how storms are reported and rated (for example the "
        "switch from the F to the EF scale in 2007), rather than a change in the storms themselves.",
        "",
    ]
    return "\n".join(lines)
