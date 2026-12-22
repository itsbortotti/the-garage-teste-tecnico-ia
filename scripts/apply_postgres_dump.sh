#!/usr/bin/env bash
# Aplica o dump oficial em um PostgreSQL já em execução.
# Exemplo:
#   PGPASSWORD=sales ./scripts/apply_postgres_dump.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${PGHOST:-localhost}"
PORT="${PGPORT:-5432}"
USER="${PGUSER:-sales}"
DB="${PGDATABASE:-sales}"

psql -h "$HOST" -p "$PORT" -U "$USER" -d "$DB" -f "$ROOT/db/script_dump_banco.sql"
echo "Dump aplicado em ${USER}@${HOST}:${PORT}/${DB}"
