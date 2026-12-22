"""The console serves the same numbers the dbt project proved."""

import pytest


def test_alert_detail_shows_the_activity_behind_the_alert(as_persona):
    jana = as_persona("jnovak")
    for scenario in ("structuring", "pass-through", "turnover spike", "dormant reactivation"):
        alert = jana.get("/api/alerts", params={"scenario": scenario, "page_size": 1}).json()["items"][0]
        d = jana.get(f"/api/alerts/{alert['alert_id']}").json()
        assert d["postings"], scenario
        assert all(d["window_from"] <= p["posted_on"] <= d["window_to"] for p in d["postings"])
        assert d["months"] and d["scenario_note"]


def test_queue_filters_and_totals(as_persona):
    jana = as_persona("jnovak")
    assert jana.get("/api/alerts").json()["total"] == 319
    assert jana.get("/api/alerts", params={"scenario": "structuring"}).json()["total"] == 57
    amounts = [
        a["amount_czk"] for a in jana.get("/api/alerts", params={"sort": "amount", "page_size": 20}).json()["items"]
    ]
    assert amounts == sorted(amounts, reverse=True)
    assert jana.get("/api/alerts", params={"page_size": 500}).status_code == 422


def test_reconciliation_matches_the_dbt_results(as_persona):
    s = as_persona("jnovak").get("/api/reconciliation/summary").json()
    assert {c["key"]: c["count"] for c in s["accounts_by_status"]} == {
        "rounding only": 4364,
        "needs investigation": 68,
        "reconciled": 68,
    }
    interest = next(c for c in s["drift_by_cause"] if c["key"] == "interest posting rounded")
    assert interest["count"] == 44310 and interest["value"] == pytest.approx(-901.2)
    assert {c["key"]: c["count"] for c in s["standing_orders_by_status"]}["never executed"] == 382


def test_account_ledger_rebuilds_the_recorded_balance(as_persona):
    jana = as_persona("jnovak")
    worst = jana.get("/api/reconciliation/accounts").json()["items"][0]
    days = jana.get(f"/api/accounts/{worst['account_id']}/ledger").json()
    assert max(abs(d["drift_czk"]) for d in days) == pytest.approx(worst["max_abs_drift_czk"])
    for d in days:
        assert d["recorded_closing_czk"] - d["expected_closing_czk"] == pytest.approx(d["drift_czk"], abs=0.01)


def test_loan_explanations_reproduce_the_dbt_score(as_persona):
    jana = as_persona("jnovak")
    for loan in jana.get("/api/credit/loans", params={"page_size": 40}).json()["items"]:
        d = jana.get(f"/api/credit/loans/{loan['loan_id']}").json()
        assert d["score"]["pd"] == pytest.approx(loan["pd"], abs=2e-6)
        assert d["score"]["band"] == loan["risk_band"]
        assert d["score"]["points"] == loan["score_points"]


def test_inputs_outside_the_training_range_are_capped(as_persona):
    jana = as_persona("jnovak")
    at_max = jana.post("/api/credit/score", json={"days_closed_negative": 18}).json()
    beyond = jana.post("/api/credit/score", json={"days_closed_negative": 120}).json()
    assert beyond["pd"] == at_max["pd"]
    row = next(c for c in beyond["contributions"] if c["feature"] == "days_closed_negative")
    assert row["capped"] and row["given"] == 120 and row["value"] == 18


def test_scoring_an_application(as_persona):
    jana = as_persona("jnovak")
    typical = jana.post("/api/credit/score", json={}).json()
    risky = jana.post(
        "/api/credit/score", json={"days_closed_negative": 40, "lowest_balance_czk": -5000, "cash_share_of_debits": 0.9}
    ).json()
    assert risky["pd"] > typical["pd"]
    assert risky["reasons"][0] == "Days the account closed overdrawn"
    assert all(c["imputed"] for c in typical["contributions"])


@pytest.mark.parametrize(
    "body",
    [
        {"cash_share_of_debits": 1.5},
        {"amount_czk": -1},
        {"amount_czk": 100000, "duration_months": 24, "monthly_payment_czk": 500},
    ],
)
def test_implausible_applications_are_rejected(as_persona, body):
    assert as_persona("jnovak").post("/api/credit/score", json=body).status_code == 422


def test_model_card_names_what_is_excluded(as_persona):
    card = as_persona("jnovak").get("/api/credit/model").json()
    assert len(card["features"]) == 16 and card["excluded_inputs"] == ["gender", "age"]
