"""Prove the Snowflake governance works by signing in as each role and looking at the data.

    analyst                  birth dates are 1 January, gender is hidden, partner accounts show 3 digits
    regional analyst         sees only south Moravia's accounts and alerts
    compliance               sees real birth dates, gender and full account numbers
Fails if any role sees more, or less, than it should.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snowflake_session import connect  # noqa: E402


def one(cur, sql):
    return cur.execute(sql).fetchone()


def main() -> None:
    failures = []

    def check(ok, label):
        print(("PASS " if ok else "FAIL ") + label)
        if not ok:
            failures.append(label)

    with connect(role="LEDGERWATCH_ANALYST") as con:
        cur = con.cursor()
        n, jan1, genders = one(
            cur,
            """select count(*), count_if(month(birth_date) = 1 and day(birth_date) = 1),
                                       count(gender) from LEDGERWATCH.CORE.DIM_CLIENTS""",
        )
        check(n == 5369 and jan1 == n, f"analyst: all {n:,} birth dates masked to 1 January ({jan1:,})")
        check(genders == 0, f"analyst: gender hidden ({genders} visible)")
        shown, masked = one(
            cur,
            """select count(partner_account), count_if(partner_account like '*****%')
                                    from LEDGERWATCH.CORE.FCT_TRANSACTIONS""",
        )
        check(shown > 0 and masked == shown, f"analyst: {masked:,} of {shown:,} partner accounts masked")
        regions = one(cur, "select count(distinct region) from LEDGERWATCH.CORE.DIM_ACCOUNTS")[0]
        check(regions == 8, f"analyst: entitled to every region ({regions} of 8)")

    with connect(role="LEDGERWATCH_ANALYST_SOUTH_MORAVIA") as con:
        cur = con.cursor()
        regions = [r[0] for r in cur.execute("select distinct region from LEDGERWATCH.CORE.DIM_ACCOUNTS").fetchall()]
        check(regions == ["south Moravia"], f"regional analyst: accounts limited to {regions}")
        alert_regions = [
            r[0] for r in cur.execute("select distinct region from LEDGERWATCH.MONITORING.MON_ALERTS").fetchall()
        ]
        check(set(alert_regions) <= {"south Moravia"}, f"regional analyst: alerts limited to {alert_regions}")

    with connect(role="LEDGERWATCH_COMPLIANCE") as con:
        cur = con.cursor()
        n, jan1, genders = one(
            cur,
            """select count(*), count_if(month(birth_date) = 1 and day(birth_date) = 1),
                                       count(gender) from LEDGERWATCH.CORE.DIM_CLIENTS""",
        )
        check(jan1 < n / 10 and genders == n, f"compliance: real birth dates ({jan1} on 1 January) and gender")
        masked = one(cur, "select count_if(partner_account like '*****%') from LEDGERWATCH.CORE.FCT_TRANSACTIONS")[0]
        check(masked == 0, "compliance: partner accounts unmasked")
        regions = one(cur, "select count(distinct region) from LEDGERWATCH.MONITORING.MON_ALERTS")[0]
        check(regions == 8, f"compliance: alerts in all {regions} regions")

    if failures:
        raise SystemExit(f"{len(failures)} governance check(s) failed")


if __name__ == "__main__":
    main()
