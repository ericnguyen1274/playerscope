#!/usr/bin/env bash
# Loads the schema into a throwaway PostgreSQL cluster, runs the tests, then removes it.
# Needs PostgreSQL 15+ server binaries. Does not touch any existing database.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGBIN="${PGBIN:-/usr/lib/postgresql/16/bin}"
DIR="$(mktemp -d)"
AS=()
if [ "$(id -u)" = 0 ]; then chown postgres "$DIR"; AS=(runuser -u postgres --); fi
cleanup() { "${AS[@]}" "$PGBIN/pg_ctl" -D "$DIR/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$DIR"; }
trap cleanup EXIT
"${AS[@]}" "$PGBIN/initdb" -D "$DIR/data" -U postgres -A trust >/dev/null
"${AS[@]}" "$PGBIN/pg_ctl" -D "$DIR/data" -o "-k $DIR -c listen_addresses=''" -l "$DIR/log" -w start >/dev/null
export TEST_DATABASE_URL="postgresql:///postgres?host=$DIR&user=postgres"
psql "$TEST_DATABASE_URL" -q -c "CREATE DATABASE api"
export TEST_API_DATABASE_URL="postgresql:///api?host=$DIR&user=postgres"
cd "$ROOT/backend"
python3 -c "import os; from app.db.migrate import migrate; migrate(os.environ['TEST_DATABASE_URL'])"
python3 -m pytest -q -p no:cacheprovider tests
