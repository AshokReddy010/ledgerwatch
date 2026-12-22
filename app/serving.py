"""Read-only access to the serving database built by scripts/build_serving.py."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import duckdb


class ServingDB:
    def __init__(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"serving database not found: {path} (run scripts/build_serving.py)")
        self.path = path
        self._con = duckdb.connect(str(path), read_only=True, config={"threads": 2})
        self._local = threading.local()

    def _cursor(self) -> duckdb.DuckDBPyConnection:
        # One cursor per worker thread: DuckDB cursors are not safe to share between threads.
        cursor = getattr(self._local, "cursor", None)
        if cursor is None:
            cursor = self._local.cursor = self._con.cursor()
        return cursor

    def rows(self, sql: str, params: list | tuple = ()) -> list[dict[str, Any]]:
        cur = self._cursor().execute(sql, list(params))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]

    def one(self, sql: str, params: list | tuple = ()) -> dict[str, Any] | None:
        result = self.rows(sql, params)
        return result[0] if result else None

    def scalar(self, sql: str, params: list | tuple = ()) -> Any:
        return self._cursor().execute(sql, list(params)).fetchone()[0]

    def close(self) -> None:
        self._con.close()
