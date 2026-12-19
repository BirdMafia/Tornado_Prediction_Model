"""Answer "what is the storm risk here?" for one point."""

from __future__ import annotations

import json
from pathlib import Path

import h3
import numpy as np
import pandas as pd

from . import config
from .model import haversine_km, sample_tracks, select_hazard

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load_risk(out_dir: Path) -> dict:
    return json.loads((out_dir / "risk_cells.json").read_text(encoding="utf-8"))


def load_reports(out_dir: Path) -> pd.DataFrame:
    return pd.read_csv(out_dir / "reports.csv.gz", dtype={"fips": str})


def nearest_cell(risk: dict, lat: float, lon: float) -> str | None:
    cell = h3.latlng_to_cell(lat, lon, risk["h3_resolution"])
    if cell in risk["cells"]:
        return cell
    # Fall back to the closest cell within two rings (e.g. right on a coast).
    for k in (1, 2):
        ring = [c for c in h3.grid_ring(cell, k) if c in risk["cells"]]
        if ring:
            return min(ring, key=lambda c: h3.great_circle_distance(h3.cell_to_latlng(c), (lat, lon)))
    return None


def history_near(
    reports: pd.DataFrame, lat: float, lon: float, radius_miles: float = config.RADIUS_MILES
) -> dict:
    """Every report whose track or point came within ``radius_miles``."""
    radius_km = radius_miles * config.MILES_TO_KM
    # Cheap box filter first.
    pad_lat = radius_km / 111.0 + 1.0
    pad_lon = pad_lat / max(np.cos(np.radians(lat)), 0.2)
    box = reports[
        (np.minimum(reports["slat"], reports["elat"]) <= lat + pad_lat)
        & (np.maximum(reports["slat"], reports["elat"]) >= lat - pad_lat)
        & (np.minimum(reports["slon"], reports["elon"]) <= lon + pad_lon)
        & (np.maximum(reports["slon"], reports["elon"]) >= lon - pad_lon)
    ].reset_index(drop=True)
    pts = sample_tracks(box)
    close = haversine_km(pts["lat"].to_numpy(), pts["lon"].to_numpy(), lat, lon) <= radius_km
    near = box.iloc[np.unique(pts.loc[close, "report"].to_numpy())]

    summary: dict[str, dict] = {}
    for hazard in config.HAZARDS:
        sel = select_hazard(near, hazard)
        if sel.empty:
            summary[hazard.key] = {"count": 0}
            continue
        months = sel["month"].dropna().astype(int)
        latest = sel.sort_values(["year", "month", "day"]).iloc[-1]
        summary[hazard.key] = {
            "count": int(len(sel)),
            "since": int(sel["year"].min()),
            "latest": f"{int(latest['year'])}-{int(latest['month']):02d}-{int(latest['day']):02d}",
            "peak_month": MONTHS[int(months.mode().iloc[0]) - 1] if not months.empty else None,
        }
    tornadoes = near[near["family"] == "torn"]
    if not tornadoes.empty and tornadoes["mag"].notna().any():
        strongest = tornadoes.loc[tornadoes["mag"].idxmax()]
        summary["strongest_tornado"] = {
            "rating": f"(E)F{int(strongest['mag'])}",
            "date": f"{int(strongest['year'])}-{int(strongest['month']):02d}-{int(strongest['day']):02d}",
            "fatalities": int(strongest["fatalities"]),
        }
    return summary


def lookup(out_dir: Path, lat: float, lon: float, with_history: bool = True) -> dict:
    risk = load_risk(out_dir)
    cell = nearest_cell(risk, lat, lon)
    result: dict = {"lat": lat, "lon": lon, "cell": cell, "radius_miles": risk["radius_miles"]}
    if cell is None:
        result["error"] = "Outside the area this model covers (contiguous US)."
        return result
    row = dict(zip(risk["columns"], risk["cells"][cell]))
    state = row.pop("state")
    result["state"] = state or None
    hazards = {}
    for h in risk["hazards"]:
        key = h["key"]
        days_key = f"{key}_days"
        # Compare storm days, not odds: odds stop at 100% in the busiest places.
        national_days = risk["national_average"].get(days_key) or 0
        hazards[key] = {
            "label": h["label"],
            "annual_chance": row[key],
            "range": [row[f"{key}_lo"], row[f"{key}_hi"]],
            "days_per_year": row.get(days_key),
            "times_national_average": (
                round(row[days_key] / national_days, 2) if national_days and days_key in row else None
            ),
            "state_average": risk["state_average"].get(state, {}).get(key),
            "based_on_years": h["years"],
        }
    result["hazards"] = hazards
    if with_history and (out_dir / "reports.csv.gz").exists():
        result["history"] = history_near(load_reports(out_dir), lat, lon, risk["radius_miles"])
    return result


def format_text(result: dict) -> str:
    if "error" in result:
        return result["error"]
    lines = [
        f"Storm risk near {result['lat']:.4f}, {result['lon']:.4f}"
        + (f" ({result['state']})" if result.get("state") else ""),
        f"Chance of at least one report within {result['radius_miles']:g} miles in a typical year:",
        "",
    ]
    for h in result["hazards"].values():
        lo, hi = h["range"]
        ratio = h["times_national_average"]
        days = h.get("days_per_year")
        lines.append(
            f"  {h['label']:<28} {h['annual_chance'] * 100:5.1f}%  "
            f"(range {lo * 100:.1f}–{hi * 100:.1f}%"
            + (f", {days:.1f} days a year" if days is not None and days >= 0.1 else "")
            + (f", once every {1 / days:.0f} years" if days is not None and 0 < days < 0.1 else "")
            + (f", {ratio:.2g}x US average" if ratio is not None else "")
            + ")"
        )
    history = result.get("history")
    if history:
        lines += ["", "Recorded history within that radius:"]
        for key, h in result["hazards"].items():
            item = history.get(key, {})
            if item.get("count"):
                lines.append(
                    f"  {h['label']:<28} {item['count']:5d} since {item['since']}, "
                    f"latest {item['latest']}, peak month {item['peak_month']}"
                )
        if "strongest_tornado" in history:
            s = history["strongest_tornado"]
            lines.append(f"  Strongest tornado: {s['rating']} on {s['date']} ({s['fatalities']} deaths)")
    lines += [
        "",
        "Historical odds, not a forecast or insurance advice. Source: NOAA Storm Prediction Center.",
    ]
    return "\n".join(lines)
