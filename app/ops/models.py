"""Case management tables. The schema is owned by Alembic migrations (app/migrations); never create_all()."""

from __future__ import annotations

import datetime as dt
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class CaseStatus(StrEnum):
    OPEN = "open"  # no one has picked it up
    IN_REVIEW = "in_review"  # an analyst owns it
    ESCALATED = "escalated"  # waiting for a compliance decision
    CLOSED = "closed"  # no further action
    REPORTED = "reported"  # suspicious activity report filed with the Financial Analytical Unit


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("status in ('open', 'in_review', 'escalated', 'closed', 'reported')", name="ck_cases_status"),
        Index("ix_cases_status", "status"),
    )

    alert_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    region: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16), default=CaseStatus.OPEN.value)
    owner: Mapped[str | None] = mapped_column(String(32))
    escalated_by: Mapped[str | None] = mapped_column(String(32))
    disposition_note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Optimistic locking: UPDATEs carry "where version = <old>", so a concurrent change makes the second write
    # fail instead of silently overwriting the first. The application sets the new version itself.
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}

    events: Mapped[list[CaseEvent]] = relationship(back_populates="case", order_by="CaseEvent.id")


class CaseEvent(Base):
    """Append-only history of every action on a case."""

    __tablename__ = "case_events"
    __table_args__ = (Index("ix_case_events_alert", "alert_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("cases.alert_id"))
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actor: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(24))
    from_status: Mapped[str] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)

    case: Mapped[Case] = relationship(back_populates="events")


class AccessEvent(Base):
    """Who opened unmasked personal data, and when. Written whenever a compliance officer views a client."""

    __tablename__ = "access_events"
    __table_args__ = (Index("ix_access_events_at", "at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actor: Mapped[str] = mapped_column(String(32))
    resource: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(String(200))
