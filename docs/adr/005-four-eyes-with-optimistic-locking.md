# 005: Four-eyes escalation, with optimistic locking instead of row locks

**Context.** Reporting a customer to the authorities is a serious decision: one person must not be able to escalate
and then decide their own escalation. Two officers may also act on the same case at the same moment.

**Decision.** A case moves open → in review → closed or escalated → reported or closed, and reopen is
compliance-only ([`app/ops/cases.py`](../../app/ops/cases.py)). The officer who escalated a case cannot decide it.
Each case carries a version number (SQLAlchemy `version_id_col`); a client sends the version it saw, and a write
against a newer version is refused with a conflict instead of overwriting.

**Consequences.** No locks are held while a person reads a case, so nothing waits on someone who walks away; the
cost is that the slower of two simultaneous actions gets an error and must reload.

**How it is checked.** [`app/tests/test_cases.py`](../../app/tests/test_cases.py) covers every allowed and refused
transition, and races two decisions on one case to prove exactly one wins.
