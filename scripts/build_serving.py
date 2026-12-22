"""Build the read-only serving database the console API reads from.

Copies the marts out of the dbt build into serving/ledgerwatch_serving.duckdb, adds the fitted credit model's
parameters (so the API can explain a score and score a new application), and records what was built. Checks that
the exported model reproduces every probability dbt wrote, to six decimal places, before it finishes.

    python scripts/build_serving.py [--source ledgerwatch.duckdb] [--target serving/ledgerwatch_serving.duckdb]
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import duckdb
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
TABLES = [
    "core.dim_accounts",
    "core.dim_clients",
    "core.dim_districts",
    "core.fct_transactions",
    "core.fct_account_months",
    "reconciliation.rec_ledger_daily",
    "reconciliation.rec_ledger_accounts",
    "reconciliation.rec_standing_orders",
    "reconciliation.rec_loan_repayments",
    "monitoring.mon_alerts",
    "monitoring.mon_threshold_tuning",
    "credit.credit_loan_features",
    "credit.credit_loan_scores",
]

# Stored sorted by account, so DuckDB's per-block min/max lets an account lookup skip almost every block.
SORT_KEYS = {
    "core.fct_transactions": "account_id, posted_on, transaction_id",
    "core.fct_account_months": "account_id, month",
    "reconciliation.rec_ledger_daily": "account_id, posted_on",
}

spec = importlib.util.spec_from_file_location("scores", ROOT / "models/marts/credit/credit_loan_scores.py")
scores = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scores)


def export_credit_model(con: duckdb.DuckDBPyConnection) -> int:
    loans = con.execute("select * from credit.credit_loan_features order by loan_id").df()
    raw = loans[scores.FEATURES].astype(float)
    medians = raw.median()
    X = raw.fillna(medians)
    y = loans["defaulted"].astype(int).to_numpy()
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(C=scores.C, max_iter=5000)).fit(X, y)
    scaler, model = pipeline[0], pipeline[-1]

    # The exported parameters must reproduce dbt's scores exactly, or the console would explain a different model.
    stored = con.execute("select loan_id, pd from credit.credit_loan_scores order by loan_id").df()
    z = (X.to_numpy() - scaler.mean_) / scaler.scale_
    recomputed = 1 / (1 + np.exp(-(z @ model.coef_[0] + model.intercept_[0])))
    worst = float(np.max(np.abs(recomputed.round(6) - stored["pd"].to_numpy())))
    assert worst <= 2e-6, f"exported credit model differs from dbt's scores by up to {worst}"

    con.execute(
        "create table credit.credit_model_features (feature varchar, position integer, median double, "
        "mean double, scale double, coefficient double, low double, high double)"
    )
    for i, feature in enumerate(scores.FEATURES):
        con.execute(
            "insert into credit.credit_model_features values (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                feature,
                i,
                float(medians[feature]),
                float(scaler.mean_[i]),
                float(scaler.scale_[i]),
                float(model.coef_[0][i]),
                float(raw[feature].min()),
                float(raw[feature].max()),
            ],
        )
    con.execute(
        "create table credit.credit_model as select ? as intercept, ? as base_points, ? as base_odds, "
        "? as points_to_double, ? as regularisation_c, ? as trained_on_loans, ? as trained_on_defaults",
        [
            float(model.intercept_[0]),
            scores.BASE_POINTS,
            scores.BASE_ODDS,
            scores.POINTS_TO_DOUBLE,
            scores.C,
            len(y),
            int(y.sum()),
        ],
    )
    return len(scores.FEATURES)


def build(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    con.execute(f"attach '{source}' as src (read_only)")
    counts = {}
    for table in TABLES:
        schema = table.split(".")[0]
        con.execute(f"create schema if not exists {schema}")
        order = SORT_KEYS.get(table)
        con.execute(f"create table {table} as select * from src.{table}" + (f" order by {order}" if order else ""))
        counts[table] = con.execute(f"select count(*) from {table}").fetchone()[0]
    con.execute("detach src")
    features = export_credit_model(con)

    run_results = ROOT / "target" / "run_results.json"
    tests = {"pass": 0, "warn": 0, "error": 0, "fail": 0}
    if run_results.exists():
        for r in json.loads(run_results.read_text())["results"]:
            if r["unique_id"].startswith("test."):
                tests[r["status"]] = tests.get(r["status"], 0) + 1
    try:
        revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = os.environ.get("GIT_REVISION", "unknown")
    con.execute("create schema meta")
    con.execute(
        "create table meta.build as select ? as built_at, ? as revision, ? as tests_passed, ? as tests_warned, "
        "? as tests_failed, ? as data_from, ? as data_to",
        [
            dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            revision,
            tests["pass"],
            tests["warn"],
            tests["fail"] + tests["error"],
            "1993-01-01",
            "1998-12-31",
        ],
    )
    con.execute("checkpoint")
    con.close()
    tmp.replace(target)
    for table, n in counts.items():
        print(f"{table:<38} {n:>10,}")
    print(f"credit model: {features} features exported, reproduces dbt's scores")
    print(f"wrote {target} ({target.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source", type=Path, default=Path(os.environ.get("LEDGERWATCH_DUCKDB", ROOT / "ledgerwatch.duckdb"))
    )
    parser.add_argument("--target", type=Path, default=ROOT / "serving" / "ledgerwatch_serving.duckdb")
    args = parser.parse_args()
    build(args.source, args.target)
