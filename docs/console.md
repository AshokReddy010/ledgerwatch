# The operations console

Live: [ledgerwatch-6ru8.onrender.com](https://ledgerwatch-6ru8.onrender.com) ·
API: [/api/docs](https://ledgerwatch-6ru8.onrender.com/api/docs)

The console is where the bank's people use what the data project produces. Transaction-monitoring analysts work
the alert queue, compliance officers decide escalations and file reports, and anyone can open an account, see
its ledger reconciled day by day, or ask why a loan scored as it did.

![The case view: an escalated structuring alert waiting for a second compliance officer](images/console-case.jpg)

## Architecture

```mermaid
flowchart LR
    subgraph ci["CI, on every change"]
      raw["Bank files"] --> dbt["dbt build<br/>89 models and tests"] --> export["build_serving.py<br/>marts + credit model,<br/>checked against dbt"]
    end
    export -->|release asset| image["Docker image"]
    subgraph render["Render (free plan)"]
      image --> api["FastAPI<br/>roles, masking,<br/>case rules"]
      api --> serving[("Serving DuckDB<br/>read-only")]
      api --> ops[("PostgreSQL<br/>cases, audit")]
      api --> spa["React app"]
    end
```

Two databases, because the data has two lives:

| | Serving database | Operational database |
|---|---|---|
| Holds | the marts: accounts, postings, the ledger by day, alerts, loans, the credit model | case decisions, their history, views of personal data |
| Written by | CI only, from a passing dbt build | the console, as people work |
| Engine | DuckDB file, opened read-only | PostgreSQL in production (SQLite locally) |
| Schema | the dbt project | Alembic migrations in `app/migrations` |
| On a new release | replaced whole | migrated, never rebuilt |

The serving database is a copy of the marts, not a live connection to Snowflake. The console answers in tens of
milliseconds and keeps working after the Snowflake trial ends, and every number it shows comes from a build whose
tests passed. The cost is that it shows the last build, not the live warehouse. For a ledger that ends in 1998
that costs nothing; a live deployment would refresh the copy on the warehouse's schedule.

## Who can see and do what

The console enforces the same rules as the Snowflake policies ([`10_governance.sql`](../snowflake/10_governance.sql))
in its own code ([`app/governance.py`](../app/governance.py)), because it serves from its own copy of the data.
Rules hidden only in the front end would be no rules at all, so every query goes through a `Scope` that filters
rows by region and masks columns by role.

| | Analyst | Regional analyst | Compliance officer |
|---|---|---|---|
| Regions | all 8 | south Moravia | all 8 |
| Birth date | year only | year only | full, and the view is logged |
| Gender | hidden | hidden | shown |
| Counterparty account | last three digits | last three digits | full |
| Claim, close, escalate alerts | yes | in his region | yes |
| Decide an escalation | no | no | yes, unless they escalated it |
| Audit trail | no | no | yes |

An alert or account outside your regions returns 404, not 403, so its existence is not revealed.

Sign-in here is a choice of demo persona, because a public demo cannot hand out real identities. A bank would put
its identity provider in front (OIDC or SAML) and map its groups to these three roles. Nothing below `auth.py`
would change.

## The case workflow

```mermaid
stateDiagram-v2
    [*] --> open
    open --> in_review: claim
    in_review --> open: release
    in_review --> closed: close (reason)
    in_review --> escalated: escalate (reason)
    escalated --> reported: report (reason, second officer)
    escalated --> closed: decline (reason, second officer)
    closed --> open: reopen (compliance, reason)
    reported --> open: reopen (compliance, reason)
```

The rules live in one module, [`app/ops/cases.py`](../app/ops/cases.py), apart from HTTP:

- Only the analyst who claimed a case can close or escalate it.
- Closing, escalating, reporting and reopening each need a written reason of at least 20 characters. The reason
  is the record an auditor or regulator reads later.
- **Four eyes:** an escalated case is decided by a compliance officer other than the person who escalated it.
- **No lost decisions:** every change names the case version it was based on. The database enforces it with an
  optimistic lock (`UPDATE … WHERE version = n`), so if two people act at once, exactly one succeeds and the other
  is told to reload. A test races two claims to prove it.
- History is append-only: the API has no endpoint that edits or deletes an event.

## Security

| Concern | What the console does |
|---|---|
| Sessions | Signed token (HS256, key at least 32 bytes) in an `HttpOnly; Secure; SameSite=Strict` cookie, 8-hour expiry. The browser's scripts never see it. |
| Forged requests | Every change must carry `X-LedgerWatch-Client: console`. A cross-site form cannot set it, and SameSite blocks the cookie anyway. |
| Injection | Every query is parameterised. Sort orders and filters are fixed lists, never strings from the request. |
| Script injection | A Content-Security-Policy allows scripts, fonts and connections only from the console's own origin. Fonts are bundled, nothing loads from a CDN. |
| Clickjacking | `frame-ancestors 'none'` and `X-Frame-Options: DENY`. |
| Abuse | POST requests are rate-limited per client (120 a minute). |
| Input | Every request body is validated against a schema. A loan application with an installment far from amount ÷ term is rejected, not scored. |
| Secrets | `SECRET_KEY` is generated by Render and the database URL is set in Render's dashboard. Neither is in the repository. Production refuses to start without a key. |
| Container | Runs as a non-root user. The serving database is opened read-only. |

## The credit desk

A loan's score is explained input by input: a logistic model's contribution per feature is exact, so the console
shows how many points each input added or cost against a typical applicant, and lists the main reasons, the ones
a lender gives an applicant it declines.

Before it publishes, the export checks that the model parameters it wrote reproduce every probability dbt
computed, to six decimal places, and an API test re-checks it loan by loan. Inputs on a new application are capped
to the range the model was trained on. A linear model extrapolates without limit, and an applicant far outside
anything it learned from would otherwise get an arbitrarily extreme score. The screen says when an input was
capped.

![A loan's score, input by input](images/console-loan.jpg)

## Tests

| Layer | What | Where |
|---|---|---|
| API | 38 tests: sessions and forged tokens, every role's masking and regional limits, the whole case workflow including four-eyes and the race, numbers matching the dbt build, credit explanations reproducing dbt's scores, input validation, security headers, rate limiting, migrations down and up | `app/tests`, on SQLite and on PostgreSQL in CI |
| Front end | formatting, chart scales, the case panel's rules and its handling of a conflict | `web/src/**/*.test.ts(x)` |
| Browser | 27 tests on the production build against the real API: each role, the four-eyes case end to end across three people, two analysts racing for one alert, accessibility (axe, WCAG 2 AA) on every page in light and dark, phone layouts | `web/e2e` |
| Image | the Docker image builds, migrates, starts as a non-root user, and answers | CI `image` job |
| Contract | the committed OpenAPI schema and the generated TypeScript types match the API | CI |
| Coverage | 96% of the API's code is exercised by its tests; CI fails below 90% | CI `data` job |
| Security | `pip-audit` and `npm audit` on every change and weekly, CodeQL for Python and TypeScript | [`security.yml`](../.github/workflows/security.yml) |

## Performance

[`scripts/load_test.py`](../scripts/load_test.py) signs in as an analyst and sends a fixed, seeded mix of the read
endpoints an analyst uses (overview, alert queue, an account and its ledger, the loan book, one loan) from
concurrent clients, and reports latency percentiles per endpoint. Measured on 22 December 2026 against one
Uvicorn worker with cases in PostgreSQL 16, on a 2-vCPU machine that also ran the load generator:

| Load | Requests | Throughput | p50 | p95 | p99 | Errors |
|:--|--:|--:|--:|--:|--:|--:|
| 1 client (service time) | 400 | 72 requests/s | 11.8 ms | 24.1 ms | 26.3 ms | 0 |
| 20 concurrent clients | 2,000 | 103 requests/s | 190.1 ms | 285.4 ms | 324.3 ms | 0 |

A single request takes about 12 ms; under 20 concurrent clients the extra latency is queueing for one worker,
not slower queries. The free Render instance runs one worker on a fraction of a CPU, so it serves a handful of
people comfortably; more traffic needs more workers (`WEB_CONCURRENCY`) on a larger instance, which the
read-only DuckDB file allows without any change.

## Runbook

**Health.** `GET /api/health` answers when the process is up. `GET /api/ready` answers 200 only when both
databases respond, and names the data revision it is serving. Render routes traffic on `/api/ready`.

**Logs.** One JSON line per API request: request ID, method, path, status, milliseconds. Successful health
and readiness probes are not logged, so the platform's checks every few seconds don't bury real traffic. Every response carries
its `X-Request-ID`, and error messages in the app show it, so a user's screenshot leads straight to the log line.

**Deploy.** Merge to main. CI builds the data, runs every test, builds and runs the image, and publishes the
serving database. Render deploys only after all checks pass on the commit (`autoDeployTrigger: checksPass` in
[`render.yaml`](../render.yaml)). Each start runs `alembic upgrade head`.

**Roll back.** Redeploy the previous deploy in Render. Migrations are additive, so the older code runs on the
newer schema. To roll the data back as well, download the previous build's `serving-db` artifact and publish it with
`scripts/swap_release_asset.sh serving-data ledgerwatch_serving.duckdb`, which swaps the asset without a moment
where the download URL is missing, then redeploy.

**A deploy that does not start.** Render deploys only when every check on the commit is green. If an unrelated
check is red (a dependency-update job, say), fix or close it, or use Render's *Manual Deploy → Deploy latest
commit* once CI itself is green.

**Rotate the session key.** Generate a new `SECRET_KEY` value in Render and redeploy. Everyone is signed out.

**The case database.** PostgreSQL on Neon's free plan, reached through `DATABASE_URL` (set in Render, never in
the repository). Neon suspends an idle database and wakes it on the first query, so the first case action after a quiet spell
is a little slower. Back it up with `pg_dump "$DATABASE_URL" -Fc -f cases.dump` and restore with
`pg_restore -d "$DATABASE_URL" --clean cases.dump`.
Alerts, accounts and loans are not in this database: they come from the serving database and are rebuilt by CI.

**Snowflake.** The Snowflake account is a time-limited trial. When it ends, set the repository variable
`SNOWFLAKE_ENABLED` to `false` (Settings → Secrets and variables → Actions → Variables): the Snowflake workflow is
then skipped instead of failing, and everything else, including the console, keeps running on the DuckDB build
of the same dbt project. The last green Snowflake run stays linked from the README as evidence.

**Free-plan limits.** The service sleeps after 15 minutes without traffic, so the first request takes about a
minute. One worker. The rate limiter counts per instance. Without `DATABASE_URL` the console still runs, but case
decisions go to a file that is lost on restart, and it logs a warning saying so.

## Run it locally

```bash
python scripts/load_raw.py && dbt build --profiles-dir . && python scripts/build_serving.py
alembic -c app/alembic.ini upgrade head
uvicorn app.main:app --reload            # API on :8000, docs at /api/docs
cd web && npm ci && npm run dev          # app on :5173, proxying /api
```

Or the production image: `docker build -t ledgerwatch . && docker run -p 8000:8000 -e SECRET_KEY=$(openssl rand -hex 32) -e SECURE_COOKIES=false ledgerwatch`.
