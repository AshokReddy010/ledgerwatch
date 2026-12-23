# 004: A read-only DuckDB copy serves the data; PostgreSQL holds the cases

**Context.** The console reads millions of rows of analytical data and writes a small number of case decisions.
Querying Snowflake from a free web host would be slow to start, cost credits on every page and need a credential
on the host.

**Decision.** CI builds a DuckDB file of the marts the console needs, sorted by account so lookups need no index,
tests it, and publishes it as a release asset that the Docker image downloads
([`scripts/build_serving.py`](../../scripts/build_serving.py)). The API opens it read-only. Case state and the
audit trail go to PostgreSQL through SQLAlchemy with Alembic migrations
([`app/ops/`](../../app/ops/)); SQLite stands in locally.

**Consequences.** The served data changes only when CI publishes a new build, which is right for a dataset that
ends in 1998 and would need a scheduled publish for live data. Analytical reads never contend with writes.

**How it is checked.** CI runs the API tests on both SQLite and PostgreSQL, round-trips every migration
(`downgrade base`, `upgrade head`, `alembic check`), and the readiness check reports both databases.
[`scripts/load_test.py`](../../scripts/load_test.py) measures the read path under load.
