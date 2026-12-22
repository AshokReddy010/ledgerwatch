"""The audit trail, for compliance: every case decision and every view of unmasked personal data."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import require_compliance
from ..governance import PERSONAS, Scope
from ..ops.database import session
from ..ops.models import AccessEvent, CaseEvent
from .common import Page, PageNo, PageSize

router = APIRouter(prefix="/api/audit", tags=["audit"])
Compliance = Annotated[Scope, Depends(require_compliance)]
Db = Annotated[Session, Depends(session)]


class CaseEventRow(BaseModel):
    id: int
    at: dt.datetime
    alert_id: str
    actor_name: str
    action: str
    from_status: str
    to_status: str
    note: str | None


class AccessRow(BaseModel):
    id: int
    at: dt.datetime
    actor_name: str
    resource: str
    detail: str | None


def _name(pid: str) -> str:
    return PERSONAS[pid].name if pid in PERSONAS else pid


@router.get("/cases", response_model=Page[CaseEventRow], summary="Every case decision, newest first")
def case_events(scope: Compliance, db: Db, page: PageNo = 1, page_size: PageSize = 50) -> Page[CaseEventRow]:
    total = db.scalar(select(func.count()).select_from(CaseEvent))
    rows = db.scalars(select(CaseEvent).order_by(CaseEvent.id.desc()).limit(page_size).offset((page - 1) * page_size))
    return Page(
        items=[
            CaseEventRow(
                id=e.id,
                at=e.at,
                alert_id=e.alert_id,
                actor_name=_name(e.actor),
                action=e.action,
                from_status=e.from_status,
                to_status=e.to_status,
                note=e.note,
            )
            for e in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/access", response_model=Page[AccessRow], summary="Views of unmasked personal data, newest first")
def access_events(scope: Compliance, db: Db, page: PageNo = 1, page_size: PageSize = 50) -> Page[AccessRow]:
    total = db.scalar(select(func.count()).select_from(AccessEvent))
    rows = db.scalars(
        select(AccessEvent).order_by(AccessEvent.id.desc()).limit(page_size).offset((page - 1) * page_size)
    )
    return Page(
        items=[
            AccessRow(id=e.id, at=e.at, actor_name=_name(e.actor), resource=e.resource, detail=e.detail) for e in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
