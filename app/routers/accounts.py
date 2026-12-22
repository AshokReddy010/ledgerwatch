"""An account: who holds it (masked by role), its history, its ledger reconciliation, its orders and loan."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..governance import Scope
from ..ops.database import session
from ..ops.models import AccessEvent
from .alerts import AlertRow, MonthTurnover, Posting
from .common import Page, PageNo, PageSize, ScopeDep, ServingDep, clean

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


class Holder(BaseModel):
    client_id: int
    birth_date: dt.date | None
    birth_date_masked: bool
    gender: str | None
    age_at_end_of_data: int | None


class LedgerStatus(BaseModel):
    status: str
    final_balance_czk: float
    final_drift_czk: float
    posting_days: int
    matched_days: int
    rounding_days: int
    break_days: int
    max_abs_drift_czk: float
    first_drift_on: dt.date | None


class StandingOrder(BaseModel):
    order_id: int
    purpose: str | None
    payee_bank: str | None
    amount_czk: float
    months_due: int
    months_paid: int
    months_missed: int
    status: str


class Loan(BaseModel):
    loan_id: int
    granted_on: dt.date
    amount_czk: float
    duration_months: int
    monthly_payment_czk: float
    status: str
    is_bad: bool
    installments_due: int
    installments_paid: int
    shortfall_czk: float
    repayment_position: str
    risk_band: str | None
    pd: float | None


class AccountDetail(BaseModel):
    account_id: int
    region: str
    district_name: str
    opened_on: dt.date
    statement_frequency: str | None
    has_disponent: bool
    cards: int
    best_card: str | None
    holder: Holder
    ledger: LedgerStatus
    months: list[MonthTurnover]
    standing_orders: list[StandingOrder]
    loan: Loan | None
    alerts: list[AlertRow]


class LedgerDay(BaseModel):
    posted_on: dt.date
    postings: int
    net_posted_czk: float
    expected_closing_czk: float
    recorded_closing_czk: float
    drift_czk: float
    drift_change_czk: float
    is_interest_day: bool
    status: str
    drift_cause: str | None


def scoped_account(serving, scope: Scope, account_id: int) -> dict:
    where, params = scope.region_filter()
    row = serving.one(f"select * from core.dim_accounts where account_id = ? and {where}", [account_id, *params])
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found.")
    return row


@router.get("/{account_id}", response_model=AccountDetail, summary="Everything about one account")
def account(
    account_id: int, scope: ScopeDep, serving: ServingDep, db: Annotated[Session, Depends(session)]
) -> AccountDetail:
    a = scoped_account(serving, scope, account_id)
    client = serving.one("select * from core.dim_clients where client_id = ?", [a["owner_client_id"]])
    if scope.sees_personal_data:  # unmasked personal data is logged
        db.add(AccessEvent(actor=scope.persona.id, resource="client", detail=f"account {account_id}"))
        db.commit()
    ledger = clean(serving.one("select * from reconciliation.rec_ledger_accounts where account_id = ?", [account_id]))
    months = serving.rows(
        "select month, credits_czk, debits_czk, cash_in_czk, closing_balance_czk from core.fct_account_months "
        "where account_id = ? order by month",
        [account_id],
    )
    orders = serving.rows(
        "select * from reconciliation.rec_standing_orders where account_id = ? order by order_id", [account_id]
    )
    loan = serving.one(
        "select r.*, s.risk_band, s.pd from reconciliation.rec_loan_repayments r "
        "left join credit.credit_loan_scores s using (loan_id) where r.account_id = ?",
        [account_id],
    )
    alerts = serving.rows("select * from monitoring.mon_alerts where account_id = ? order by alert_on", [account_id])
    return AccountDetail(
        **{
            k: a[k]
            for k in (
                "account_id",
                "region",
                "district_name",
                "opened_on",
                "statement_frequency",
                "has_disponent",
                "cards",
                "best_card",
            )
        },
        holder=Holder(
            client_id=client["client_id"],
            birth_date=scope.birth_date(client["birth_date"]),
            birth_date_masked=not scope.sees_personal_data,
            gender=scope.gender(client["gender"]),
            age_at_end_of_data=client["age_at_end_of_data"],
        ),
        ledger=LedgerStatus(**{k: ledger[k] for k in LedgerStatus.model_fields}),
        months=[MonthTurnover(**clean(m)) for m in months],
        standing_orders=[StandingOrder(**{k: clean(o)[k] for k in StandingOrder.model_fields}) for o in orders],
        loan=Loan(**{k: clean(loan)[k] for k in Loan.model_fields}) if loan else None,
        alerts=[
            AlertRow(**{k: x[k] for k in AlertRow.model_fields if k in x}, status="", owner_name=None)
            for x in map(clean, alerts)
        ],
    )


@router.get("/{account_id}/transactions", response_model=Page[Posting], summary="Postings, newest first")
def transactions(
    account_id: int,
    scope: ScopeDep,
    serving: ServingDep,
    from_: Annotated[dt.date | None, Query(alias="from")] = None,
    to: dt.date | None = None,
    channel: str | None = None,
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[Posting]:
    scoped_account(serving, scope, account_id)
    sql, params = " from core.fct_transactions where account_id = ?", [account_id]
    if from_:
        sql += " and posted_on >= ?"
        params.append(from_)
    if to:
        sql += " and posted_on <= ?"
        params.append(to)
    if channel:
        sql += " and channel = ?"
        params.append(channel)
    total = serving.scalar("select count(*)" + sql, params)
    rows = serving.rows(
        "select transaction_id, posted_on, direction, channel, purpose, amount_czk, balance_after_czk, partner_bank, "
        "partner_account" + sql + " order by posted_on desc, transaction_id desc limit ? offset ?",
        [*params, page_size, (page - 1) * page_size],
    )
    items = [Posting(**{**clean(r), "partner_account": scope.account_number(r["partner_account"])}) for r in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/{account_id}/ledger", response_model=list[LedgerDay], summary="Day-by-day reconciliation")
def ledger(
    account_id: int,
    scope: ScopeDep,
    serving: ServingDep,
    only_drift: bool = False,
) -> list[LedgerDay]:
    scoped_account(serving, scope, account_id)
    sql = "select * from reconciliation.rec_ledger_daily where account_id = ?"
    if only_drift:
        sql += " and drift_change_czk <> 0"
    rows = serving.rows(sql + " order by posted_on", [account_id])
    return [LedgerDay(**{k: clean(r)[k] for k in LedgerDay.model_fields}) for r in rows]
