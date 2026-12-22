"""Score a loan and explain it, from the model parameters exported by scripts/build_serving.py.

The model is a logistic regression on standardised features, so each feature's share of the score is exact:
contribution = coefficient × (value − mean) / scale, in log-odds of default. Scorecard points convert that to
"points lost or gained against an average applicant", the form a credit officer or a declined applicant sees.

Inputs are capped to the range seen in training. A linear model extrapolates without limit, so an applicant
far outside anything the model learned from would otherwise get an arbitrarily extreme score. Every training loan
is inside the range by definition, so capping never changes a score the model was validated on.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .serving import ServingDB

LABELS = {
    "amount_czk": ("Loan amount", "CZK"),
    "duration_months": ("Term", "months"),
    "monthly_payment_czk": ("Monthly installment", "CZK"),
    "account_age_days": ("Account age at application", "days"),
    "months_of_history": ("Months of account history used", "months"),
    "avg_monthly_credits_czk": ("Average monthly money in", "CZK"),
    "avg_monthly_debits_czk": ("Average monthly money out", "CZK"),
    "avg_closing_balance_czk": ("Average month-end balance", "CZK"),
    "lowest_balance_czk": ("Lowest balance", "CZK"),
    "days_closed_negative": ("Days the account closed overdrawn", "days"),
    "penalty_interest_postings": ("Penalty interest charges", "count"),
    "cash_share_of_debits": ("Share of spending taken in cash", "share"),
    "payment_to_income": ("Installment as a share of monthly money in", "share"),
    "district_average_salary_czk": ("District average salary", "CZK"),
    "district_unemployment_1996": ("District unemployment (1996)", "share"),
    "had_card": ("Held a card", "yes/no"),
}
BANDS = (("A", 640), ("B", 600), ("C", 560))  # band is the first whose floor the points exceed; else D


@dataclass(frozen=True)
class Feature:
    name: str
    median: float
    mean: float
    scale: float
    coefficient: float
    low: float
    high: float


class CreditModel:
    def __init__(self, db: ServingDB) -> None:
        self.features = [
            Feature(**{k: r[k] for k in ("median", "mean", "scale", "coefficient", "low", "high")}, name=r["feature"])
            for r in db.rows("select * from credit.credit_model_features order by position")
        ]
        meta = db.one("select * from credit.credit_model")
        self.intercept = meta["intercept"]
        self.factor = meta["points_to_double"] / math.log(2)
        self.offset = meta["base_points"] - self.factor * math.log(meta["base_odds"])
        self.meta = meta

    def band(self, points: int) -> str:
        return next((band for band, floor in BANDS if points > floor), "D")

    def score(self, values: dict[str, float | None]) -> dict:
        contributions = []
        log_odds = self.intercept
        for f in self.features:
            raw = values.get(f.name)
            given = f.median if raw is None else float(raw)
            used = min(max(given, f.low), f.high)
            c = f.coefficient * (used - f.mean) / f.scale
            log_odds += c
            contributions.append(
                {
                    "feature": f.name,
                    "label": LABELS[f.name][0],
                    "unit": LABELS[f.name][1],
                    "value": used,
                    "imputed": raw is None,
                    "capped": used != given,
                    "given": given,
                    "typical": f.mean,
                    "log_odds": round(c, 4),
                    "points": round(-self.factor * c, 1),
                }
            )
        pd = 1 / (1 + math.exp(-log_odds))
        clipped = min(max(pd, 1e-6), 1 - 1e-6)
        points = int(min(max(round(self.offset + self.factor * math.log((1 - clipped) / clipped)), 300), 850))
        contributions.sort(key=lambda c: c["log_odds"], reverse=True)
        reasons = [c["label"] for c in contributions if c["log_odds"] > 0.05][:4]
        return {
            "pd": round(pd, 6),
            "points": points,
            "band": self.band(points),
            "reasons": reasons,
            "contributions": contributions,
        }
