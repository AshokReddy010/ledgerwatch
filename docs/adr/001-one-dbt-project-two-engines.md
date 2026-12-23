# 001: One dbt project builds on both Snowflake and DuckDB

**Context.** The platform runs on Snowflake, which is where the governance and change feed live. But a Snowflake
trial is time-limited and every run costs credits, and contributors (and CI on pull requests) need a full build
without warehouse access.

**Decision.** Keep one dbt project. Where the SQL dialects differ (building a date, truncating to the month), call
a macro that dispatches to an engine-specific implementation ([`macros/portable.sql`](../../macros/portable.sql)).
DuckDB is the default target for local work and pull requests; Snowflake runs on main.

**Consequences.** Every model has to stay inside the shared subset of SQL, or go through a dispatch macro. In return
the full build and every test run on any laptop in minutes, and the project outlives the trial.

**How it is checked.** CI builds both engines, and [`scripts/parity_check.py`](../../scripts/parity_check.py)
confirms that ten business results agree between them.
