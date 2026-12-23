# Security

LedgerWatch is a portfolio project built on a public, anonymised dataset (PKDD'99 "Berka"); it holds no real
customer data. The live console's sign-in personas are demonstration accounts.

## Reporting a problem

Please report a vulnerability privately through GitHub's
[security advisory form](https://github.com/AshokReddy010/ledgerwatch/security/advisories/new) rather than in a
public issue. I aim to reply within a week.

## What is in place

- **Warehouse:** masking and row-access policies in Snowflake, checked as each role on every CI run; CI signs in to
  Snowflake through workload identity federation, so no password or key is stored anywhere.
- **API:** sessions in HttpOnly, SameSite=Strict cookies signed with a server-side secret; a custom header on every
  change as CSRF protection; a content security policy and security headers; rate limiting on changes; the same
  role rules as the warehouse, enforced on the server.
- **Supply chain:** `pip-audit` and `npm audit` on every pull request and every week
  ([security.yml](.github/workflows/security.yml)), CodeQL static analysis for Python and TypeScript, and weekly
  Dependabot updates that must pass the full test suite before merging.
- **Secrets:** none in the repository. The session secret and database URL live only in the hosting provider's
  environment settings.
