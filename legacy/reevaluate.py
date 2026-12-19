"""Re-test the original 2024 tornado-strength model honestly.

The original Colab script (mldak.py) tuned and trained its Random Forest on
every row, then "tested" it on a random 20% of those same rows. This script
reproduces that number and then measures the same model three honest ways.

Run from the repository root:  python legacy/reevaluate.py
Needs scikit-learn:            pip install -e ".[legacy]"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, balanced_accuracy_score
from sklearn.model_selection import GridSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "seed" / "1950-2023_actual_tornadoes.csv"
FEATURES = ["yr", "mo", "hour", "slat", "slon", "stf", "day_of_year", "hour_sin", "lat_rounded"]
PARAM_GRID = {
    "classifier__n_estimators": [150, 200],
    "classifier__max_depth": [15, 20],
    "classifier__min_samples_split": [10],
    "classifier__max_features": ["sqrt"],
}


def load() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    date = pd.to_datetime(df["date"], errors="coerce")
    df["hour"] = pd.to_datetime(df["time"].astype(str), format="%H:%M:%S", errors="coerce").dt.hour
    df["day_of_year"] = date.dt.dayofyear
    df["hour_sin"] = np.sin(df["hour"] * (2 * np.pi / 24))
    df["lat_rounded"] = df["slat"].round(1)
    df["mag"] = pd.to_numeric(df["mag"], errors="coerce")
    # Same bins as the original. Note the original labels were shifted by one
    # level: (-0.1, 0.9] holds only EF0 but was called "EF0-EF1", and so on.
    df["label"] = pd.cut(df["mag"], [-0.1, 0.9, 1.9, 2.9, 10], labels=["EF0", "EF1", "EF2", "EF3+"])
    return df.dropna(subset=FEATURES + ["label"]).reset_index(drop=True)


def model() -> Pipeline:
    pre = ColumnTransformer(
        [("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), FEATURES)]
    )
    rf = RandomForestClassifier(class_weight="balanced", random_state=42, n_jobs=-1)
    return Pipeline([("preprocessor", pre), ("classifier", rf)])


def tuned(X: pd.DataFrame, y: pd.Series) -> Pipeline:
    search = GridSearchCV(model(), PARAM_GRID, cv=3, scoring="accuracy", n_jobs=1)
    search.fit(X, y)
    return search.best_estimator_


def scores(y_true, y_pred, majority: str) -> dict:
    return {
        "accuracy": round(accuracy_score(y_true, y_pred), 4),
        "balanced_accuracy": round(balanced_accuracy_score(y_true, y_pred), 4),
        "always_guess_majority": round(float((y_true == majority).mean()), 4),
    }


def main() -> int:
    df = load()
    X, y = df[FEATURES], df["label"].astype(str)
    out: dict[str, dict] = {"class_share": y.value_counts(normalize=True).round(4).to_dict()}

    print("1/3 Original method (tune and train on all rows, test on 20% of the same rows)...")
    leaky = tuned(X, y)
    _, X_te, _, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    out["original_leaky"] = scores(y_te, leaky.predict(X_te), y.mode()[0])

    print("2/3 Honest random split (tune and train on 80%, test on the unseen 20%)...")
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    honest = tuned(X_tr, y_tr)
    out["honest_random_split"] = scores(y_te, honest.predict(X_te), y_tr.mode()[0])

    print("3/3 Honest time split (train 1950-2012, test 2013-2023)...")
    train, test = df["yr"] <= 2012, df["yr"] >= 2013
    future = tuned(X[train], y[train])
    out["honest_time_split"] = scores(y[test], future.predict(X[test]), y[train].mode()[0])

    print(json.dumps(out, indent=2))
    (ROOT / "legacy" / "reevaluation.json").write_text(json.dumps(out, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
