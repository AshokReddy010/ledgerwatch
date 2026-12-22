"""The case workflow end to end through the API."""

NOTE = "Customer is a car dealer; deposits match invoices on file."


def _open_alert(client, region=None):
    params = {"status": "open", "page_size": 1}
    if region:
        params["region"] = region
    return client.get("/api/alerts", params=params).json()["items"][0]["alert_id"]


def _act(client, alert, action, note=None):
    version = client.get(f"/api/alerts/{alert}").json()["case"]["version"]
    return client.post(f"/api/alerts/{alert}/actions", json={"action": action, "version": version, "note": note})


def test_claim_then_close_with_a_reason(as_persona):
    jana = as_persona("jnovak")
    alert = _open_alert(jana)
    assert jana.get(f"/api/alerts/{alert}").json()["case"]["allowed_actions"] == ["claim"]
    r = _act(jana, alert, "claim")
    assert r.status_code == 200 and r.json()["status"] == "in_review" and r.json()["owner_name"] == "Jana Novák"
    assert _act(jana, alert, "close", "ok").status_code == 422  # reason too short
    r = _act(jana, alert, "close", NOTE)
    assert r.status_code == 200 and r.json()["status"] == "closed" and r.json()["note"] == NOTE
    events = jana.get(f"/api/alerts/{alert}").json()["events"]
    assert [e["action"] for e in events] == ["claim", "close"]
    assert jana.get("/api/alerts", params={"status": "closed"}).json()["total"] == 1


def test_only_the_owner_can_close(as_persona):
    jana, petr = as_persona("jnovak"), as_persona("pdvorak")
    alert = _open_alert(jana, "south Moravia")
    assert _act(petr, alert, "claim").status_code == 200
    r = _act(jana, alert, "close", NOTE)
    assert r.status_code == 403 and "owns" in r.json()["detail"]
    assert _act(jana, alert, "claim").status_code == 409  # already in review


def test_escalation_needs_a_second_compliance_officer(as_persona):
    jana, eva, tomas = as_persona("jnovak"), as_persona("esvobodova"), as_persona("tcerny")
    alert = _open_alert(jana)
    _act(jana, alert, "claim")
    assert _act(jana, alert, "escalate", NOTE).json()["status"] == "escalated"
    assert _act(jana, alert, "report", NOTE).status_code == 403  # analysts cannot decide
    assert eva.get("/api/overview").json()["awaiting_my_decision"] == 1

    # Eva escalates a case herself: she cannot then decide it; Tomáš can.
    other = _open_alert(eva)
    _act(eva, other, "claim")
    _act(eva, other, "escalate", NOTE)
    assert "report" not in eva.get(f"/api/alerts/{other}").json()["case"]["allowed_actions"]
    assert _act(eva, other, "report", NOTE).status_code == 403
    assert _act(tomas, other, "report", NOTE).json()["status"] == "reported"

    assert _act(eva, alert, "decline", NOTE).json()["status"] == "closed"
    assert _act(jana, alert, "reopen", NOTE).status_code == 403
    assert _act(eva, alert, "reopen", NOTE).json()["status"] == "open"
    trail = eva.get("/api/audit/cases").json()
    assert trail["total"] == 7 and trail["items"][0]["action"] == "reopen"


def test_a_stale_version_is_refused(as_persona):
    jana, petr = as_persona("jnovak"), as_persona("pdvorak")
    alert = _open_alert(jana, "south Moravia")
    seen = jana.get(f"/api/alerts/{alert}").json()["case"]["version"]
    assert _act(petr, alert, "claim").status_code == 200  # Petr gets there first
    r = jana.post(f"/api/alerts/{alert}/actions", json={"action": "claim", "version": seen})
    assert r.status_code == 409 and "Someone else" in r.json()["detail"]


def test_release_returns_the_case_to_the_queue(as_persona):
    jana = as_persona("jnovak")
    alert = _open_alert(jana)
    _act(jana, alert, "claim")
    assert jana.get("/api/alerts", params={"mine": True}).json()["total"] == 1
    assert _act(jana, alert, "release").json()["status"] == "open"
    assert jana.get("/api/alerts", params={"mine": True}).json()["total"] == 0


def test_unknown_action_is_a_validation_error(as_persona):
    jana = as_persona("jnovak")
    alert = _open_alert(jana)
    assert jana.post(f"/api/alerts/{alert}/actions", json={"action": "approve", "version": 0}).status_code == 422


def test_simultaneous_claims_have_exactly_one_winner(as_persona):
    """Both requests carry version 0 and race; the database's version check lets only one through."""
    import threading

    jana, eva = as_persona("jnovak"), as_persona("esvobodova")
    alert = _open_alert(jana)
    barrier = threading.Barrier(2)
    codes: list[int] = []

    def claim(client):
        barrier.wait()
        r = client.post(f"/api/alerts/{alert}/actions", json={"action": "claim", "version": 0})
        codes.append(r.status_code)

    threads = [threading.Thread(target=claim, args=(c,)) for c in (jana, eva)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [200, 409]
    events = jana.get(f"/api/alerts/{alert}").json()["events"]
    assert [e["action"] for e in events] == ["claim"]  # one decision recorded, not two
