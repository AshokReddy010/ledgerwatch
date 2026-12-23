# 002: CI signs in to Snowflake by workload identity federation, with no stored key

**Context.** The Snowflake workflow deploys objects, loads data and runs dbt, so it needs a powerful service user.
A stored password or private key in repository secrets can leak, has to be rotated, and works from anywhere.

**Decision.** The workflow requests a short-lived OIDC token from GitHub (`id-token: write`), and Snowflake's
workload identity federation accepts it for a service user whose subject is bound to this repository's
`snowflake` environment ([`.github/workflows/snowflake.yml`](../../.github/workflows/snowflake.yml),
[`scripts/oidc_token.sh`](../../scripts/oidc_token.sh)). The subject uses GitHub's immutable owner and repository
IDs, so renaming the account or repository cannot hand the identity to someone else.

**Consequences.** Nothing to rotate and nothing to leak; only jobs in this repository's protected environment can
sign in. Setting it up took more care than pasting a key: the subject format had to match exactly.

**How it is checked.** Every Snowflake run signs in this way; there is no fallback credential to use instead.
