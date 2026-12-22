"""Bank-wide reconciliation: ledger status, the causes of drift, and standing-order exceptions."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .common import Page, PageNo, PageSize, ScopeDep, ServingDep, clean

router = APIRouter(prefix="/api/reconciliation", tags=["reconciliation"])


class Count(BaseModel):
    key: str
    count: int
    value: float | None = Field(default=None, description="A second measure; each endpoint says which")


class MonthDrift(BaseModel):
    month: str
    interest_rounding_czk: float
    other_czk: float


class Summary(BaseModel):
    accounts_by_status: list[Count]
    days_by_status: list[Count]
    drift_by_cause: list[Count] = Field(description="value: net drift in CZK")
    drift_by_month: list[MonthDrift]
    standing_orders_by_status: list[Count] = Field(description="value: months missed")
    loans_by_position: list[Count] = Field(description="value: shortfall against schedule, CZK")


class AccountRow(BaseModel):
    account_id: int
    region: str
    district_name: str
    status: str
    final_balance_czk: float
    final_drift_czk: float
    max_abs_drift_czk: float
    break_days: int
    drift_events: int
    drift_events_on_interest_days: int
    first_drift_on: str | None


class OrderRow(BaseModel):
    order_id: int
    account_id: int
    region: str
    purpose: str | None
    payee_bank: str | None
    amount_czk: float
    months_due: int
    months_paid: int
    months_missed: int
    status: str


@router.get("/summary", response_model=Summary, summary="Reconciliation across the accounts you can see")
def summary(scope: ScopeDep, serving: ServingDep) -> Summary:
    where, p = scope.region_filter("a.region")
    acc = "join core.dim_accounts a using (account_id) where " + where

    def counts(sql: str) -> list[Count]:
        return [Count(**clean(r)) for r in serving.rows(sql, p)]

    def by_status(table: str) -> list[Count]:
        return counts(f"select status as key, count(*) as count from {table} {acc} group by 1 order by 2 desc")

    return Summary(
        accounts_by_status=by_status("reconciliation.rec_ledger_accounts"),
        days_by_status=by_status("reconciliation.rec_ledger_daily"),
        drift_by_cause=counts(
            f"select drift_cause as key, count(*) as count, sum(drift_change_czk) as value "
            f"from reconciliation.rec_ledger_daily {acc} and drift_cause is not null group by 1 order by 2 desc"
        ),
        drift_by_month=[
            MonthDrift(**clean(r))
            for r in serving.rows(
                f"select strftime(date_trunc('month', posted_on), '%Y-%m') as month, "
                f"sum(case when drift_cause = 'interest posting rounded' then drift_change_czk else 0 end) "
                f"as interest_rounding_czk, "
                f"sum(case when drift_cause <> 'interest posting rounded' then drift_change_czk else 0 end) "
                f"as other_czk "
                f"from reconciliation.rec_ledger_daily {acc} and drift_cause is not null group by 1 order by 1",
                p,
            )
        ],
        standing_orders_by_status=counts(
            f"select status as key, count(*) as count, sum(months_missed) as value "
            f"from reconciliation.rec_standing_orders {acc} group by 1 order by 2 desc"
        ),
        loans_by_position=counts(
            f"select repayment_position as key, count(*) as count, sum(shortfall_czk) as value "
            f"from reconciliation.rec_loan_repayments {acc} group by 1 order by 2 desc"
        ),
    )


@router.get("/accounts", response_model=Page[AccountRow], summary="Accounts by ledger status, worst drift first")
def accounts(
    scope: ScopeDep,
    serving: ServingDep,
    status: Literal["needs investigation", "rounding only", "reconciled", "all"] = "needs investigation",
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[AccountRow]:
    where, p = scope.region_filter("a.region")
    sql = f" from reconciliation.rec_ledger_accounts r join core.dim_accounts a using (account_id) where {where}"
    if status != "all":
        sql += " and r.status = ?"
        p = [*p, status]
    total = serving.scalar("select count(*)" + sql, p)
    rows = serving.rows(
        "select r.*, a.region, a.district_name, cast(r.first_drift_on as varchar) as first_drift_on"
        + sql
        + " order by r.max_abs_drift_czk desc, r.account_id limit ? offset ?",
        [*p, page_size, (page - 1) * page_size],
    )
    return Page(
        items=[AccountRow(**{k: clean(r)[k] for k in AccountRow.model_fields}) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/standing-orders", response_model=Page[OrderRow], summary="Standing orders that did not run as ordered")
def standing_orders(
    scope: ScopeDep,
    serving: ServingDep,
    status: Literal["missed months", "stopped while on file", "never executed", "executing as ordered"] | None = None,
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[OrderRow]:
    where, p = scope.region_filter("a.region")
    sql = f" from reconciliation.rec_standing_orders o join core.dim_accounts a using (account_id) where {where}"
    if status:
        sql += " and o.status = ?"
        p = [*p, status]
    else:
        sql += " and o.status <> 'executing as ordered'"
    total = serving.scalar("select count(*)" + sql, p)
    rows = serving.rows(
        "select o.*, a.region" + sql + " order by o.months_missed desc, o.amount_czk desc limit ? offset ?",
        [*p, page_size, (page - 1) * page_size],
    )
    return Page(
        items=[OrderRow(**{k: clean(r)[k] for k in OrderRow.model_fields}) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
