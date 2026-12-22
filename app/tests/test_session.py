import datetime as dt

import jwt

from .conftest import TEST_SECRET, sign_in


def test_personas_are_public_and_everything_else_needs_a_session(client):
    assert len(client.get("/api/personas").json()) == 4
    for path in ("/api/overview", "/api/alerts", "/api/accounts/1", "/api/credit/loans", "/api/audit/cases"):
        assert client.get(path).status_code == 401, path
    assert client.get("/api/session").json()["persona"] is None


def test_sign_in_sets_a_strict_httponly_cookie(client):
    r = client.post("/api/session", json={"persona_id": "jnovak"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.get("/api/session").json()["persona"]["name"] == "Jana Novák"


def test_unknown_persona_is_refused(client):
    assert client.post("/api/session", json={"persona_id": "mallory"}).status_code == 404


def test_tampered_and_expired_tokens_are_refused(client):
    forged = jwt.encode(
        {"sub": "esvobodova", "role": "compliance", "exp": dt.datetime.now(dt.UTC) + dt.timedelta(hours=1)},
        "not-the-secret-but-long-enough-to-be-valid-0123",
        "HS256",
    )
    client.cookies.set("lw_session", forged)
    assert client.get("/api/overview").status_code == 401
    expired = jwt.encode(
        {"sub": "jnovak", "role": "analyst", "exp": dt.datetime.now(dt.UTC) - dt.timedelta(minutes=1)},
        TEST_SECRET,
        "HS256",
    )
    client.cookies.set("lw_session", expired)
    r = client.get("/api/overview")
    assert r.status_code == 401 and "ended" in r.json()["detail"]


def test_a_token_cannot_claim_a_role_its_persona_does_not_have(client):
    escalated = jwt.encode(
        {"sub": "jnovak", "role": "compliance", "exp": dt.datetime.now(dt.UTC) + dt.timedelta(hours=1)},
        TEST_SECRET,
        "HS256",
    )
    client.cookies.set("lw_session", escalated)
    assert client.get("/api/overview").status_code == 401


def test_changes_need_the_console_header(app, client):
    sign_in(client, "jnovak")
    alert = client.get("/api/alerts").json()["items"][0]["alert_id"]
    del client.headers["X-LedgerWatch-Client"]
    r = client.post(f"/api/alerts/{alert}/actions", json={"action": "claim", "version": 0})
    assert r.status_code == 403


def test_sign_out_clears_the_session(client):
    sign_in(client, "jnovak")
    assert client.delete("/api/session").status_code == 204
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/session").json()["persona"] is None
