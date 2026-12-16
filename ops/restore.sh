#!/usr/bin/env bash
# Restore a backup into a SEPARATE database and verify it (SEC-05). Never touches `acp`.
# Usage: ACP_PG_SUPERUSER_PASSWORD=... ops/restore.sh backups/acp-<ts>.dump
# Target database: $ACP_RESTORE_DB (default acp_restore). It is dropped and recreated.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ACP_PG_SUPERUSER_PASSWORD:?set ACP_PG_SUPERUSER_PASSWORD (same value as in .env)}"
export PGPASSWORD="$ACP_PG_SUPERUSER_PASSWORD"
DC=${ACP_COMPOSE:-docker compose}
dump=${1:?usage: ops/restore.sh backups/acp-<ts>.dump}
dir=$(cd "$(dirname "$dump")" && pwd)
base=$(basename "$dump" .dump)
target=${ACP_RESTORE_DB:-acp_restore}
app_pw=${ACP_APP_DB_PASSWORD:-acp_app_dev}
[[ "$target" =~ ^[a-z_][a-z0-9_]*$ ]] || { echo "invalid target name" >&2; exit 2; }
[[ "$target" != "acp" ]] || { echo "refusing to restore over the live database" >&2; exit 2; }

(cd "$dir" && sha256sum -c "$base.sha256")
$DC cp "$dump" "db:/tmp/$base.dump"
$DC exec -T db psql -U postgres -v ON_ERROR_STOP=1 -q \
  -c "DROP DATABASE IF EXISTS $target WITH (FORCE)" \
  -c "CREATE DATABASE $target OWNER acp_migrator" \
  -c "GRANT CONNECT ON DATABASE $target TO acp_app"
$DC exec -T db pg_restore -U postgres -d "$target" --exit-on-error "/tmp/$base.dump"
$DC exec -T db rm -f "/tmp/$base.dump"
$DC run --rm --no-deps -T -e PGPASSWORD -v "$dir:/backup:ro" migrate \
  python -m acp.dbcheck verify --url "postgresql+psycopg://postgres@db:5432/$target" \
  --manifest "/backup/$base.manifest.json" \
  --app-url "postgresql+psycopg://acp_app:$app_pw@db:5432/$target"
