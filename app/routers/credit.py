"""The credit desk: the loan book by risk band, why each loan scored as it did, and live scoring."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator

from ..credit import LABELS, CreditModel
from .common import Page, PageNo, PageSize, ScopeDep, ServingDep, clean

router = APIRouter(prefix="/api/credit", tags=["credit"])


class Contribution(BaseModel):
    feature: str
    label: str
    unit: str
    value: float
    imputed: bool
    capped: bool = Field(description="The value given was outside the training range and was capped to it")
    given: float
    typical: float
    log_odds: float
    points: float


class Score(BaseModel):
    pd: float
    points: int
    band: str
    reasons: list[str] = Field(description="What raised the risk most, in order: the adverse-action reasons")
    contributions: list[Contribution]


class LoanRow(BaseModel):
    loan_id: int
    account_id: int
    region: str
    granted_on: dt.date
    amount_czk: float
    duration_months: int
    status_code: str
    defaulted: bool
    pd: float
    out_of_fold_pd: float
    score_points: int
    risk_band: str


class LoanDetail(LoanRow):
    owner_age: int | None
    owner_gender: str | None
    repayment_position: str
    installments_due: int
    installments_paid: int
    shortfall_czk: float
    score: Score


class FeatureSpec(BaseModel):
    feature: str
    label: str
    unit: str
    median: float
    low: float
    high: float
    coefficient: float


class ModelCard(BaseModel):
    features: list[FeatureSpec]
    trained_on_loans: int
    trained_on_defaults: int
    regularisation_c: float
    base_points: int
    base_odds: int
    points_to_double: int
    bands: dict[str, str]
    excluded_inputs: list[str]


class Application(BaseModel):
    """A loan application. Leave a field out to use the typical (median) applicant's value."""

    amount_czk: float | None = Field(default=None, gt=0, le=1_000_000)
    duration_months: float | None = Field(default=None, ge=6, le=72)
    monthly_payment_czk: float | None = Field(default=None, gt=0, le=50_000)
    account_age_days: float | None = Field(default=None, ge=0, le=3000)
    months_of_history: float | None = Field(default=None, ge=0, le=6)
    avg_monthly_credits_czk: float | None = Field(default=None, ge=0, le=500_000)
    avg_monthly_debits_czk: float | None = Field(default=None, ge=0, le=500_000)
    avg_closing_balance_czk: float | None = Field(default=None, ge=-100_000, le=500_000)
    lowest_balance_czk: float | None = Field(default=None, ge=-100_000, le=500_000)
    days_closed_negative: float | None = Field(default=None, ge=0, le=185)
    penalty_interest_postings: float | None = Field(default=None, ge=0, le=12)
    cash_share_of_debits: float | None = Field(default=None, ge=0, le=1)
    payment_to_income: float | None = Field(default=None, ge=0, le=10)
    district_average_salary_czk: float | None = Field(default=None, ge=5000, le=20_000)
    district_unemployment_1996: float | None = Field(default=None, ge=0, le=1, description="A share: 0.05 is 5%")
    had_card: bool | None = None

    @model_validator(mode="after")
    def _payment_matches_terms(self) -> Application:
        if self.amount_czk and self.duration_months and self.monthly_payment_czk:
            implied = self.amount_czk / self.duration_months
            if not 0.5 * implied <= self.monthly_payment_czk <= 2 * implied:
                raise ValueError("monthly_payment_czk is far from amount_czk / duration_months")
        return self


def model(request: Request) -> CreditModel:
    return request.app.state.credit


@router.get("/model", response_model=ModelCard, summary="The model: inputs, ranges and scaling")
def model_card(request: Request, scope: ScopeDep) -> ModelCard:
    m = model(request)
    return ModelCard(
        features=[
            FeatureSpec(
                feature=f.name,
                label=LABELS[f.name][0],
                unit=LABELS[f.name][1],
                median=f.median,
                low=f.low,
                high=f.high,
                coefficient=f.coefficient,
            )
            for f in m.features
        ],
        trained_on_loans=m.meta["trained_on_loans"],
        trained_on_defaults=m.meta["trained_on_defaults"],
        regularisation_c=m.meta["regularisation_c"],
        base_points=m.meta["base_points"],
        base_odds=m.meta["base_odds"],
        points_to_double=m.meta["points_to_double"],
        bands={"A": "above 640", "B": "601 to 640", "C": "561 to 600", "D": "560 and below"},
        excluded_inputs=["gender", "age"],
    )


@router.get("/loans", response_model=Page[LoanRow], summary="The loan book")
def loans(
    scope: ScopeDep,
    serving: ServingDep,
    band: Literal["A", "B", "C", "D"] | None = None,
    outcome: Literal["defaulted", "performing"] | None = None,
    sort: Literal["riskiest", "safest", "newest", "largest"] = "riskiest",
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[LoanRow]:
    where, p = scope.region_filter("f.region")
    sql = f" from credit.credit_loan_features f join credit.credit_loan_scores s using (loan_id) where {where}"
    if band:
        sql += " and s.risk_band = ?"
        p = [*p, band]
    if outcome:
        sql += " and s.defaulted = ?"
        p = [*p, outcome == "defaulted"]
    order = {"riskiest": "s.pd desc", "safest": "s.pd", "newest": "f.granted_on desc", "largest": "f.amount_czk desc"}[
        sort
    ]
    total = serving.scalar("select count(*)" + sql, p)
    rows = serving.rows(
        "select f.loan_id, f.account_id, f.region, f.granted_on, f.amount_czk, f.duration_months, f.status_code, "
        "s.defaulted, s.pd, s.out_of_fold_pd, s.score_points, s.risk_band"
        + sql
        + f" order by {order}, f.loan_id limit ? offset ?",
        [*p, page_size, (page - 1) * page_size],
    )
    return Page(items=[LoanRow(**clean(r)) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/loans/{loan_id}", response_model=LoanDetail, summary="One loan and why it scored as it did")
def loan(loan_id: int, request: Request, scope: ScopeDep, serving: ServingDep) -> LoanDetail:
    where, p = scope.region_filter("f.region")
    row = serving.one(
        "select f.*, s.pd, s.out_of_fold_pd, s.score_points, s.risk_band, r.repayment_position, r.installments_due, "
        "r.installments_paid, r.shortfall_czk from credit.credit_loan_features f "
        "join credit.credit_loan_scores s using (loan_id) join reconciliation.rec_loan_repayments r using (loan_id) "
        f"where f.loan_id = ? and {where}",
        [loan_id, *p],
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan not found.")
    row = clean(row)
    m = model(request)
    values = {f.name: (float(row[f.name]) if row[f.name] is not None else None) for f in m.features}
    score = m.score(values)
    return LoanDetail(
        **{k: row[k] for k in LoanRow.model_fields},
        owner_age=row["owner_age"] if scope.sees_personal_data else None,
        owner_gender=scope.gender(row["owner_gender"]),
        repayment_position=row["repayment_position"],
        installments_due=row["installments_due"],
        installments_paid=row["installments_paid"],
        shortfall_czk=row["shortfall_czk"],
        score=Score(**score),
    )


@router.post("/score", response_model=Score, summary="Score a new application")
def score(body: Application, request: Request, scope: ScopeDep) -> Score:
    values = body.model_dump()
    if values["had_card"] is not None:
        values["had_card"] = float(values["had_card"])
    return Score(**model(request).score(values))
