"""Validate the credit model and write docs/credit_model.md, its figures and results.

Reads the DuckDB build (credit.credit_loan_features and credit.credit_loan_scores), so run `dbt build` first.
Uses the model's own feature list and settings, imported from models/marts/credit/credit_loan_scores.py, so the
report cannot drift from what dbt deploys.

    python scripts/credit_report.py           # rewrite the report
    python scripts/credit_report.py --check   # recompute and fail if the headline results moved (CI)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import brier_score_loss, roc_auc_score  # noqa: E402
from sklearn.model_selection import RepeatedStratifiedKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
FIGURES = DOCS / "figures"
RESULTS = DOCS / "credit_model_results.json"

spec = importlib.util.spec_from_file_location("scores", ROOT / "models/marts/credit/credit_loan_scores.py")
scores_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scores_module)
FEATURES, C = scores_module.FEATURES, scores_module.C

RED, GREY, INK = "#b3261e", "#9aa0a6", "#202124"


def pipeline(c: float = C):
    return make_pipeline(StandardScaler(), LogisticRegression(C=c, max_iter=5000))


def load() -> pd.DataFrame:
    path = os.environ.get("LEDGERWATCH_DUCKDB", ROOT / "ledgerwatch.duckdb")
    con = duckdb.connect(str(path), read_only=True)
    frame = con.execute(
        """select f.*, s.out_of_fold_pd, s.pd, s.score_points, s.risk_band
           from credit.credit_loan_features f join credit.credit_loan_scores s using (loan_id)
           order by loan_id"""
    ).df()
    con.close()
    return frame


def design(frame: pd.DataFrame, features=FEATURES) -> tuple[pd.DataFrame, np.ndarray]:
    X = frame[features].astype(float)
    return X.fillna(X.median()), frame["defaulted"].astype(int).to_numpy()


def repeated_cv(X, y, c=C, repeats=20) -> np.ndarray:
    folds = RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=7)
    aucs = []
    for train, test in folds.split(X, y):
        model = pipeline(c).fit(X.iloc[train], y[train])
        aucs.append(roc_auc_score(y[test], model.predict_proba(X.iloc[test])[:, 1]))
    return np.array(aucs)


def interval(values: np.ndarray) -> list[float]:
    return [round(float(np.percentile(values, 2.5)), 3), round(float(np.percentile(values, 97.5)), 3)]


def analyse(frame: pd.DataFrame) -> dict:
    X, y = design(frame)
    results: dict = {"loans": int(len(y)), "defaults": int(y.sum())}

    # Regularisation strength: mean repeated-CV AUC across a grid, to show the chosen C sits on the optimum.
    grid = {c: repeated_cv(X, y, c, repeats=5).mean() for c in (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)}
    results["c_grid"] = {str(c): round(float(a), 3) for c, a in grid.items()}
    results["c_chosen"] = C

    aucs = repeated_cv(X, y)
    results["cv_auc"] = round(float(aucs.mean()), 3)
    results["cv_auc_95"] = interval(aucs)

    # Out of time: fit on loans granted to the end of 1996, score 1997-98 as if they were new applications.
    year = pd.to_datetime(frame["granted_on"]).dt.year
    train, test = (year <= 1996).to_numpy(), (year >= 1997).to_numpy()
    oot = pipeline().fit(X[train], y[train]).predict_proba(X[test])[:, 1]
    results["out_of_time"] = {
        "train_loans": int(train.sum()),
        "train_defaults": int(y[train].sum()),
        "test_loans": int(test.sum()),
        "test_defaults": int(y[test].sum()),
        "auc": round(float(roc_auc_score(y[test], oot)), 3),
    }
    late = (year == 1998).to_numpy()
    results["censoring_1998"] = {"loans": int(late.sum()), "defaults": int(y[late].sum())}

    # Baselines a credit officer could use without a model.
    results["baselines"] = {}
    for name, cols in {
        "payment to income only": ["payment_to_income"],
        "balance only": ["avg_closing_balance_czk"],
    }.items():
        Xb, _ = design(frame, cols)
        results["baselines"][name] = round(float(repeated_cv(Xb, y, repeats=5).mean()), 3)

    # Calibration of the out-of-fold probabilities, in five equal-count bins.
    oof = frame["out_of_fold_pd"].to_numpy()
    bins = pd.qcut(oof, 5, labels=False, duplicates="drop")
    calibration = (
        pd.DataFrame({"bin": bins, "pd": oof, "defaulted": y})
        .groupby("bin")
        .agg(loans=("pd", "size"), mean_pd=("pd", "mean"), default_rate=("defaulted", "mean"))
    )
    results["calibration"] = [
        {"loans": int(r.loans), "mean_pd": round(float(r.mean_pd), 3), "default_rate": round(float(r.default_rate), 3)}
        for r in calibration.itertuples()
    ]
    results["brier"] = round(float(brier_score_loss(y, oof)), 4)
    results["base_rate_brier"] = round(float(brier_score_loss(y, np.full_like(oof, y.mean()))), 4)

    # Coefficients of the production model, per standard deviation of each feature.
    model = pipeline().fit(X, y)
    coefficients = pd.Series(model[-1].coef_[0], index=FEATURES).sort_values(key=np.abs, ascending=False)
    results["coefficients"] = {k: round(float(v), 3) for k, v in coefficients.items()}

    # Bands: how risk separates. The production band uses the model fitted on every loan, so it has seen each
    # loan's outcome; the out-of-fold band (same cut-offs, applied to the out-of-fold PD) is the honest view.
    factor = scores_module.POINTS_TO_DOUBLE / np.log(2)
    offset = scores_module.BASE_POINTS - factor * np.log(scores_module.BASE_ODDS)
    odds_pd = np.clip(oof, 1e-6, 1 - 1e-6)  # stored PDs are rounded to 6 places, so a few are exactly 0
    oof_points = np.clip(np.round(offset + factor * np.log((1 - odds_pd) / odds_pd)), 300, 850)
    frame = frame.assign(
        oof_band=pd.cut(oof_points, bins=[-np.inf, 560, 600, 640, np.inf], labels=["D", "C", "B", "A"]).astype(str)
    )
    oof_bands = frame.groupby("oof_band").agg(loans=("loan_id", "size"), defaults=("defaulted", "sum"))
    bands = (
        frame.groupby("risk_band")
        .agg(loans=("loan_id", "size"), defaults=("defaulted", "sum"), mean_pd=("pd", "mean"))
        .reindex(["A", "B", "C", "D"])
    )
    results["bands"] = {
        b: {"loans": int(r.loans), "defaults": int(r.defaults), "default_rate": round(r.defaults / r.loans, 3)}
        for b, r in bands.iterrows()
    }
    results["bands_out_of_fold"] = {
        b: {
            "loans": int(oof_bands.loc[b, "loans"]),
            "defaults": int(oof_bands.loc[b, "defaults"]),
            "default_rate": round(oof_bands.loc[b, "defaults"] / oof_bands.loc[b, "loans"], 3),
        }
        for b in ["A", "B", "C", "D"]
    }

    # Fairness. Gender and age are not inputs, but proxies could carry them in. For each group: the actual
    # default rate, the mean predicted PD (out of fold), the AUC within the group, and the share of applicants
    # the bank would decline if band D were declined. Adverse impact ratio = lower approval rate / higher.
    frame = frame.assign(
        age_band=pd.cut(frame["owner_age"], [0, 30, 45, 120], right=False, labels=["under 30", "30-44", "45 and over"]),
        declined=frame["oof_band"].eq("D"),
    )
    results["fairness"] = {}
    for attribute in ("owner_gender", "age_band"):
        rows = {}
        for group, part in frame.groupby(attribute, observed=True):
            yy = part["defaulted"].astype(int)
            rows[str(group)] = {
                "loans": int(len(part)),
                "default_rate": round(float(yy.mean()), 3),
                "mean_pd": round(float(part["out_of_fold_pd"].mean()), 3),
                "auc": round(float(roc_auc_score(yy, part["out_of_fold_pd"])), 3) if 0 < yy.sum() < len(yy) else None,
                "approval_rate": round(float(1 - part["declined"].mean()), 3),
            }
        approvals = [r["approval_rate"] for r in rows.values()]
        results["fairness"][attribute] = {
            "groups": rows,
            "adverse_impact_ratio": round(min(approvals) / max(approvals), 3),
        }

    results["_figures"] = {
        "calibration": calibration,
        "coefficients": coefficients,
        "bands": oof_bands.reindex(list("ABCD")),
    }
    return results


def figures(results: dict) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    f = results["_figures"]
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    fig, ax = plt.subplots(figsize=(5, 4.2))
    cal = f["calibration"]
    ax.plot([0, 0.6], [0, 0.6], color=GREY, lw=1, ls="--", label="perfect calibration")
    ax.plot(cal["mean_pd"], cal["default_rate"], "o-", color=RED, label="LedgerWatch model")
    size = int(round(cal["loans"].mean()))
    ax.set(xlabel="Mean predicted PD (out of fold)", ylabel="Observed default rate")
    ax.set_title(f"Calibration: five bins of about {size} loans")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIGURES / "credit_calibration.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    coef = f["coefficients"].iloc[::-1]
    ax.barh([label(c) for c in coef.index], coef.values, color=[RED if v > 0 else GREY for v in coef.values])
    ax.axvline(0, color=INK, lw=0.8)
    ax.set(xlabel="Change in log-odds of default per standard deviation", title="What drives the score")
    fig.tight_layout()
    fig.savefig(FIGURES / "credit_coefficients.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 3.6))
    bands = f["bands"]
    rate = bands["defaults"] / bands["loans"]
    ax.bar(bands.index, rate, color=[GREY, GREY, GREY, RED])
    for x, (r, n) in enumerate(zip(rate, bands["loans"], strict=True)):
        ax.text(x, r + 0.01, f"{r:.0%}\n{n} loans", ha="center", fontsize=8)
    ax.set(ylabel="Default rate", title="Default rate by risk band (out of fold)", ylim=(0, max(rate) * 1.3))
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
    fig.tight_layout()
    fig.savefig(FIGURES / "credit_bands.png", dpi=150)
    plt.close(fig)


def label(column: str) -> str:
    return column.replace("_czk", " (CZK)").replace("_", " ")


def pct(x: float) -> str:
    return f"{x:.1%}"


def write_report(r: dict) -> None:
    oot, cen = r["out_of_time"], r["censoring_1998"]
    coef = list(r["coefficients"].items())
    lines = [
        "# Credit model",
        "",
        "Probability that a loan defaults (status B: finished, not paid; or D: running, in debt), for all "
        f"{r['loans']} loans, {r['defaults']} of which defaulted. Built by "
        "[`credit_loan_scores.py`](../models/marts/credit/credit_loan_scores.py), a dbt Python model that runs "
        "in-process on DuckDB and as Snowpark inside Snowflake. Every number on this page is computed by "
        "[`scripts/credit_report.py`](../scripts/credit_report.py) from the build, and CI fails if they move.",
        "",
        "## Features, and what is not a feature",
        "",
        "Every feature is measured from the account's postings in the six months before the month the loan was "
        "granted (a singular test, `assert_credit_features_use_only_the_past`, enforces it), so the model only "
        "sees what the bank knew when it decided. Owner gender and age are protected characteristics in lending; "
        "they are not inputs, and the fairness section below checks whether they leak in through other features.",
        "",
        "Logistic regression on standardised features, L2 penalty C = "
        f"{r['c_chosen']} (mean repeated-CV AUC by C: "
        + ", ".join(f"{c} → {a}" for c, a in r["c_grid"].items())
        + "). The optimum is flat from 0.1 to 1.0; any C there gives the same ranking to within noise. A linear "
        "scorecard is the norm in retail credit because every decline can be explained.",
        "",
        "## How well it ranks",
        "",
        "| Test | AUC |",
        "|---|---|",
        f"| Repeated cross-validation, 5 folds × 20 repeats | **{r['cv_auc']}** (95% of folds "
        f"{r['cv_auc_95'][0]}–{r['cv_auc_95'][1]}) |",
        f"| Out of time: trained on {oot['train_loans']} loans to 1996, tested on {oot['test_loans']} loans "
        f"from 1997–98 ({oot['test_defaults']} defaults) | **{oot['auc']}** |",
    ]
    lines += [f"| Baseline: {name} | {auc} |" for name, auc in r["baselines"].items()]
    lines += [
        "",
        "The out-of-time score is higher than cross-validation, which is a warning rather than a win: loans from "
        f"1998 have had little time to go bad ({cen['defaults']} defaults among {cen['loans']} loans), so the "
        "test set is right-censored and its late defaults are the easy, early ones. Treat "
        f"{r['cv_auc']} as the estimate and the out-of-time result as evidence the model does not decay.",
        "",
        "## Is a 10% PD really 10%?",
        "",
        "![Calibration](figures/credit_calibration.png)",
        "",
        "| Loans | Mean predicted PD | Observed default rate |",
        "|---|---|---|",
    ]
    lines += [f"| {c['loans']} | {pct(c['mean_pd'])} | {pct(c['default_rate'])} |" for c in r["calibration"]]
    lines += [
        "",
        f"Brier score {r['brier']} against {r['base_rate_brier']} for predicting the base rate for everyone.",
        "",
        "## Risk bands",
        "",
        "Scorecard points: 600 at odds of 30 good to 1 bad, 20 points to double the odds, clipped to 300–850. "
        "Bands: A above 640, B 601–640, C 561–600, D 560 and below.",
        "",
        "![Bands](figures/credit_bands.png)",
        "",
        "The production band comes from the model fitted on every loan, so it has seen each loan's outcome and "
        "flatters itself. The out-of-fold band applies the same cut-offs to the probability from a model that "
        "never saw the loan; that is the column to judge the bands by, and the one the fairness test uses.",
        "",
        "| Band | Loans (out of fold) | Defaults | Default rate | Production band: loans | Default rate |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {b} | {v['loans']} | {v['defaults']} | {pct(v['default_rate'])} | {r['bands'][b]['loans']} | "
        f"{pct(r['bands'][b]['default_rate'])} |"
        for b, v in r["bands_out_of_fold"].items()
    ]
    lines += [
        "",
        "## What drives the score",
        "",
        "![Coefficients](figures/credit_coefficients.png)",
        "",
        f"The strongest signals are {label(coef[0][0])} ({coef[0][1]:+}), "
        f"{label(coef[1][0])} ({coef[1][1]:+}) and {label(coef[2][0])} ({coef[2][1]:+}), "
        "in log-odds per standard deviation; positive raises the probability of default. How an account was "
        "run before the loan says far more than the size of the loan.",
        "",
        "## Fairness",
        "",
        "If the bank declined band D, would one group be declined more than another? The adverse impact ratio "
        "is the lower approval rate divided by the higher; the four-fifths rule used in US fair-lending and "
        "employment reviews treats a ratio below 0.80 as a flag for review.",
        "",
    ]
    names = {
        "owner_gender": "Gender of the account owner",
        "age_band": "Age of the account owner when the loan was granted",
    }
    for attribute, block in r["fairness"].items():
        lines += [
            f"**{names[attribute]}** — adverse impact ratio {block['adverse_impact_ratio']}",
            "",
            "| Group | Loans | Default rate | Mean predicted PD | AUC within group | Approved if D declined |",
            "|---|---|---|---|---|---|",
        ]
        for group, g in block["groups"].items():
            auc = g["auc"] if g["auc"] is not None else "–"
            lines.append(
                f"| {group} | {g['loans']} | {pct(g['default_rate'])} | {pct(g['mean_pd'])} | {auc} | "
                f"{pct(g['approval_rate'])} |"
            )
        lines.append("")
    lines += [
        "Groups are small (each has a few dozen defaults at most), so differences of a few points are noise. "
        "Mean predicted PD tracks each group's actual default rate, so the model is not systematically harder on "
        "one group than its record supports. Any ratio under 0.80 above would need a review of which features "
        "drive it before the model could be used.",
        "",
        "## Limits",
        "",
        f"- {r['defaults']} defaults is a small sample; the CV interval above is the honest uncertainty.",
        "- Only loans that were granted are in the data, so the model has never seen a declined applicant "
        "(reject inference is not possible here).",
        "- The data ends in December 1998; recent loans are right-censored, as noted above.",
        "",
    ]
    (DOCS / "credit_model.md").write_text("\n".join(lines))


def public(results: dict) -> dict:
    return {k: v for k, v in results.items() if not k.startswith("_")}


def check(results: dict) -> None:
    saved = json.loads(RESULTS.read_text())
    problems = []
    for path in (("cv_auc",), ("out_of_time", "auc"), ("brier",)):
        new, old = results, saved
        for key in path:
            new, old = new[key], old[key]
        if abs(new - old) > 0.01:
            problems.append(f"{'.'.join(path)}: {old} -> {new}")
    for key in ("bands", "bands_out_of_fold"):  # a loan or two may cross a cut-off between library versions
        for band, new in results[key].items():
            if (
                abs(new["loans"] - saved[key][band]["loans"]) > 3
                or abs(new["defaults"] - saved[key][band]["defaults"]) > 2
            ):
                problems.append(f"{key} {band}: {saved[key][band]} -> {new}")
    for attribute, block in results["fairness"].items():
        if block["adverse_impact_ratio"] < 0.8:
            problems.append(f"{attribute}: adverse impact ratio {block['adverse_impact_ratio']} below 0.80")
    if problems:
        sys.exit("credit model results moved; rerun scripts/credit_report.py and review:\n  " + "\n  ".join(problems))
    print(f"credit model OK: CV AUC {results['cv_auc']}, out of time {results['out_of_time']['auc']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    results = public(analyse(load())) if args.check else analyse(load())
    if args.check:
        check(results)
        return
    figures(results)
    results = public(results)
    RESULTS.write_text(json.dumps(results, indent=2) + "\n")
    write_report(results)
    print(json.dumps({k: results[k] for k in ("cv_auc", "cv_auc_95", "out_of_time", "brier", "bands")}, indent=1))
    print(json.dumps(results["fairness"], indent=1))


if __name__ == "__main__":
    main()
