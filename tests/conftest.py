from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

SPC_COLUMNS = [
    "om", "yr", "mo", "dy", "date", "time", "tz", "st", "stf", "stn", "mag", "inj", "fat",
    "loss", "closs", "slat", "slon", "elat", "elon", "len", "wid", "ns", "sn", "sg",
    "f1", "f2", "f3", "f4", "fc",
]

HOT = (35.3, -97.5)  # central Oklahoma


def spc_rows(n: int, rng: np.random.Generator, years, center=None, spread=1.5, track=True):
    rows = []
    for i in range(n):
        yr = int(rng.choice(years))
        if center is None:
            lat, lon = rng.uniform(30, 47), rng.uniform(-110, -80)
        else:
            lat, lon = center[0] + rng.normal(0, spread), center[1] + rng.normal(0, spread)
        mo, dy = int(rng.integers(3, 8)), int(rng.integers(1, 28))
        elat, elon = (lat + 0.1, lon + 0.15) if track else (0.0, 0.0)
        rows.append(
            [i, yr, mo, dy, f"{yr}-{mo:02d}-{dy:02d}", "17:30:00", 3, "OK", 40, 0,
             int(rng.integers(0, 4)), 0, 0, 0, 0, lat, lon, elat, elon, 5.0, 100, 1, 1, 1,
             109, 0, 0, 0, 0]
        )
    return pd.DataFrame(rows, columns=SPC_COLUMNS)


@pytest.fixture(scope="session")
def raw_tornadoes() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    years = np.arange(1975, 2021)
    hot = spc_rows(1200, rng, years, center=HOT)
    background = spc_rows(1500, rng, years)
    df = pd.concat([hot, background], ignore_index=True)
    df["om"] = np.arange(len(df))
    # Make sure every year has at least one report so year ranges are complete.
    return df


@pytest.fixture(scope="session")
def reports(raw_tornadoes):
    from stormrisk.sources import standardize

    return standardize(raw_tornadoes, "torn")


@pytest.fixture(scope="session")
def built(tmp_path_factory, reports):
    from stormrisk.pipeline import build

    out = tmp_path_factory.mktemp("out")
    evaluation = build(reports, out, test_start=2010)
    return out, evaluation
