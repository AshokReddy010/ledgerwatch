# Architecture decision records

Short records of the decisions that shape LedgerWatch: the context, what was chosen, what was given up, and how the
choice is checked. Each one names the file or test that enforces it.

| # | Decision | Status |
|:--|:--|:--|
| [001](001-one-dbt-project-two-engines.md) | One dbt project builds on both Snowflake and DuckDB | Accepted |
| [002](002-keyless-ci-access-to-snowflake.md) | CI signs in to Snowflake by workload identity federation, with no stored key | Accepted |
| [003](003-governance-in-the-warehouse-mirrored-in-the-api.md) | Masking and row access live in the warehouse; the API mirrors them and tests prove they agree | Accepted |
| [004](004-separate-serving-and-case-databases.md) | A read-only DuckDB copy serves the data; PostgreSQL holds the cases | Accepted |
| [005](005-four-eyes-with-optimistic-locking.md) | Four-eyes escalation, with optimistic locking instead of row locks | Accepted |
| [006](006-explainable-credit-scorecard.md) | A logistic scorecard with protected characteristics excluded and checked for leakage | Accepted |
