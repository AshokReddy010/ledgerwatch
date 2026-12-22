"""Land the bank's original files in the raw schema, unchanged, on DuckDB or Snowflake.

    python scripts/load_raw.py                      # DuckDB: ledgerwatch.duckdb
    python scripts/load_raw.py --target snowflake   # Snowflake: PUT to a stage, then COPY INTO

Every column lands as text, exactly as the bank wrote it (Czech codes, YYMMDD dates, birth numbers). Typing and
decoding happen in the dbt staging models, so a bad value fails a test there instead of a load here. Each row keeps
the file it came from and when it was loaded.
"""

from __future__ import annotations

import argparse
import gzip
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# table -> column names in the file's header, in order
TABLES = {
    "account": ["account_id", "district_id", "frequency", "date"],
    "card": ["card_id", "disp_id", "type", "issued"],
    "client": ["client_id", "birth_number", "district_id"],
    "disp": ["disp_id", "client_id", "account_id", "type"],
    "district": [f"a{i}" for i in range(1, 17)],
    "loan": ["loan_id", "account_id", "date", "amount", "duration", "payments", "status"],
    "order": ["order_id", "account_id", "bank_to", "account_to", "amount", "k_symbol"],
    "trans": [
        "trans_id",
        "account_id",
        "date",
        "type",
        "operation",
        "amount",
        "balance",
        "k_symbol",
        "bank",
        "account",
    ],
}


def expected_rows(table: str) -> int:
    with gzip.open(RAW / f"{table}.asc.gz", "rt", encoding="latin-1") as fh:
        return sum(1 for _ in fh) - 1


def load_duckdb(path: Path) -> None:
    import duckdb

    con = duckdb.connect(str(path))
    con.sql("create schema if not exists raw")
    for table, columns in TABLES.items():
        file = RAW / f"{table}.asc.gz"
        cols = ", ".join(f"'{c}': 'VARCHAR'" for c in columns)
        con.sql(f"""
            create or replace table raw.{table} as
            select *, '{file.name}' as _source_file, current_timestamp as _loaded_at
            from read_csv('{file.as_posix()}', delim = ';', header = true, quote = '"', columns = {{{cols}}},
                          encoding = 'latin-1')
        """)
        rows = con.sql(f"select count(*) from raw.{table}").fetchall()[0][0]
        assert rows == expected_rows(table), f"{table}: loaded {rows}, file has {expected_rows(table)}"
        print(f"raw.{table:<9} {rows:>9,} rows")
    con.close()


FEED_FROM = "981201"  # postings from 1 December 1998 arrive through the daily change feed on Snowflake
HISTORY_ROWS = 1_032_767  # postings dated before FEED_FROM; the 31 daily files hold the other 23,553


def _split_transactions(work: Path) -> tuple[Path, list[Path]]:
    """History file (to 30 November 1998) plus one file per posting day in December 1998."""
    work.mkdir(parents=True, exist_ok=True)
    history = work / "trans_history.asc.gz"
    daily: dict[str, list[str]] = {}
    with (
        gzip.open(RAW / "trans.asc.gz", "rt", encoding="latin-1") as src,
        gzip.open(history, "wt", encoding="latin-1") as out,
    ):
        header = src.readline()
        out.write(header)
        for line in src:
            day = line.split(";")[2]
            if day >= FEED_FROM:
                daily.setdefault(day, []).append(line)
            else:
                out.write(line)
    files = []
    for day, lines in sorted(daily.items()):
        path = work / f"trans_19{day}.asc.gz"
        with gzip.open(path, "wt", encoding="latin-1") as fh:
            fh.write(header)
            fh.writelines(lines)
        files.append(path)
    return history, files


def load_snowflake() -> None:
    import sys  # noqa: PLC0415

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from snowflake_session import connect  # noqa: PLC0415

    work = ROOT / "target" / "snowflake_files"
    history, daily_files = _split_transactions(work)
    con = connect(role="LEDGERWATCH_LOADER")
    cur = con.cursor()
    cur.execute("use schema LEDGERWATCH.RAW")
    for table, columns in TABLES.items():
        file = history if table == "trans" else RAW / f"{table}.asc.gz"
        col_defs = ", ".join(f'"{c.upper()}" varchar' for c in columns)
        cur.execute(
            f'create table if not exists "{table.upper()}" ({col_defs}, '
            '"_SOURCE_FILE" varchar, "_LOADED_AT" timestamp_ltz)'
        )
        cur.execute(f"put file://{file.as_posix()} @bank_files/{table}/ auto_compress = false overwrite = false")
        selects = ", ".join(f"${i}" for i in range(1, len(columns) + 1))
        # Every run rebuilds RAW from the files: TRUNCATE empties the table and clears its load metadata, so the
        # COPY below loads each file exactly once. RAW.TRANS therefore ends at 30 November 1998 and the change
        # feed has December to deliver on every run.
        cur.execute(f'truncate table "{table.upper()}"')
        cur.execute(f"""
            copy into "{table.upper()}"
            from (select {selects}, metadata$filename, current_timestamp() from @bank_files/{table}/)
            file_format = (format_name = 'BANK_ASC')
            on_error = abort_statement
        """)
        rows = cur.execute(f'select count(*) from "{table.upper()}"').fetchone()[0]
        print(f"RAW.{table.upper():<9} {rows:>9,} rows")
        want = HISTORY_ROWS if table == "trans" else expected_rows(table)
        assert rows == want, f"RAW.{table.upper()} has {rows:,} rows, expected {want:,}"
    for path in daily_files:  # staged only; the change-feed tasks load them
        cur.execute(f"put file://{path.as_posix()} @bank_files/feed/ auto_compress = false overwrite = false")
    print(f"staged {len(daily_files)} daily files for December 1998 in @RAW.BANK_FILES/feed/")
    con.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=["duckdb", "snowflake"], default="duckdb")
    parser.add_argument(
        "--path", type=Path, default=Path(os.environ.get("LEDGERWATCH_DUCKDB", ROOT / "ledgerwatch.duckdb"))
    )
    args = parser.parse_args()
    if args.target == "duckdb":
        load_duckdb(args.path)
    else:
        load_snowflake()
