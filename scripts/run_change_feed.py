"""Run the change feed once: copy December 1998's daily files into the landing table, merge them into RAW.TRANS.

The tasks stay suspended (no idle schedule spending credits); EXECUTE TASK runs the root and Snowflake runs the
merge task after it. The script waits for both and checks that RAW.TRANS now holds every posting in the file.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_raw import expected_rows  # noqa: E402
from snowflake_session import connect  # noqa: E402


def main() -> None:
    con = connect(role="LEDGERWATCH_LOADER")
    cur = con.cursor()
    cur.execute("use schema LEDGERWATCH.OPS")
    before = cur.execute('select count(*) from LEDGERWATCH.RAW."TRANS"').fetchone()[0]
    print(f"RAW.TRANS before the feed: {before:,} postings (to 30 November 1998)")
    # Start from an empty landing table; TRUNCATE also clears its load metadata, so the task copies all 31 files.
    cur.execute("truncate table trans_landing")
    cur.execute("alter task merge_daily_postings resume")  # a child must be resumed for the root to trigger it
    try:
        started = cur.execute("select to_varchar(current_timestamp(), 'YYYY-MM-DD HH24:MI:SS.FF3 TZHTZM')").fetchone()[
            0
        ]
        cur.execute("execute task ingest_daily_files")
        deadline = time.time() + 600
        states: dict[str, str] = {}
        while time.time() < deadline:
            rows = cur.execute(
                """select name, state from table(information_schema.task_history(
                       scheduled_time_range_start => to_timestamp_ltz(%s, 'YYYY-MM-DD HH24:MI:SS.FF3 TZHTZM'),
                       result_limit => 10))
                   where name in ('INGEST_DAILY_FILES', 'MERGE_DAILY_POSTINGS')""",
                (started,),
            ).fetchall()
            states = dict(rows)
            if states.get("MERGE_DAILY_POSTINGS") in ("SUCCEEDED", "SKIPPED") or "FAILED" in states.values():
                break
            time.sleep(10)
        print("task states:", states)
    finally:  # never leave the task resumed, even if the run fails
        cur.execute("alter task merge_daily_postings suspend")
    total = cur.execute('select count(*) from LEDGERWATCH.RAW."TRANS"').fetchone()[0]
    landed = cur.execute("select count(*) from trans_landing").fetchone()[0]
    print(f"landing table: {landed:,} postings; RAW.TRANS: {total:,}")
    assert states.get("INGEST_DAILY_FILES") == "SUCCEEDED", states
    assert states.get("MERGE_DAILY_POSTINGS") == "SUCCEEDED", states
    assert landed == total - before, f"{landed} landed but RAW.TRANS grew by {total - before}"
    assert total == expected_rows("trans"), f"RAW.TRANS has {total}, the file has {expected_rows('trans')}"
    con.close()


if __name__ == "__main__":
    main()
