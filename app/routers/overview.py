"""The start page: what needs attention, for the signed-in person's regions."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ops import cases
from ..ops.database import session
from .common import ScopeDep, ServingDep, clean
from .reconciliation import Count

router = APIRouter(prefix="/api", tags=["overview"])


class Build(BaseModel):
    built_at: str
    revision: str
    tests_passed: int
    tests_warned: int
    tests_failed: int
    data_from: str
    data_to: str


class Overview(BaseModel):
    regions: list[str]
    accounts: int
    alerts_by_status: list[Count]
    alerts_by_scenario: list[Count]
    my_open_cases: int
    awaiting_my_decision: int
    ledger_by_status: list[Count]
    standing_order_exceptions: int
    loans_by_band: list[Count] = Field(description="value: loans that defaulted")
    build: Build


@router.get("/overview", response_model=Overview, summary="What needs attention")
def overview(scope: ScopeDep, serving: ServingDep, db: Annotated[Session, Depends(session)]) -> Overview:
    where, p = scope.region_filter("a.region")
    acc = f"join core.dim_accounts a using (account_id) where {where}"
    alerts = serving.rows(f"select alert_id, scenario from monitoring.mon_alerts a where {where}", p)
    known = cases.statuses(db, [a["alert_id"] for a in alerts])
    by_status: dict[str, int] = {}
    by_scenario: dict[str, int] = {}
    mine = awaiting = 0
    for a in alerts:
        case = known.get(a["alert_id"])
        st = case.status if case else "open"
        by_status[st] = by_status.get(st, 0) + 1
        by_scenario[a["scenario"]] = by_scenario.get(a["scenario"], 0) + 1
        if case and case.owner == scope.persona.id and st == "in_review":
            mine += 1
        if case and st == "escalated" and scope.sees_personal_data and case.escalated_by != scope.persona.id:
            awaiting += 1
    order = ["open", "in_review", "escalated", "closed", "reported"]
    return Overview(
        regions=list(scope.regions),
        accounts=serving.scalar(f"select count(*) from core.dim_accounts a where {where}", p),
        alerts_by_status=[Count(key=s, count=by_status.get(s, 0)) for s in order],
        alerts_by_scenario=[Count(key=k, count=v) for k, v in sorted(by_scenario.items(), key=lambda kv: -kv[1])],
        my_open_cases=mine,
        awaiting_my_decision=awaiting,
        ledger_by_status=[
            Count(**clean(r))
            for r in serving.rows(
                "select status as key, count(*) as count from reconciliation.rec_ledger_accounts "
                f"{acc} group by 1 order by 2 desc",
                p,
            )
        ],
        standing_order_exceptions=serving.scalar(
            f"select count(*) from reconciliation.rec_standing_orders {acc} and status <> 'executing as ordered'", p
        ),
        loans_by_band=[
            Count(**clean(r))
            for r in serving.rows(
                "select s.risk_band as key, count(*) as count, sum(case when s.defaulted then 1 else 0 end) as value "
                f"from credit.credit_loan_scores s join credit.credit_loan_features f using (loan_id) "
                f"where {where.replace('a.region', 'f.region')} group by 1 order by 1",
                p,
            )
        ],
        build=Build(
            **{
                k: str(v) if k in ("built_at", "revision", "data_from", "data_to") else v
                for k, v in serving.one("select * from meta.build").items()
            }
        ),
    )
