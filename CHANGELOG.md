# Changelog

## 1.1.0 (28 December 2026)

- Slim CI: pull requests build only the dbt models they change and their dependants (`state:modified+`), against
  main's manifest and a copy of main's warehouse, which every main build now keeps for 30 days. On a one-model change
  it builds 4 of 88 nodes (the model and its 3 tests) in under a second.
- Dependabot raises version ranges only when a release falls outside them, and holds TypeScript 6 and 7 until the web
  app is migrated.
- FastAPI 0.168.4 and Vite 8.4.6.

## 1.0.0 (23 December 2026)

First complete release.

**Data platform**
- The PKDD'99 bank's original files loaded raw; one dbt project that builds on Snowflake and on DuckDB, with a
  parity check between the two.
- Ledger reconciliation day by day for every account, standing-order execution, loan repayment behaviour.
- Four transaction-monitoring scenarios with thresholds tuned on a grid; 319 alerts.
- A logistic credit scorecard as a dbt Python model (Snowpark on Snowflake), validated for ranking, calibration
  and adverse impact.
- Masking and row-level security in Snowflake, checked as each role on every run; keyless CI access through
  GitHub OIDC and workload identity federation.
- December 1998 delivered as a daily change feed through a stream and tasks.

**Operations console**
- FastAPI and React: alert queue with case management, account and ledger views, reconciliation and credit desks,
  audit trail.
- Four-eyes decisions on escalated cases and optimistic locking, with a test that races two officers.
- Case database on PostgreSQL with Alembic migrations; read-only DuckDB serving database built by CI.
- Live on Render; deploys only after every check passes.

**Engineering**
- 38 API tests on SQLite and PostgreSQL with a 90% coverage floor, 27 browser tests with accessibility checks,
  the Docker image built and run in CI.
- Dependency audits, CodeQL and Dependabot; a security policy.
- Six architecture decision records; a load test with measured latency and throughput.
- The serving database is published by uploading under a staged name and swapping, so the URL the image build
  downloads is never missing.
