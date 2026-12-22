"""The alert queue and case management."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..governance import PERSONAS, Scope
from ..ops import cases
from ..ops.database import session
from ..ops.models import Case, CaseEvent, CaseStatus
from .common import Page, PageNo, PageSize, ScopeDep, ServingDep, clean

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
DbDep = Annotated[Session, Depends(session)]

SCENARIOS = ("structuring", "pass-through", "turnover spike", "dormant reactivation")
SCENARIO_NOTES = {
    "structuring": "Repeated cash deposits just under the 50,000 CZK line in a short window: the pattern of someone "
    "splitting cash to stay under a reporting threshold.",
    "pass-through": "Money arrives and almost all of it leaves again within days: the account may be a conduit for "
    "someone else's funds.",
    "turnover spike": "A month's incoming money far above the account's own recent history.",
    "dormant reactivation": "A large credit on an account that had been quiet for six months or more.",
}


class CaseOut(BaseModel):
    status: str
    owner: str | None
    owner_name: str | None
    escalated_by: str | None
    note: str | None
    version: int
    updated_at: dt.datetime | None
    allowed_actions: list[str]


class AlertRow(BaseModel):
    alert_id: str
    scenario: str
    account_id: int
    region: str
    alert_on: dt.date
    amount_czk: float
    reason: str
    alerts_on_account: int
    status: str
    owner_name: str | None


class EventOut(BaseModel):
    at: dt.datetime
    actor: str
    actor_name: str
    action: str
    from_status: str
    to_status: str
    note: str | None


class Posting(BaseModel):
    transaction_id: int
    posted_on: dt.date
    direction: str
    channel: str | None
    purpose: str | None
    amount_czk: float
    balance_after_czk: float
    partner_bank: str | None
    partner_account: str | None


class MonthTurnover(BaseModel):
    month: dt.date
    credits_czk: float
    debits_czk: float
    cash_in_czk: float
    closing_balance_czk: float


class AlertDetail(AlertRow):
    scenario_note: str
    case: CaseOut
    events: list[EventOut]
    window_from: dt.date
    window_to: dt.date
    postings: list[Posting]
    months: list[MonthTurnover]
    other_alerts: list[AlertRow]


class ActionIn(BaseModel):
    action: cases.Action
    version: int = Field(ge=0, description="The case version you are acting on, from the alert detail")
    note: str | None = Field(default=None, max_length=2000)


def _name(persona_id: str | None) -> str | None:
    return PERSONAS[persona_id].name if persona_id in PERSONAS else persona_id


def case_out(case: Case, scope: Scope) -> CaseOut:
    return CaseOut(
        status=case.status,
        owner=case.owner,
        owner_name=_name(case.owner),
        escalated_by=case.escalated_by,
        note=case.disposition_note,
        version=case.version,
        updated_at=case.updated_at,
        allowed_actions=[a.value for a in cases.allowed_actions(case, scope)],
    )


def _alert(serving, scope: Scope, alert_id: str) -> dict:
    where, params = scope.region_filter()
    row = serving.one(f"select * from monitoring.mon_alerts where alert_id = ? and {where}", [alert_id, *params])
    if row is None:  # also for alerts outside the persona's regions: do not reveal that they exist
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found.")
    return clean(row)


@router.get("", response_model=Page[AlertRow], summary="The alert queue")
def queue(
    scope: ScopeDep,
    serving: ServingDep,
    db: DbDep,
    status_: Annotated[list[CaseStatus] | None, Query(alias="status")] = None,
    scenario: Annotated[list[str] | None, Query()] = None,
    region: str | None = None,
    account_id: int | None = None,
    mine: bool = False,
    sort: Literal["newest", "oldest", "amount"] = "newest",
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[AlertRow]:
    where, params = scope.region_filter()
    sql = f"select * from monitoring.mon_alerts where {where}"
    if scenario:
        sql += f" and scenario in ({', '.join('?' * len(scenario))})"
        params += scenario
    if region:
        sql += " and region = ?"
        params.append(region)
    if account_id is not None:
        sql += " and account_id = ?"
        params.append(account_id)
    sql += {
        "newest": " order by alert_on desc, alert_id",
        "oldest": " order by alert_on, alert_id",
        "amount": " order by amount_czk desc, alert_id",
    }[sort]
    alerts = [clean(r) for r in serving.rows(sql, params)]
    known = cases.statuses(db)
    wanted = {s.value for s in status_} if status_ else None
    rows = []
    for a in alerts:
        case = known.get(a["alert_id"])
        st = case.status if case else CaseStatus.OPEN.value
        owner = case.owner if case else None
        if wanted and st not in wanted:
            continue
        if mine and owner != scope.persona.id:
            continue
        rows.append(AlertRow(**{k: a[k] for k in AlertRow.model_fields if k in a}, status=st, owner_name=_name(owner)))
    start = (page - 1) * page_size
    return Page(items=rows[start : start + page_size], total=len(rows), page=page, page_size=page_size)


@router.get("/{alert_id}", response_model=AlertDetail, summary="One alert, the account's activity around it, the case")
def detail(alert_id: str, scope: ScopeDep, serving: ServingDep, db: DbDep) -> AlertDetail:
    a = _alert(serving, scope, alert_id)
    case = cases.get_or_new(db, alert_id, a["region"])
    known = cases.statuses(db)
    on = a["alert_on"]
    if a["scenario"] == "turnover spike":  # the alert is dated to the month
        window_from, window_to = on, (on.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    else:
        window_from, window_to = on - dt.timedelta(days=14), on + dt.timedelta(days=14)
    postings = serving.rows(
        "select transaction_id, posted_on, direction, channel, purpose, amount_czk, balance_after_czk, partner_bank, "
        "partner_account from core.fct_transactions where account_id = ? and posted_on between ? and ? "
        "order by posted_on, transaction_id",
        [a["account_id"], window_from, window_to],
    )
    months = serving.rows(
        "select month, credits_czk, debits_czk, cash_in_czk, closing_balance_czk from core.fct_account_months "
        "where account_id = ? and month between ? and ? order by month",
        [a["account_id"], on - dt.timedelta(days=365), on + dt.timedelta(days=120)],
    )
    others = serving.rows(
        "select * from monitoring.mon_alerts where account_id = ? and alert_id <> ? order by alert_on",
        [a["account_id"], alert_id],
    )
    events = [] if case.version == 0 else list(case.events)
    return AlertDetail(
        **{k: a[k] for k in AlertRow.model_fields if k in a},
        status=case.status,
        owner_name=_name(case.owner),
        scenario_note=SCENARIO_NOTES[a["scenario"]],
        case=case_out(case, scope),
        events=[
            EventOut(
                at=e.at,
                actor=e.actor,
                actor_name=_name(e.actor) or e.actor,
                action=e.action,
                from_status=e.from_status,
                to_status=e.to_status,
                note=e.note,
            )
            for e in events
        ],
        window_from=window_from,
        window_to=window_to,
        postings=[
            Posting(**{**clean(p), "partner_account": scope.account_number(p["partner_account"])}) for p in postings
        ],
        months=[MonthTurnover(**clean(m)) for m in months],
        other_alerts=[
            AlertRow(
                **{k: o[k] for k in AlertRow.model_fields if k in o},
                status=(known[o["alert_id"]].status if o["alert_id"] in known else "open"),
                owner_name=_name(known[o["alert_id"]].owner) if o["alert_id"] in known else None,
            )
            for o in map(clean, others)
        ],
    )


@router.post("/{alert_id}/actions", response_model=CaseOut, summary="Claim, release, close, escalate or decide a case")
def act(alert_id: str, body: ActionIn, scope: ScopeDep, serving: ServingDep, db: DbDep) -> CaseOut:
    a = _alert(serving, scope, alert_id)
    try:
        case = cases.apply(db, scope, alert_id, a["region"], body.action, body.version, body.note)
    except cases.CaseError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return case_out(case, scope)


__all__ = ["router", "CaseEvent"]
