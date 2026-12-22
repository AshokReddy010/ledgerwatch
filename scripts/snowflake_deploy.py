"""Apply the idempotent Snowflake SQL (governance, change feed) as the service user.

    python scripts/snowflake_deploy.py snowflake/10_governance.sql snowflake/20_change_feed.sql

Each file switches to the role it needs with USE ROLE; every statement is CREATE ... IF NOT EXISTS, GRANT or MERGE,
so rerunning changes nothing. 00_bootstrap.sql is run once by an ACCOUNTADMIN and is not applied here.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snowflake_session import connect  # noqa: E402


def main(paths: list[str]) -> None:
    con = connect(role="LEDGERWATCH_ADMIN")
    try:
        for path in paths:
            for cursor in con.execute_string(Path(path).read_text(), remove_comments=True):
                status = cursor.fetchone()
                print(
                    f"{Path(path).name}: {cursor.query.strip().splitlines()[0][:90]} -> {status[0] if status else 'ok'}"
                )
    finally:
        con.close()


if __name__ == "__main__":
    main(sys.argv[1:])
