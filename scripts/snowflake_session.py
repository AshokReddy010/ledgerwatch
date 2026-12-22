"""Open a Snowflake connection as the LedgerWatch service user, with workload identity federation.

In GitHub Actions the job asks GitHub for an OIDC token (audience snowflakecomputing.com) and Snowflake accepts it
for LEDGERWATCH_SVC because the token's subject is this repository's "snowflake" environment. There is no password
or key anywhere. Reads SNOWFLAKE_ACCOUNT and SNOWFLAKE_OIDC_TOKEN; scripts/oidc_token.sh fetches the token.
"""

from __future__ import annotations

import os


def connect(role: str = "LEDGERWATCH_TRANSFORMER", **kwargs):
    import snowflake.connector  # noqa: PLC0415

    token = os.environ.get("SNOWFLAKE_OIDC_TOKEN")
    if not token:
        raise RuntimeError("SNOWFLAKE_OIDC_TOKEN is not set: run inside the GitHub Actions snowflake environment.")
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ.get("SNOWFLAKE_USER", "LEDGERWATCH_SVC"),
        authenticator="WORKLOAD_IDENTITY",
        workload_identity_provider="OIDC",
        token=token,
        role=role,
        warehouse="LEDGERWATCH_WH",
        database="LEDGERWATCH",
        session_parameters={"QUERY_TAG": "ledgerwatch"},
        **kwargs,
    )
