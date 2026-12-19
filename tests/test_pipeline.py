import json

import numpy as np

from stormrisk import cli
from stormrisk.lookup import format_text, lookup
from stormrisk.pipeline import brier, reliability, roc_auc, split_years

from .conftest import HOT


def test_scoring_helpers():
    y = np.array([0, 0, 1, 1], dtype=float)
    assert brier(np.array([0, 0, 1, 1.0]), y) == 0
    assert roc_auc(np.array([0.1, 0.2, 0.8, 0.9]), y) == 1.0
    assert roc_auc(np.array([0.5, 0.5]), np.array([1.0, 1.0])) is None
    rows = reliability(np.linspace(0, 1, 100), (np.linspace(0, 1, 100) > 0.5).astype(float), bins=4)
    assert len(rows) == 4 and sum(r["n"] for r in rows) == 100


def test_split_years_never_overlap():
    train, test = split_years(1995, 2024, 2013)
    assert train[-1] == 2012 and test[0] == 2013 and test[-1] == 2024
    assert not set(train) & set(test)


def test_build_outputs_and_beats_flat_baseline(built):
    out, evaluation = built
    for name in ("risk_cells.json", "evaluation.json", "evaluation.md", "reports.csv.gz"):
        assert (out / name).exists()
    by_key = {h["key"]: h for h in evaluation["hazards"]}
    tornado = by_key["tornado"]
    assert tornado["train_years"] == [1995, 2009]
    assert tornado["test_years"] == [2010, 2020]
    # The synthetic data has a real hot spot, so a map should beat one flat number.
    assert tornado["brier_skill"]["vs_national_average"] > 0
    assert tornado["test"]["auc"] > 0.6


def test_risk_file_shape(built):
    out, _ = built
    risk = json.loads((out / "risk_cells.json").read_text())
    assert risk["columns"][0] == "state"
    row = next(iter(risk["cells"].values()))
    assert len(row) == len(risk["columns"])
    keys = [h["key"] for h in risk["hazards"]]
    assert keys == ["tornado", "sig_tornado"]  # no hail or wind file in this test


def test_lookup_hot_spot_vs_quiet_area(built):
    out, _ = built
    hot = lookup(out, *HOT)
    quiet = lookup(out, 44.5, -120.5)  # central Oregon: no synthetic reports
    assert hot["hazards"]["tornado"]["annual_chance"] > quiet["hazards"]["tornado"]["annual_chance"]
    lo, hi = hot["hazards"]["tornado"]["range"]
    assert lo <= hot["hazards"]["tornado"]["annual_chance"] <= hi
    assert hot["history"]["tornado"]["count"] > 10
    text = format_text(hot)
    assert "Any tornado" in text and "not a forecast" in text


def test_lookup_outside_coverage(built):
    out, _ = built
    assert "error" in lookup(out, 10.0, 10.0)


def test_cli_lookup_json(built, capsys):
    out, _ = built
    code = cli.main(["--out", str(out), "lookup", str(HOT[0]), str(HOT[1]), "--json", "--no-history"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert "tornado" in data["hazards"]
