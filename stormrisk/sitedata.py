"""Export the static data files the website loads.

Everything the site needs is precomputed into plain JSON files, so it can be
served from any static host with no database:

- ``risk.json`` and ``history.json``: the full risk grid and, per cell, the
  recorded reports within 25 miles of its center (open data downloads).
- ``risk-meta.json``: hazards, columns, and state and national averages.
- ``cells/<h3 res-2 cell>.json``: risk and history for the cells in one
  res-2 tile, so a page downloads only the area it shows.
- ``tracks/<h3 res-3 cell>.json``: tornado tracks, split into tiles so a page
  only downloads the area around one address.
- ``counties.json``: per county (FIPS), counts of tornado, hail and wind
  reports, deaths and injuries, and the strongest tornado.
- ``evaluation.json``: held-out scores for the "How it works" page.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import h3
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from . import config
from .model import Grid, build_grid, chord, sample_tracks, select_hazard, to_unit_xyz

TRACK_TILE_RESOLUTION = 3


def _date_code(df: pd.DataFrame) -> np.ndarray:
    return (
        df["year"].fillna(0).to_numpy(np.int64) * 10000
        + df["month"].fillna(0).to_numpy(np.int64) * 100
        + df["day"].fillna(0).to_numpy(np.int64)
    )


def _fmt_date(code: int) -> str:
    return f"{code // 10000}-{code // 100 % 100:02d}-{code % 100:02d}"


def cell_report_pairs(grid: Grid, reports: pd.DataFrame, radius_km: float = config.RADIUS_KM):
    """Unique (cell index, report row) pairs where the report came within radius of the cell center."""
    if reports.empty or len(grid) == 0:
        return np.empty(0, np.int64), np.empty(0, np.int64)
    pts = sample_tracks(reports)
    tree = cKDTree(grid.xyz)
    found = tree.query_ball_point(
        to_unit_xyz(pts["lat"].to_numpy(), pts["lon"].to_numpy()), chord(radius_km)
    )
    lengths = np.fromiter((len(f) for f in found), dtype=np.int64, count=len(found))
    if lengths.sum() == 0:
        return np.empty(0, np.int64), np.empty(0, np.int64)
    cells = np.concatenate([np.asarray(f, dtype=np.int64) for f in found if f])
    rows = np.repeat(pts["report"].to_numpy(), lengths)
    pairs = np.unique(np.column_stack([cells, rows]), axis=0)
    return pairs[:, 0], pairs[:, 1]


def cell_history(grid: Grid, reports: pd.DataFrame) -> dict:
    """Per cell and hazard: [count, first year, latest date, peak month (1-12)]."""
    out: dict[str, dict[str, list]] = {c: {} for c in grid.cells}
    for hazard in config.HAZARDS:
        sel = select_hazard(reports, hazard).reset_index(drop=True)
        if sel.empty:
            continue
        cell_idx, row_idx = cell_report_pairs(grid, sel)
        if len(cell_idx) == 0:
            continue
        frame = pd.DataFrame(
            {
                "cell": cell_idx,
                "date": _date_code(sel)[row_idx],
                "year": sel["year"].to_numpy(np.int64)[row_idx],
                "month": sel["month"].fillna(0).to_numpy(np.int64)[row_idx],
            }
        )
        grouped = frame.groupby("cell")
        stats = grouped.agg(count=("date", "size"), first=("year", "min"), latest=("date", "max"))
        peak = (
            frame[frame["month"] > 0]
            .groupby(["cell", "month"])
            .size()
            .reset_index(name="n")
            .sort_values(["cell", "n", "month"], ascending=[True, False, True])
            .drop_duplicates("cell")
            .set_index("cell")["month"]
        )
        for i, row in stats.iterrows():
            out[grid.cells[i]][hazard.key] = [
                int(row["count"]),
                int(row["first"]),
                _fmt_date(int(row["latest"])),
                int(peak.get(i, 0)),
            ]
    return out


def track_tiles(reports: pd.DataFrame, resolution: int = TRACK_TILE_RESOLUTION) -> dict[str, list]:
    """Tornado tracks grouped by every res-3 tile they pass through.

    Each track: [year, month, day, rating (-1 unknown), slat, slon, elat, elon,
    deaths, injuries, length in miles, width in yards].
    """
    torn = reports[reports["family"] == "torn"].reset_index(drop=True)
    if torn.empty:
        return {}
    pts = sample_tracks(torn)
    tiles = [h3.latlng_to_cell(a, b, resolution) for a, b in zip(pts["lat"], pts["lon"])]
    membership = pd.DataFrame({"tile": tiles, "report": pts["report"].to_numpy()}).drop_duplicates()

    def r(x, nd=3):
        return None if pd.isna(x) else round(float(x), nd)

    rows = [
        [
            int(t.year), int(t.month), int(t.day),
            -1 if pd.isna(t.mag) else int(t.mag),
            r(t.slat), r(t.slon), r(t.elat), r(t.elon),
            int(t.fatalities), int(t.injuries), r(t.length_mi, 1), r(t.width_yd, 0),
        ]
        for t in torn.itertuples(index=False)
    ]
    tiles_out: dict[str, list] = {}
    for tile, group in membership.groupby("tile"):
        tiles_out[tile] = [rows[i] for i in group["report"].to_numpy()]
    return tiles_out


def county_stats(reports: pd.DataFrame) -> dict[str, dict]:
    """Counts per county FIPS code. Tornadoes list every county they crossed."""
    df = reports[["family", "year", "month", "day", "mag", "fatalities", "injuries", "fips"]].copy()
    df["fips"] = df["fips"].fillna("").astype(str).str.split()
    df = df.explode("fips")
    df = df[df["fips"].str.len() == 5]
    df["date"] = _date_code(df)
    out: dict[str, dict] = {}
    for fips, g in df.groupby("fips"):
        t = g[g["family"] == "torn"]
        hail = g[g["family"] == "hail"]
        wind = g[g["family"] == "wind"]
        item = {
            "tornadoes": int(len(t)),
            "strong_tornadoes": int((t["mag"] >= 2).sum()),
            "deaths": int(t["fatalities"].sum()),
            "injuries": int(t["injuries"].sum()),
            "tornado_months": [int((t["month"] == m).sum()) for m in range(1, 13)],
            "hail": int(len(hail)),
            "big_hail": int((hail["mag"] >= 2).sum()),
            "wind": int(len(wind)),
            "severe_wind": int((wind["mag"] >= 65).sum()),
        }
        if len(t):
            item["first_year"] = int(t["year"].min())
            item["latest_tornado"] = _fmt_date(int(t["date"].max()))
            rated = t.dropna(subset=["mag"])
            if len(rated):
                order = rated.sort_values(["mag", "fatalities", "date"], ascending=[False, False, True])
                worst = order.iloc[0]
                item["strongest"] = {
                    "rating": int(worst["mag"]),
                    "date": _fmt_date(int(worst["date"])),
                    "deaths": int(worst["fatalities"]),
                }
        out[str(fips)] = item
    return out


def export(reports: pd.DataFrame, model_dir: Path, site_dir: Path) -> dict:
    """Write every site data file into ``site_dir``. Needs ``stormrisk build`` output in ``model_dir``."""
    if site_dir.exists():
        shutil.rmtree(site_dir)
    (site_dir / "tracks").mkdir(parents=True)
    shutil.copy(model_dir / "risk_cells.json", site_dir / "risk.json")
    shutil.copy(model_dir / "evaluation.json", site_dir / "evaluation.json")

    grid = build_grid(reports)
    dump = lambda obj: json.dumps(obj, separators=(",", ":"))  # noqa: E731
    history = cell_history(grid, reports)
    (site_dir / "history.json").write_text(dump(history), encoding="utf-8")

    risk = json.loads((model_dir / "risk_cells.json").read_text(encoding="utf-8"))
    years = reports.groupby("family")["year"].agg(["min", "max"]).astype(int).to_dict("index")
    risk_meta = {k: v for k, v in risk.items() if k != "cells"}
    risk_meta["data_years"] = years
    (site_dir / "risk-meta.json").write_text(dump(risk_meta), encoding="utf-8")
    (site_dir / "cells").mkdir()
    shards: dict[str, dict] = {}
    for cell, row in risk["cells"].items():
        shard = shards.setdefault(h3.cell_to_parent(cell, 2), {})
        shard[cell] = {"risk": row, "history": history.get(cell, {})}
    for parent, cells in shards.items():
        (site_dir / "cells" / f"{parent}.json").write_text(dump(cells), encoding="utf-8")
    tiles = track_tiles(reports)
    for tile, rows in tiles.items():
        (site_dir / "tracks" / f"{tile}.json").write_text(dump(rows), encoding="utf-8")
    counties = county_stats(reports)
    (site_dir / "counties.json").write_text(
        dump({"years": years, "counties": counties}), encoding="utf-8"
    )
    meta = {
        "tiles": len(tiles),
        "cell_shards": len(shards),
        "counties": len(counties),
        "cells": len(grid),
        "years": years,
    }
    (site_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta
