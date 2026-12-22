"""Tests run against the real serving database (built from the dbt project) and a fresh operational database
created by the Alembic migrations, so they exercise the same schema production runs.

Set TEST_DATABASE_URL to a PostgreSQL URL to run the same tests on Postgres (CI does).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.main import create_app
from app.settings import ROOT, Settings

TEST_SECRET = "test-secret-for-the-ledgerwatch-suite-0123456789"
SERVING = Path(os.environ.get("LEDGERWATCH_SERVING_DB", ROOT / "serving/ledgerwatch_serving.duckdb"))


def migrate(url: str, revision: str = "head", down: bool = False) -> None:
    cfg = Config(str(ROOT / "app/alembic.ini"))
    cfg.attributes["url"] = url
    (command.downgrade if down else command.upgrade)(cfg, revision)


@pytest.fixture
def database_url(tmp_path) -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        engine = create_engine(url)
        with engine.begin() as c:  # a clean schema for every test
            c.execute(text("drop schema public cascade; create schema public"))
        engine.dispose()
    else:
        url = f"sqlite:///{tmp_path / 'ops.db'}"
    migrate(url)
    return url


@pytest.fixture
def app(database_url):
    if not SERVING.exists():
        pytest.skip("serving database not built (scripts/build_serving.py)")
    settings = Settings(serving_db=SERVING, database_url=database_url, secret_key=TEST_SECRET, environment="test")
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app, headers={"X-LedgerWatch-Client": "console"}) as c:
        yield c


def sign_in(client: TestClient, persona: str) -> TestClient:
    client.cookies.clear()
    assert client.post("/api/session", json={"persona_id": persona}).status_code == 200
    return client


@pytest.fixture
def as_persona(app):
    """Separate signed-in clients, one per persona, sharing one app and database."""
    clients: list[TestClient] = []

    def make(persona: str) -> TestClient:
        c = TestClient(app, headers={"X-LedgerWatch-Client": "console"})
        c.__enter__()
        clients.append(c)
        return sign_in(c, persona)

    yield make
    for c in clients:
        c.__exit__(None, None, None)
