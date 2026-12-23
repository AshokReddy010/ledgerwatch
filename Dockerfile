# The LedgerWatch console: the React app, the API, and the read-only serving database built by the dbt project.
#
# Where the serving database comes from (--build-arg DATA=...):
#   release (default)  download the copy CI built and tested, from the `serving-data` release. Used by Render.
#   local              copy serving/ledgerwatch_serving.duckdb from the build context. Used by CI's image test.
#   build              build it here from the bank's raw files: load, dbt build with every test, export.
ARG DATA=release

FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.15-slim AS data-build
WORKDIR /src
ENV PIP_NO_CACHE_DIR=1 DBT_SEND_ANONYMOUS_USAGE_STATS=False PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY . .
RUN dbt deps --profiles-dir . \
 && python scripts/load_raw.py \
 && dbt build --profiles-dir . \
 && python scripts/build_serving.py \
 && mkdir -p /out && mv serving/ledgerwatch_serving.duckdb /out/

FROM python:3.15-slim AS data-local
COPY serving/ledgerwatch_serving.duckdb /out/ledgerwatch_serving.duckdb

FROM python:3.15-slim AS data-release
ARG SERVING_DB_URL=https://github.com/AshokReddy010/ledgerwatch/releases/download/serving-data/ledgerwatch_serving.duckdb
ADD ${SERVING_DB_URL} /out/ledgerwatch_serving.duckdb

FROM data-${DATA} AS data

FROM python:3.15-slim AS runtime
WORKDIR /srv
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    LEDGERWATCH_ENV=production SECURE_COOKIES=true \
    LEDGERWATCH_SERVING_DB=/srv/serving/ledgerwatch_serving.duckdb LEDGERWATCH_STATIC_DIR=/srv/web PORT=8000
COPY requirements-app.txt ./
RUN pip install -r requirements-app.txt && useradd --create-home --uid 1000 app
COPY --chown=app:app app ./app
COPY --from=data --chown=app:app /out/ledgerwatch_serving.duckdb ./serving/ledgerwatch_serving.duckdb
COPY --from=web --chown=app:app /web/dist ./web
COPY --chown=app:app docker-entrypoint.sh ./
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/ready', timeout=2)"
ENTRYPOINT ["./docker-entrypoint.sh"]
