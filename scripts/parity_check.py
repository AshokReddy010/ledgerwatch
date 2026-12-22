"""Check that Snowflake and DuckDB produce the same results from the same dbt project.

Runs the same questions against both warehouses and compares the answers: row counts, money totals and the
headline findings. Snowflake receives December 1998 through the change feed and DuckDB loads it in bulk, so
agreement also shows the feed lost or duplicated nothing.
"""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]

QUESTIONS = {
    "transactions": "select count(*), sum(signed_amount_czk) from core.fct_transactions",
    "account months": "select count(*), sum(credits_czk) from core.fct_account_months",
    "ledger days by status": "select status, count(*) from reconciliation.rec_ledger_daily group by 1 order by 1",
    "ledger accounts by status": "select status, count(*) from reconciliation.rec_ledger_accounts "
    "group by 1 order by 1",
    "bank-wide interest rounding": "select sum(drift_change_czk) from reconciliation.rec_ledger_daily "
    "where drift_cause = 'interest posting rounded'",
    "standing orders by status": "select status, count(*), sum(months_missed) from reconciliation.rec_standing_orders "
    "group by 1 order by 1",
    "loans by position": "select status_code, repayment_position, count(*) from reconciliation.rec_loan_repayments "
    "group by 1, 2 order by 1, 2",
    "alerts by scenario": "select scenario, count(*), count(distinct account_id) from monitoring.mon_alerts "
    "group by 1 order by 1",
    "credit features": "select count(*), sum(case when defaulted then 1 else 0 end), round(avg(payment_to_income), 6) "
    "from credit.credit_loan_features",
    "risk bands": "select risk_band, count(*) from credit.credit_loan_scores group by 1 order by 1",
}


def normalise(rows):
    out = []
    for row in rows:
        out.append(tuple(round(float(v), 4) if isinstance(v, (float, Decimal)) else v for v in row))
    return out


def main() -> None:
    import duckdb  # noqa: PLC0415
    from snowflake_session import connect  # noqa: PLC0415

    local = duckdb.connect(os.environ.get("LEDGERWATCH_DUCKDB", str(ROOT / "ledgerwatch.duckdb")), read_only=True)
    remote = connect(role="LEDGERWATCH_COMPLIANCE").cursor()
    remote.execute("use database LEDGERWATCH")
    differences = 0
    for name, sql in QUESTIONS.items():
        a = normalise(local.sql(sql).fetchall())
        b = normalise(remote.execute(sql).fetchall())
        same = a == b
        differences += not same
        print(f"{'same' if same else 'DIFFERENT':<9} {name}: {a if same else f'duckdb {a} | snowflake {b}'}")
    if differences:
        raise SystemExit(f"{differences} answer(s) differ between DuckDB and Snowflake")


if __name__ == "__main__":
    main()
