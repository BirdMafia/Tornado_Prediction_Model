"""Download and load NOAA Storm Prediction Center (SPC) severe report files.

SPC publishes one quality-controlled CSV per hazard family at
https://www.spc.noaa.gov/wcm/ : tornadoes since 1950, hail and damaging wind
since 1955. All three share the same column layout, which keeps loading simple.
The data is a US government work in the public domain.
"""

from __future__ import annotations

import io
import re
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

SPC_INDEX_URL = "https://www.spc.noaa.gov/wcm/"
SPC_DATA_URL = "https://www.spc.noaa.gov/wcm/data/"
USER_AGENT = "stormrisk/0.2 (+https://github.com/birdmafia/tornado_prediction_model)"

FAMILIES = {"torn": "actual_tornadoes", "hail": "hail", "wind": "wind"}
_FILE_RE = re.compile(r"(\d{4})-(\d{4})_(actual_tornadoes|hail|wind)\.csv(?:\.zip)?")

# Bundled copy of the tornado file so the project works offline.
SEED_DIR = Path(__file__).resolve().parent.parent / "data" / "seed"

STANDARD_COLUMNS = [
    "family", "year", "month", "day", "hour", "state", "mag",
    "slat", "slon", "elat", "elon", "length_mi", "width_yd",
    "injuries", "fatalities", "fips",
]


def _get(url: str, timeout: float = 120.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https host)
        return resp.read()


def latest_file_names(index_html: str) -> dict[str, str]:
    """Pick the newest file name per family from the SPC data page."""
    best: dict[str, tuple[int, str]] = {}
    for match in _FILE_RE.finditer(index_html):
        end_year, kind, name = int(match.group(2)), match.group(3), match.group(0)
        family = next(f for f, k in FAMILIES.items() if k == kind)
        current = best.get(family)
        # Prefer the newest year; for equal years prefer the zip (smaller download).
        if current is None or (end_year, name.endswith(".zip")) > (
            current[0], current[1].endswith(".zip")
        ):
            best[family] = (end_year, name)
    return {family: name for family, (_, name) in best.items()}


def fetch(cache_dir: Path, families: tuple[str, ...] = ("torn", "hail", "wind")) -> dict[str, Path]:
    """Download the newest SPC file for each family into ``cache_dir``."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    names = latest_file_names(_get(SPC_INDEX_URL).decode("utf-8", "replace"))
    paths: dict[str, Path] = {}
    for family in families:
        if family not in names:
            raise RuntimeError(f"No {FAMILIES[family]} file listed on {SPC_INDEX_URL}")
        target = cache_dir / names[family]
        if not target.exists():
            data = _get(SPC_DATA_URL + names[family])
            tmp = target.with_suffix(target.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(target)
        paths[family] = target
    return paths


def find_local(cache_dir: Path) -> dict[str, Path]:
    """Newest cached file per family, falling back to the bundled seed data."""
    found: dict[str, tuple[int, Path]] = {}
    for folder in (SEED_DIR, cache_dir):
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            match = _FILE_RE.fullmatch(path.name)
            if not match:
                continue
            family = next(f for f, k in FAMILIES.items() if k == match.group(3))
            end_year = int(match.group(2))
            if family not in found or end_year >= found[family][0]:
                found[family] = (end_year, path)
    return {family: path for family, (_, path) in found.items()}


def _read_csv(path: Path) -> pd.DataFrame:
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            member = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            return pd.read_csv(io.BytesIO(zf.read(member)), low_memory=False)
    return pd.read_csv(path, low_memory=False)


def standardize(raw: pd.DataFrame, family: str) -> pd.DataFrame:
    """Turn one SPC file into the project's standard report table."""
    df = raw.copy()
    df.columns = [c.strip().lower() for c in df.columns]
    if family == "torn" and "sg" in df.columns:
        # sg=1 is the whole track; sg=2 rows are per-state pieces of the same
        # tornado and would double count it.
        df = df[df["sg"].isin([1, -9])]

    num = lambda col: pd.to_numeric(df[col], errors="coerce")  # noqa: E731
    slat, slon = num("slat"), num("slon")
    elat, elon = num("elat"), num("elon")
    # Missing end points are stored as 0; treat them as a single point.
    no_end = (elat == 0) | (elon == 0) | elat.isna() | elon.isna()
    elat = elat.where(~no_end, slat)
    elon = elon.where(~no_end, slon)

    hour = pd.to_datetime(df["time"].astype(str).str.strip(), format="%H:%M:%S", errors="coerce")
    fips_cols = [c for c in ("f1", "f2", "f3", "f4") if c in df.columns]
    stf = num("stf").fillna(0).astype(int)

    def fips_list(row_idx: int) -> str:
        codes = []
        for col in fips_cols:
            county = df[col].iloc[row_idx]
            try:
                county = int(county)
            except (TypeError, ValueError):
                continue
            if county > 0:
                codes.append(f"{stf.iloc[row_idx]:02d}{county:03d}")
        return " ".join(codes)

    out = pd.DataFrame(
        {
            "family": family,
            "year": num("yr").astype("Int64"),
            "month": num("mo").astype("Int64"),
            "day": num("dy").astype("Int64"),
            "hour": hour.dt.hour.astype("Int64"),
            "state": df["st"].astype(str).str.strip(),
            "mag": num("mag"),
            "slat": slat,
            "slon": slon,
            "elat": elat,
            "elon": elon,
            "length_mi": num("len") if "len" in df.columns else np.nan,
            "width_yd": num("wid") if "wid" in df.columns else np.nan,
            "injuries": num("inj").fillna(0).astype(int),
            "fatalities": num("fat").fillna(0).astype(int),
            "fips": [fips_list(i) for i in range(len(df))] if fips_cols else "",
        }
    )
    # Unknown magnitude is stored as -9.
    out.loc[out["mag"] < 0, "mag"] = np.nan
    valid = out["slat"].between(15, 72) & out["slon"].between(-180, -60) & out["year"].notna()
    return out[valid].reset_index(drop=True)


def load_reports(paths: dict[str, Path]) -> pd.DataFrame:
    frames = [standardize(_read_csv(path), family) for family, path in sorted(paths.items())]
    if not frames:
        raise RuntimeError("No SPC report files found. Run `stormrisk fetch` first.")
    return pd.concat(frames, ignore_index=True)[STANDARD_COLUMNS]
