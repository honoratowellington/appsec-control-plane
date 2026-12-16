#!/usr/bin/env bash
# Backup of the local compose database (SEC-05): custom-format dump + manifest + SHA-256.
# Usage: ACP_PG_SUPERUSER_PASSWORD=... ops/backup.sh [output-dir]
# The dump holds every tenant's data: keep it encrypted and out of the repository.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ACP_PG_SUPERUSER_PASSWORD:?set ACP_PG_SUPERUSER_PASSWORD (same value as in .env)}"
export PGPASSWORD="$ACP_PG_SUPERUSER_PASSWORD"
DC=${ACP_COMPOSE:-docker compose}
OUT=${1:-backups}
mkdir -p "$OUT"
ts=$(date -u +%Y%m%dT%H%M%SZ)
name="acp-$ts"

$DC exec -T db pg_dump -U postgres -d acp -Fc -Z 6 -f "/tmp/$name.dump"
$DC cp "db:/tmp/$name.dump" "$OUT/$name.dump"
$DC exec -T db rm -f "/tmp/$name.dump"
$DC run --rm --no-deps -T -e PGPASSWORD migrate \
  python -m acp.dbcheck manifest --url "postgresql+psycopg://postgres@db:5432/acp" \
  > "$OUT/$name.manifest.json"
(cd "$OUT" && sha256sum "$name.dump" "$name.manifest.json" > "$name.sha256")
echo "backup: $OUT/$name.dump"
