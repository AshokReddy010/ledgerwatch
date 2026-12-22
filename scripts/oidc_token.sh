#!/usr/bin/env bash
# Ask GitHub Actions for a fresh OIDC token for Snowflake and export it for the next steps (masked in logs).
# Needs `permissions: id-token: write` on the job.
set -euo pipefail
token=$(curl -sSf -H "Authorization: bearer ${ACTIONS_ID_TOKEN_REQUEST_TOKEN}" \
  "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=snowflakecomputing.com" | python -c "import json,sys; print(json.load(sys.stdin)['value'])")
echo "::add-mask::${token}"
echo "SNOWFLAKE_OIDC_TOKEN=${token}" >> "${GITHUB_ENV}"
