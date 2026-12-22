"""Shared pieces for the routers: dependencies, paging and serialisation."""

from __future__ import annotations

import datetime as dt
import decimal
from typing import Annotated, Any, Generic, TypeVar

from fastapi import Depends, Query, Request
from pydantic import BaseModel

from ..auth import current_scope
from ..governance import Scope
from ..serving import ServingDB

T = TypeVar("T")


def serving(request: Request) -> ServingDB:
    return request.app.state.serving


ScopeDep = Annotated[Scope, Depends(current_scope)]
ServingDep = Annotated[ServingDB, Depends(serving)]
PageNo = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=200)]


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


def clean(row: dict[str, Any]) -> dict[str, Any]:
    """Decimals to floats; leave dates for pydantic."""
    return {k: float(v) if isinstance(v, decimal.Decimal) else v for k, v in row.items()}


def month_label(value: dt.date) -> str:
    return value.strftime("%Y-%m")
