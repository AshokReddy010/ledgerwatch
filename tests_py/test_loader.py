"""The raw files and the Snowflake change-feed split."""

import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import load_raw  # noqa: E402

PUBLISHED_ROWS = {  # from the PKDD'99 data description
    "account": 4500,
    "card": 892,
    "client": 5369,
    "disp": 5369,
    "district": 77,
    "loan": 682,
    "order": 6471,
    "trans": 1056320,
}


def test_files_hold_the_published_row_counts():
    for table, rows in PUBLISHED_ROWS.items():
        assert load_raw.expected_rows(table) == rows, table


def test_change_feed_split_loses_and_duplicates_nothing(tmp_path):
    history, daily = load_raw._split_transactions(tmp_path)

    def rows(path):
        with gzip.open(path, "rt", encoding="latin-1") as fh:
            return sum(1 for _ in fh) - 1

    assert len(daily) == 31 and daily[0].name == "trans_19981201.asc.gz"
    assert rows(history) + sum(rows(p) for p in daily) == PUBLISHED_ROWS["trans"]
    with gzip.open(history, "rt", encoding="latin-1") as fh:
        next(fh)
        assert max(line.split(";")[2] for line in fh) < load_raw.FEED_FROM
