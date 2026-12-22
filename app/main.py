"""The LedgerWatch console: API under /api, the built web app everywhere else.

Run locally:   uvicorn app.main:app --reload        API docs: http://localhost:8000/api/docs
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from . import __version__
from .credit import CreditModel
from .observability import RateLimit, RequestContext, configure_logging
from .ops.database import make_engine
from .routers import accounts, alerts, audit, credit, overview, reconciliation
from .routers import session as session_router
from .serving import ServingDB
from .settings import Settings

log = logging.getLogger("ledgerwatch")

TAGS = [
    {"name": "session", "description": "Sign in as a demo persona; the role decides what you can see and do."},
    {"name": "overview", "description": "What needs attention in your regions."},
    {"name": "alerts", "description": "The monitoring alert queue and case management."},
    {"name": "accounts", "description": "One account: holder (masked by role), history, ledger, orders, loan."},
    {"name": "reconciliation", "description": "Ledger status, causes of drift, standing-order exceptions."},
    {"name": "credit", "description": "The loan book, score explanations and live scoring."},
    {"name": "audit", "description": "Case decisions and personal-data access (compliance only)."},
    {"name": "service", "description": "Health and readiness."},
]


class Health(BaseModel):
    status: str
    version: str


class Ready(BaseModel):
    status: str
    serving_db: bool
    ops_db: bool
    data_revision: str | None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.serving = ServingDB(settings.serving_db)
        app.state.credit = CreditModel(app.state.serving)
        engine = make_engine(settings.database_url)
        app.state.engine = engine
        app.state.sessions = sessionmaker(engine, expire_on_commit=False)
        log.info(
            "started",
            extra={
                "fields": {
                    "version": __version__,
                    "environment": settings.environment,
                    "ops_db": engine.url.get_backend_name(),
                }
            },
        )
        yield
        engine.dispose()
        app.state.serving.close()

    app = FastAPI(
        title="LedgerWatch Console API",
        version=__version__,
        description=(
            "The API behind the LedgerWatch operations console: transaction-monitoring alerts and their cases, "
            "ledger reconciliation and the credit desk, over a Czech retail bank's 1993–1998 ledger. "
            "Every response is scoped to the signed-in role, with the same masking and regional access as the "
            "Snowflake policies. Source: github.com/AshokReddy010/ledgerwatch"
        ),
        openapi_tags=TAGS,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(RateLimit, limit=120, window=60)
    app.add_middleware(RequestContext)
    for module in (session_router, overview, alerts, accounts, reconciliation, credit, audit):
        app.include_router(module.router)

    @app.get("/api/health", response_model=Health, tags=["service"], summary="Liveness")
    def health() -> Health:
        return Health(status="ok", version=__version__)

    @app.get("/api/ready", response_model=Ready, tags=["service"], summary="Readiness: both databases answer")
    def ready(request: Request) -> Ready:
        serving_ok = ops_ok = False
        revision = None
        try:
            revision = request.app.state.serving.scalar("select revision from meta.build")
            serving_ok = True
        except Exception:  # noqa: BLE001 - readiness reports, it does not raise
            log.exception("serving database not ready")
        try:
            with request.app.state.engine.connect() as c:
                c.execute(text("select 1 from cases limit 1"))
            ops_ok = True
        except Exception:  # noqa: BLE001
            log.exception("operational database not ready")
        if not (serving_ok and ops_ok):
            raise HTTPException(503, "not ready")
        return Ready(status="ready", serving_db=serving_ok, ops_db=ops_ok, data_revision=revision)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(rest: str) -> None:
        raise HTTPException(404, "No such endpoint.")

    if settings.static_dir and settings.static_dir.exists():
        static: Path = settings.static_dir
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            candidate = (static / path).resolve()
            if path and candidate.is_file() and static.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app


configure_logging()
app = create_app()
