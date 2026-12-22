from sqlalchemy import create_engine, inspect

from .conftest import migrate


def test_health_and_readiness(client):
    assert client.get("/api/health").json()["status"] == "ok"
    ready = client.get("/api/ready").json()
    assert ready["serving_db"] and ready["ops_db"] and ready["data_revision"]


def test_security_headers_and_request_id(client):
    r = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["x-request-id"] == "abc123"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_unknown_api_path_is_json_404(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["detail"] == "No such endpoint."


def test_rate_limit(client):
    codes = [client.post("/api/session", json={"persona_id": "jnovak"}).status_code for _ in range(125)]
    assert codes[0] == 200 and codes[-1] == 429


def test_openapi_documents_every_route(client):
    paths = client.get("/api/openapi.json").json()["paths"]
    for p in ("/api/alerts", "/api/alerts/{alert_id}/actions", "/api/credit/score", "/api/audit/cases"):
        assert p in paths


def test_migrations_go_down_and_up_again(database_url):
    migrate(database_url, "base", down=True)
    assert "cases" not in inspect(create_engine(database_url)).get_table_names()
    migrate(database_url)
    assert {"cases", "case_events", "access_events"} <= set(inspect(create_engine(database_url)).get_table_names())


def test_successful_probes_are_not_logged_but_requests_are(client, caplog):
    caplog.set_level("INFO", logger="ledgerwatch.access")
    client.get("/api/ready")
    client.get("/api/personas")
    paths = [getattr(r, "fields", {}).get("path") for r in caplog.records if r.name == "ledgerwatch.access"]
    assert paths == ["/api/personas"]
