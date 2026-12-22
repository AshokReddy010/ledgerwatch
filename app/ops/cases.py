"""The alert case workflow, kept apart from HTTP so the rules can be read and tested on their own.

    open ──claim──▶ in_review ──close──▶ closed ◀──decide: close── escalated
      ▲                 │                  │                          │
      │                 └────escalate──────┼─────────────────────────▶│
      └───────────────reopen (compliance)──┘                decide: report ──▶ reported

Rules:
- Anyone may claim an open case in a region they can see; only the owner may close or escalate it.
- Closing or escalating needs a written reason of at least 20 characters.
- Only compliance decides an escalated case, and never the person who escalated it (four-eyes).
- Every change names the version it was based on; a stale version is refused, so two people cannot overwrite
  each other's decision.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..governance import Role, Scope
from .models import Case, CaseEvent, CaseStatus

MIN_NOTE = 20


class Action(StrEnum):
    CLAIM = "claim"
    RELEASE = "release"
    CLOSE = "close"
    ESCALATE = "escalate"
    REPORT = "report"
    DECLINE = "decline"  # compliance closes an escalated case without a report
    REOPEN = "reopen"


class CaseError(Exception):
    status_code = 409

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        if status_code:
            self.status_code = status_code


@dataclass(frozen=True)
class Transition:
    from_status: tuple[CaseStatus, ...]
    to_status: CaseStatus
    needs_note: bool
    compliance_only: bool = False
    owner_only: bool = False


TRANSITIONS: dict[Action, Transition] = {
    Action.CLAIM: Transition((CaseStatus.OPEN,), CaseStatus.IN_REVIEW, needs_note=False),
    Action.RELEASE: Transition((CaseStatus.IN_REVIEW,), CaseStatus.OPEN, needs_note=False, owner_only=True),
    Action.CLOSE: Transition((CaseStatus.IN_REVIEW,), CaseStatus.CLOSED, needs_note=True, owner_only=True),
    Action.ESCALATE: Transition((CaseStatus.IN_REVIEW,), CaseStatus.ESCALATED, needs_note=True, owner_only=True),
    Action.REPORT: Transition((CaseStatus.ESCALATED,), CaseStatus.REPORTED, needs_note=True, compliance_only=True),
    Action.DECLINE: Transition((CaseStatus.ESCALATED,), CaseStatus.CLOSED, needs_note=True, compliance_only=True),
    Action.REOPEN: Transition(
        (CaseStatus.CLOSED, CaseStatus.REPORTED), CaseStatus.OPEN, needs_note=True, compliance_only=True
    ),
}


def get_or_new(db: Session, alert_id: str, region: str) -> Case:
    case = db.get(Case, alert_id)
    if case is None:
        case = Case(alert_id=alert_id, region=region, status=CaseStatus.OPEN.value, version=0)
    return case


def statuses(db: Session, alert_ids: list[str] | None = None) -> dict[str, Case]:
    query = select(Case)
    if alert_ids is not None:
        query = query.where(Case.alert_id.in_(alert_ids))
    return {c.alert_id: c for c in db.scalars(query)}


def allowed_actions(case: Case, scope: Scope) -> list[Action]:
    actions = []
    for action, t in TRANSITIONS.items():
        if CaseStatus(case.status) not in t.from_status:
            continue
        if t.compliance_only and scope.role is not Role.COMPLIANCE:
            continue
        if t.owner_only and case.owner != scope.persona.id:
            continue
        if action in (Action.REPORT, Action.DECLINE) and case.escalated_by == scope.persona.id:
            continue
        actions.append(action)
    return actions


def apply(
    db: Session, scope: Scope, alert_id: str, region: str, action: Action, version: int, note: str | None
) -> Case:
    if not scope.can_see_region(region):
        raise CaseError("Alert not found.", 404)
    t = TRANSITIONS[action]
    case = get_or_new(db, alert_id, region)
    if case.version != version:
        raise CaseError("Someone else changed this case while you were working on it. Reload it to see their decision.")
    if CaseStatus(case.status) not in t.from_status:
        raise CaseError(f"A case that is {case.status.replace('_', ' ')} cannot be given '{action}'.")
    if t.compliance_only and scope.role is not Role.COMPLIANCE:
        raise CaseError("Only compliance officers can do this.", 403)
    if t.owner_only and case.owner != scope.persona.id:
        raise CaseError("Only the analyst who owns this case can do this. Claim it first.", 403)
    if action in (Action.REPORT, Action.DECLINE) and case.escalated_by == scope.persona.id:
        raise CaseError("You escalated this case, so another compliance officer has to decide it.", 403)
    note = (note or "").strip() or None
    if t.needs_note and (note is None or len(note) < MIN_NOTE):
        raise CaseError(f"Give a reason of at least {MIN_NOTE} characters.", 422)

    from_status = case.status
    case.status = t.to_status.value
    case.version += 1
    case.updated_at = dt.datetime.now(dt.UTC)
    if action is Action.CLAIM:
        case.owner = scope.persona.id
    elif action in (Action.RELEASE, Action.ESCALATE, Action.REOPEN):
        case.owner = None
    if action is Action.ESCALATE:
        case.escalated_by = scope.persona.id
    if action is Action.REOPEN:
        case.escalated_by = None
    if t.needs_note:
        case.disposition_note = note
    db.add(case)
    db.add(
        CaseEvent(
            alert_id=alert_id,
            actor=scope.persona.id,
            action=action.value,
            from_status=from_status,
            to_status=case.status,
            note=note,
            at=case.updated_at,
        )
    )
    try:
        db.commit()
    except (StaleDataError, IntegrityError) as exc:  # lost a race with another decision on the same case
        db.rollback()
        raise CaseError(
            "Someone else changed this case while you were working on it. Reload it to see their decision."
        ) from exc
    db.refresh(case)
    return case
