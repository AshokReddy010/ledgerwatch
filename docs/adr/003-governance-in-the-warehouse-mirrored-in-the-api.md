# 003: Masking and row access live in the warehouse; the API mirrors them

**Context.** Analysts should see every region with personal data masked, regional analysts only their region, and
compliance officers everything, with each unmasked view recorded. Enforcing this only in an application means any
other tool connected to the warehouse bypasses it.

**Decision.** Define the rules once in Snowflake as masking policies (birth date, gender, account number) and a row
access policy on region ([`snowflake/10_governance.sql`](../../snowflake/10_governance.sql)). The console serves
a DuckDB copy, which has no policies, so the API applies the same rules through one `Scope` object that every
query goes through ([`app/governance.py`](../../app/governance.py)); a compliance view of unmasked data writes an
access event.

**Consequences.** The rules exist in two places and must not drift. That cost is accepted because each copy is
tested against the same expectations.

**How it is checked.** [`scripts/check_governance.py`](../../scripts/check_governance.py) queries Snowflake as each
role on every run; [`app/tests/test_governance.py`](../../app/tests/test_governance.py) asserts the same outcomes
through the API, including a 404 for a regional analyst asking for an account outside their region.
