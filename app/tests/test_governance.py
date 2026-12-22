"""The console must apply the same rules as the Snowflake policies, for every role."""

import datetime as dt


def _account_in(client, region):
    alerts = client.get("/api/alerts", params={"region": region, "page_size": 1}).json()["items"]
    return alerts[0]["account_id"]


def test_analyst_sees_every_region_but_masked_personal_data(as_persona):
    jana = as_persona("jnovak")
    assert len(jana.get("/api/overview").json()["regions"]) == 8
    account = jana.get("/api/accounts/1").json()
    assert account["holder"]["gender"] is None
    assert account["holder"]["birth_date_masked"] is True
    assert dt.date.fromisoformat(account["holder"]["birth_date"]).strftime("%m-%d") == "01-01"
    txs = jana.get("/api/accounts/1/transactions", params={"page_size": 200}).json()["items"]
    partners = [t["partner_account"] for t in txs if t["partner_account"]]
    assert partners and all(p.startswith("*****") and len(p) == 8 for p in partners)


def test_compliance_sees_personal_data_and_the_view_is_logged(as_persona):
    eva = as_persona("esvobodova")
    holder = eva.get("/api/accounts/1").json()["holder"]
    assert holder["gender"] in ("F", "M") and holder["birth_date_masked"] is False
    log = eva.get("/api/audit/access").json()["items"]
    assert log[0]["actor_name"] == "Eva Svobodová" and log[0]["detail"] == "account 1"


def test_regional_analyst_is_confined_to_south_moravia(as_persona):
    petr, jana = as_persona("pdvorak"), as_persona("jnovak")
    assert petr.get("/api/overview").json()["regions"] == ["south Moravia"]
    alerts = petr.get("/api/alerts", params={"page_size": 200}).json()
    assert alerts["total"] > 0 and {a["region"] for a in alerts["items"]} == {"south Moravia"}
    for path in (
        "/api/credit/loans?page_size=200",
        "/api/reconciliation/accounts?status=all&page_size=200",
        "/api/reconciliation/standing-orders?page_size=200",
    ):
        items = petr.get(path).json()["items"]
        assert {i["region"] for i in items} <= {"south Moravia"}, path

    prague_account = _account_in(jana, "Prague")
    prague_alert = jana.get("/api/alerts", params={"region": "Prague", "page_size": 1}).json()["items"][0]["alert_id"]
    # Outside his region things do not exist for him: 404, not 403, so their existence is not revealed.
    assert petr.get(f"/api/accounts/{prague_account}").status_code == 404
    assert petr.get(f"/api/accounts/{prague_account}/transactions").status_code == 404
    assert petr.get(f"/api/alerts/{prague_alert}").status_code == 404
    r = petr.post(f"/api/alerts/{prague_alert}/actions", json={"action": "claim", "version": 0})
    assert r.status_code == 404


def test_regional_totals_are_a_subset_of_the_bank(as_persona):
    petr, jana = as_persona("pdvorak"), as_persona("jnovak")
    assert petr.get("/api/overview").json()["accounts"] == 778
    assert jana.get("/api/overview").json()["accounts"] == 4500


def test_loan_detail_hides_age_and_gender_outside_compliance(as_persona):
    jana, eva = as_persona("jnovak"), as_persona("esvobodova")
    loan = jana.get("/api/credit/loans", params={"page_size": 1}).json()["items"][0]["loan_id"]
    assert jana.get(f"/api/credit/loans/{loan}").json()["owner_gender"] is None
    assert jana.get(f"/api/credit/loans/{loan}").json()["owner_age"] is None
    assert eva.get(f"/api/credit/loans/{loan}").json()["owner_gender"] in ("F", "M")


def test_audit_trail_is_compliance_only(as_persona):
    jana, petr = as_persona("jnovak"), as_persona("pdvorak")
    assert jana.get("/api/audit/cases").status_code == 403
    assert petr.get("/api/audit/access").status_code == 403
