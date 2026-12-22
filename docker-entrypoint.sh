#!/bin/sh
# Bring the operational database's schema up to date, then serve. Migrations are idempotent, so every start runs them.
set -eu
if [ -z "${DATABASE_URL:-}" ]; then
  echo '{"level": "WARNING", "msg": "DATABASE_URL not set: case decisions go to a local SQLite file and are lost on restart"}'
  export DATABASE_URL="sqlite:////tmp/ledgerwatch-ops.db"
fi
alembic -c app/alembic.ini upgrade head
# One worker fits a 512 MB free instance; raise WEB_CONCURRENCY on bigger hosts.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}" --workers "${WEB_CONCURRENCY:-1}" --proxy-headers \
  --forwarded-allow-ips='*' --no-access-log
