import json

import numpy as np
import pandas as pd

from stormrisk.model import hit_days
from stormrisk.sitedata import county_stats, export

from .conftest import HOT
from .test_model import line_grid, report


def test_hit_days_counts_distinct_days():
    grid = line_grid()
    rows = [report(35.0, -100.0, 2001), report(35.0, -100.0, 2001), report(35.0, -100.0, 2002)]
    df = pd.DataFrame(rows)
    df.loc[1, "day"] = 2  # second report on another day in the same year
    df.loc[2, "day"] = 1
    days = hit_days(grid, df, np.array([2001, 2002]))
    assert days[0].tolist() == [2, 1]
    assert days[1:].sum() == 0


def test_county_stats_counts_each_county_crossed():
    df = pd.DataFrame(
        [
            {"family": "torn", "year": 2000, "month": 5, "day": 3, "mag": 3, "fatalities": 2,
             "injuries": 5, "fips": "40027 40109"},
            {"family": "torn", "year": 2010, "month": 4, "day": 1, "mag": 1, "fatalities": 0,
             "injuries": 0, "fips": "40027"},
            {"family": "hail", "year": 2010, "month": 6, "day": 1, "mag": 2.5, "fatalities": 0,
             "injuries": 0, "fips": "40027"},
        ]
    )
    stats = county_stats(df)
    assert stats["40027"]["tornadoes"] == 2
    assert stats["40027"]["strong_tornadoes"] == 1
    assert stats["40027"]["big_hail"] == 1
    assert stats["40109"]["tornadoes"] == 1
    assert stats["40027"]["strongest"] == {"rating": 3, "date": "2000-05-03", "deaths": 2}
    assert stats["40027"]["latest_tornado"] == "2010-04-01"
    assert stats["40027"]["tornado_months"][4] == 1


def test_export_writes_site_files(built, reports, tmp_path):
    model_dir, _ = built
    site = tmp_path / "site"
    meta = export(reports, model_dir, site)
    assert meta["cells"] > 0 and meta["tiles"] > 0
    risk_meta = json.loads((site / "risk-meta.json").read_text())
    assert "cells" not in risk_meta and risk_meta["data_years"]["torn"]["min"] == 1975
    assert "tornado_days" in risk_meta["columns"]
    shards = list((site / "cells").glob("*.json"))
    cells = {}
    for shard in shards:
        cells.update(json.loads(shard.read_text()))
    full = json.loads((site / "risk.json").read_text())
    assert set(cells) == set(full["cells"])
    import h3

    hot = h3.latlng_to_cell(*HOT, 4)
    assert cells[hot]["history"]["tornado"][0] > 10
    tile = json.loads((site / "tracks" / f"{h3.latlng_to_cell(*HOT, 3)}.json").read_text())
    assert len(tile[0]) == 12
