"""Probability of default for every loan, as a dbt Python model.

On DuckDB it runs in-process; on Snowflake the same code runs inside Snowflake as a Snowpark stored procedure.
Each loan gets an out-of-fold probability (from a model that never saw that loan, used for evaluation) and a
probability from the model fitted on all loans (the production score), plus scorecard points and a risk band.

Gender and age are protected characteristics in lending and are not model inputs; fairness by them is reported
separately (docs/credit_model.md).
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    "amount_czk",
    "duration_months",
    "monthly_payment_czk",
    "account_age_days",
    "months_of_history",
    "avg_monthly_credits_czk",
    "avg_monthly_debits_czk",
    "avg_closing_balance_czk",
    "lowest_balance_czk",
    "days_closed_negative",
    "penalty_interest_postings",
    "cash_share_of_debits",
    "payment_to_income",
    "district_average_salary_czk",
    "district_unemployment_1996",
    "had_card",
]
C = 0.3  # L2 strength; repeated CV is flat from 0.1 to 1.0 (scripts/credit_report.py shows the grid)

# Scorecard scaling: 600 points at odds of 30 good to 1 bad, 20 points to double the odds.
BASE_POINTS, BASE_ODDS, POINTS_TO_DOUBLE = 600, 30, 20


def _to_pandas(relation) -> pd.DataFrame:
    frame = relation.to_pandas() if hasattr(relation, "to_pandas") else relation.df()
    frame.columns = [c.lower() for c in frame.columns]
    return frame


def model(dbt, session):
    dbt.config(materialized="table", packages=["scikit-learn", "pandas", "numpy", "pyarrow"])
    # A table has no row order, and seeded folds are assigned by position: sort so every engine and every run
    # gets the same folds and therefore the same out-of-fold probabilities.
    loans = _to_pandas(dbt.ref("credit_loan_features")).sort_values("loan_id").reset_index(drop=True)

    X = loans[FEATURES].astype(float)
    X = X.fillna(X.median())
    y = loans["defaulted"].astype(int).to_numpy()

    pipeline = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=5000))
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=1998)
    out_of_fold = cross_val_predict(pipeline, X, y, cv=folds, method="predict_proba")[:, 1]
    fitted = pipeline.fit(X, y)
    probability = fitted.predict_proba(X)[:, 1]

    factor = POINTS_TO_DOUBLE / np.log(2)
    offset = BASE_POINTS - factor * np.log(BASE_ODDS)
    points = np.clip(np.round(offset + factor * np.log((1 - probability) / probability)), 300, 850).astype(int)
    band = pd.cut(points, bins=[-np.inf, 560, 600, 640, np.inf], labels=["D", "C", "B", "A"]).astype(str)

    scores = pd.DataFrame(
        {
            "loan_id": loans["loan_id"].astype(int),
            "defaulted": loans["defaulted"].astype(bool),
            "out_of_fold_pd": out_of_fold.round(6),
            "pd": probability.round(6),
            "score_points": points,
            "risk_band": band,
        }
    )
    if session.__class__.__module__.startswith("snowflake"):  # Snowpark: unquoted upper-case names
        scores.columns = [c.upper() for c in scores.columns]
    return scores
