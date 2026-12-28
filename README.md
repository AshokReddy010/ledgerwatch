# LedgerWatch

[![CI](https://github.com/AshokReddy010/ledgerwatch/actions/workflows/ci.yml/badge.svg)](https://github.com/AshokReddy010/ledgerwatch/actions/workflows/ci.yml)
[![Snowflake](https://github.com/AshokReddy010/ledgerwatch/actions/workflows/snowflake.yml/badge.svg)](https://github.com/AshokReddy010/ledgerwatch/actions/workflows/snowflake.yml)

Ledger reconciliation, transaction monitoring and credit risk for a real retail bank: a **Snowflake** and **dbt**
data platform with masking and row-level security enforced in the warehouse, and an **operations console**
(FastAPI and React) where analysts work alerts as cases and compliance officers decide them.

The data is the bank's own: **1,056,320 postings** on 4,500 accounts of a Czech bank from January 1993 to
December 1998, with the balance after every posting, 6,471 standing orders, 892 cards and 682 loans with how each
turned out. It is the PKDD'99 "Berka" dataset, used here in its original files
([description](docs/berka_data_description.pdf)) rather than a cleaned copy, because the original's rounding is
exactly what a reconciliation has to find.

## What it found

- **The ledger reconciles to the crown on 217,691 account-days.** No gap anywhere exceeds 2.80 CZK, and 44,310 of the
  46,522 days the gap moved were interest days: the bank rounded each interest posting to 0.1 CZK but kept the
  balance unrounded.
- **Monitoring at a volume analysts can work.** Four scenarios raise 319 alerts, with thresholds tuned on a grid
  rather than guessed: raising the pass-through minimum from 30,000 to 50,000 CZK cut that scenario from 5,040
  alerts to 156. Cash deposits in this bank stop at 49,999 CZK, so the structuring rule looks just under that line.
- **The credit scorecard ranks well and treats groups alike.** AUC 0.88 in repeated cross-validation and 0.93 on
  1997–98 loans it never saw; gender and age are not inputs, and adverse impact ratios are 0.97 and 0.92.
- **Each role sees only what it may.** Masking and row-level security live in Snowflake and are checked as each
  role on every run; the console enforces the same rules and records every unmasked view.

## The console

**▶ [Live console](https://ledgerwatch-6ru8.onrender.com)** · [API docs](https://ledgerwatch-6ru8.onrender.com/api/docs) ·
[Design and runbook](docs/console.md)

> Free hosting: after 15 minutes without visitors the first page takes about a minute to wake. Sign in as any of
> the four people; each sees a different slice of the bank.

![A 35-second walkthrough: sign in as the analyst, claim and escalate a structuring alert, the reconciliation desk, one account reconciled day by day, and a defaulted loan's score explained input by input](docs/images/console-walkthrough.gif)

The console is where the bank's people work: an alert queue with case management, an account view with the
ledger reconciled day by day, a reconciliation desk, and a credit desk that explains every score input by input
and scores new applications. Each person sees only what their role allows, enforced by the server with the same
rules as the Snowflake policies. Every decision lands in an append-only audit trail. Design, security model and
runbook: [docs/console.md](docs/console.md).

| | |
|---|---|
| ![Alert queue](docs/images/console-queue.jpg) | ![An escalated case](docs/images/console-case.jpg) |
| **Alert queue.** 319 alerts from four scenarios, filtered by case status, scenario and region. | **A case.** Jana escalated it; she cannot decide it, and neither can the officer who escalated, so a second compliance officer sees the report options. |
| ![Reconciliation](docs/images/console-reconciliation.jpg) | ![A loan explained](docs/images/console-loan.jpg) |
| **Reconciliation.** What moved the gap between the bank's recorded balances and its postings, and the accounts to investigate. | **Credit.** Points gained or lost per input against a typical applicant, and the main reasons. |
| ![Audit trail, dark theme](docs/images/console-audit-dark.jpg) | ![Regional analyst on a phone](docs/images/console-phone.jpg) |
| **Audit trail** (compliance only): every decision and every view of unmasked personal data. | **On a phone,** as the south Moravia analyst: only his region exists for him. |

- **Case workflow:** claim, close or escalate with a written reason. Four eyes on escalations: the officer who
  decides is never the one who escalated. Optimistic locking means two people acting at once cannot overwrite each
  other, and a test races them to prove it.
- **Backend:** FastAPI with typed request and response models, OpenAPI docs, PostgreSQL for cases via SQLAlchemy
  and Alembic migrations, a read-only DuckDB copy of the marts for the data, JSON logs with request IDs, readiness
  checks, a CSP and HttpOnly SameSite cookies, rate limiting.
- **Frontend:** React and TypeScript with a client generated from the API's OpenAPI schema, hand-drawn SVG charts,
  light and dark themes, keyboard and screen-reader accessible (axe checks every page), works on a phone.
- **Tested end to end:** 38 API tests on SQLite and PostgreSQL (96% of the API's code covered), unit tests, and 27
  browser tests against the real API. CI then builds and runs the Docker image, and the live app deploys only when
  everything passes. A [load test](docs/console.md#performance) measures 12 ms per request and 103 requests/s on
  one worker.
- **Slim CI for dbt:** on every pull request a separate job builds only the models the change touches and
  everything downstream of them (`state:modified+`), on a copy of main's warehouse and against main's manifest.
  Changing one reconciliation mart builds 4 of 88 nodes (the model and its 3 tests) in under a second on GitHub,
  instead of the whole project; the full build still runs alongside it.
- **Security:** dependency audits and CodeQL on every change and weekly, Dependabot updates, and a
  [security policy](SECURITY.md). Decisions and their trade-offs are recorded in [docs/adr](docs/adr/README.md).

## Findings in detail

**The ledger reconciles, and the differences have one cause.** Rebuilding every account's closing balance from
its postings, day by day, matches the bank's recorded balance on 217,691 account-days to the crown. The remaining
days differ by at most 2.80 CZK. Of the 46,522 days on which the gap moved, 44,310 were interest days: the bank
rounded each interest posting to 0.1 CZK but kept the balance unrounded, which adds up to −901.20 CZK across the
bank. Only two movements over 1 CZK have no interest posting behind them.

| Accounts | |
|---|---|
| Reconciled to the crown | 68 |
| Rounding only (gap never over 1 CZK) | 4,364 |
| Needs investigation (gap over 1 CZK on some day) | 68 |

**Standing orders don't always run.** Of 6,471 orders on file, 5,707 executed every month. 128 missed 395 months
between them, 254 stopped while still on file, and 382 never ran at all, including all 341 leasing orders and 35
loan orders on accounts that have no loan.

**Bad loans show up in the postings.** Every loan that went bad (statuses B and D) is behind on its installments
in the ledger, and bad loans took 53 days on average to their first repayment against 14 for good ones
(medians 23 and 14).

**Monitoring at a volume analysts can work.** Four AML-style scenarios, with thresholds tuned on a grid
([`mon_threshold_tuning`](models/marts/monitoring/mon_threshold_tuning.sql)) rather than guessed:

| Scenario | Rule | Alerts | Accounts |
|---|---|---|---|
| Structuring | 3+ cash deposits in 7 days, each 40,000–49,999 CZK | 57 | 54 |
| Pass-through | 90% of an inflow out again within 3 days, 50,000 CZK or more | 156 | 92 |
| Turnover spike | a month's credits 5× the account's trailing average, 150,000 CZK or more | 95 | 93 |
| Dormant reactivation | 30,000 CZK or more after 180 quiet days | 11 | 10 |

Cash deposits in this bank stop at 49,999 CZK, so the structuring rule looks just under that line. Raising the
pass-through minimum from 30,000 to 50,000 CZK cut its alerts from 5,040 to 156.

**A credit score that ranks and is calibrated.** A logistic scorecard on six months of pre-loan account behaviour
scores **AUC 0.88** in repeated cross-validation and 0.93 on 1997–98 loans it never saw. Out-of-fold
probabilities track observed default rates in every fifth of the book (riskiest fifth: 38.6% predicted, 38.0%
observed), and a third of band D loans defaulted against under 1% in bands A and B. Gender and age are not
inputs, and the score passes the four-fifths test for both (adverse impact ratios 0.97 and 0.92). The full validation is in [docs/credit_model.md](docs/credit_model.md).

## How it's built

```mermaid
flowchart TB
    files["Bank files<br/>8 tables, .asc"] -->|PUT + COPY| raw["RAW<br/>to 30 Nov 1998"]
    daily["31 daily files<br/>December 1998"] -->|task: COPY| landing["OPS.trans_landing"]
    landing -->|stream| merge["task: MERGE<br/>dedup on trans_id"]
    merge --> raw
    raw --> stg["staging<br/>decode Czech codes"]
    stg --> core["core<br/>dims, incremental facts"]
    stg --> rec["reconciliation"]
    core --> mon["monitoring"]
    core --> credit["credit<br/>Snowpark Python model"]
    core -. masking + row access policies .-> users["analyst · regional analyst · compliance"]
```

- **Snowflake**: RAW is loaded with `PUT`/`COPY`. December 1998 arrives as one file per day: a task copies new
  files into a landing table, a stream picks up the new rows, and a child task merges them into `RAW.TRANS`
  ([`20_change_feed.sql`](snowflake/20_change_feed.sql)). Every CI run rebuilds RAW from the files and then runs
  the feed, so each green run shows 1,032,767 postings bulk-loaded and 23,553 delivered by the tasks.
- **dbt** (22 models, 66 tests): staging decodes the Czech codes and the birth number, which adds 50 to the month
  for women. `fct_transactions` is incremental (`merge` on Snowflake). The credit model is a
  [dbt Python model](models/marts/credit/credit_loan_scores.py) that runs as Snowpark inside Snowflake.
- **One project, two engines**: the same dbt project builds on DuckDB (local and CI) and on Snowflake, through
  dispatch macros in [`portable.sql`](macros/portable.sql). CI builds both and
  [`parity_check.py`](scripts/parity_check.py) confirms ten business results agree between them.
- **Cost control**: an extra-small warehouse with 60-second auto-suspend under a resource monitor capped at 40
  credits a month. The tasks stay suspended and run on demand from CI.

## Governance in the warehouse

The Snowflake account is a trial; the [last full Snowflake run](https://github.com/AshokReddy010/ledgerwatch/actions/runs/51379991316)
(23 December 2026) deployed, loaded, built and checked every policy as each role. After the trial the same dbt
project keeps building and testing on DuckDB in CI.

Access is enforced by Snowflake policies, not by what a dashboard happens to show:
[`00_bootstrap.sql`](snowflake/00_bootstrap.sql) sets up the roles and
[`10_governance.sql`](snowflake/10_governance.sql) the policies.

| Role | Birth date | Gender | Partner account | Regions |
|---|---|---|---|---|
| `LEDGERWATCH_ANALYST` | year only (1 January) | hidden | `*****` + last 3 digits | all 8 |
| `LEDGERWATCH_ANALYST_SOUTH_MORAVIA` | year only | hidden | masked | south Moravia only |
| `LEDGERWATCH_COMPLIANCE` | full | shown | full | all 8 |

dbt post-hooks attach the masking policies, the `PII` tag and a row access policy driven by an entitlements table.
After every build, [`check_governance.py`](scripts/check_governance.py) signs in as each role and fails the run if
the role sees more than it should. From the latest run:

```
PASS analyst: all 5,369 birth dates masked to 1 January (5,369)
PASS analyst: gender hidden (0 visible)
PASS analyst: 295,389 of 295,389 partner accounts masked
PASS regional analyst: accounts limited to ['south Moravia']
PASS regional analyst: alerts limited to ['south Moravia']
PASS compliance: real birth dates (17 on 1 January) and gender
PASS compliance: alerts in all 8 regions
```

**No stored credentials.** GitHub Actions signs in to Snowflake with workload identity federation: the job
requests a short-lived OIDC token from GitHub, and Snowflake accepts it for the service user `LEDGERWATCH_SVC`
only when the token's subject is this repository's `snowflake` environment, named by its immutable owner and
repository IDs. There is no password, key or secret in the repository or in GitHub. The service user also has
secondary roles turned off, so a session can never combine compliance access with an analyst's.

## Run it

The console, after the data build below: see [docs/console.md](docs/console.md#run-it-locally).

The data platform, locally on DuckDB:

```bash
pip install -r requirements-dev.txt
dbt deps --profiles-dir .
python scripts/load_raw.py              # lands the 8 files in ledgerwatch.duckdb and checks row counts
dbt build --profiles-dir .              # 22 models, 66 tests
python scripts/credit_report.py         # rewrites docs/credit_model.md and its figures
```

On Snowflake, run once as `ACCOUNTADMIN`: `snowflake/00_bootstrap.sql`, then the
[Snowflake workflow](.github/workflows/snowflake.yml) does the rest (governance objects, load, change feed,
`dbt build --target snowflake`, governance and parity checks).

## Repository

| Path | |
|---|---|
| `data/raw/` | the bank's original files, gzipped |
| `scripts/` | loaders, the change-feed runner, governance and parity checks, the credit report |
| `snowflake/` | account setup, policies, change-feed objects |
| `models/` | staging, intermediate, and marts for core, reconciliation, monitoring and credit |
| `macros/` | engine-portable SQL and the governance hooks |
| `tests/` | singular tests: published loan counts, ledger drift limit, no look-ahead in credit features, alert volumes |
| `app/` | the console's API: roles and masking, case workflow, migrations, tests |
| `web/` | the console's web app, its unit and browser tests |
| `docs/` | data description, credit model validation, the console's design, performance and runbook, decision records |
