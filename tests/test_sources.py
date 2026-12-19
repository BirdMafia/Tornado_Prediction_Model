import zipfile

import pandas as pd

from stormrisk import sources

INDEX = """
<a href="data/1950-2023_actual_tornadoes.csv">old</a>
<a href="data/1950-2024_actual_tornadoes.csv">new</a>
<a href="data/1955-2024_hail.csv">hail</a>
<a href="data/1955-2024_hail.csv.zip">hail zip</a>
<a href="data/1955-2022_wind.csv.zip">old wind</a>
<a href="data/1955-2024_wind.csv.zip">wind</a>
"""


def test_latest_file_names_picks_newest_and_zip():
    names = sources.latest_file_names(INDEX)
    assert names == {
        "torn": "1950-2024_actual_tornadoes.csv",
        "hail": "1955-2024_hail.csv.zip",
        "wind": "1955-2024_wind.csv.zip",
    }


def test_standardize_cleans_rows(raw_tornadoes):
    raw = raw_tornadoes.head(5).copy()
    raw.loc[0, "elat"] = 0.0  # missing end point
    raw.loc[0, "elon"] = 0.0
    raw.loc[1, "mag"] = -9  # unknown rating
    raw.loc[2, "sg"] = 2  # state segment of a multi-state tornado
    raw.loc[3, "slat"] = 0.0  # bad location
    out = sources.standardize(raw, "torn")
    assert len(out) == 3
    first = out.iloc[0]
    assert first["elat"] == first["slat"] and first["elon"] == first["slon"]
    assert pd.isna(out.iloc[1]["mag"])
    assert out.iloc[0]["fips"] == "40109"
    assert out.iloc[0]["hour"] == 17


def test_find_local_prefers_newest(tmp_path, raw_tornadoes):
    (tmp_path / "1950-2099_actual_tornadoes.csv").write_text("x")
    found = sources.find_local(tmp_path)
    assert found["torn"].name == "1950-2099_actual_tornadoes.csv"


def test_load_reports_reads_zip(tmp_path, raw_tornadoes):
    path = tmp_path / "1955-2020_hail.csv.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("1955-2020_hail.csv", raw_tornadoes.head(20).to_csv(index=False))
    out = sources.load_reports({"hail": path})
    assert len(out) == 20
    assert set(out["family"]) == {"hail"}
    assert list(out.columns) == sources.STANDARD_COLUMNS
