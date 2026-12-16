#!/usr/bin/env bash
# Replace the live database with a verified restore (recovery step of the incident runbook).
# Usage: ACP_PG_SUPERUSER_PASSWORD=... ops/promote-restore.sh --yes
# Stops the API, keeps the current database as acp_before_<timestamp> (nothing is dropped),
# renames $ACP_RESTORE_DB (default acp_restore) to acp and starts the API again.
# Run ops/restore.sh first: promote only a restore whose verification printed "ok": true.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "${1:-}" == "--yes" ]] || { echo "this replaces the live database; re-run with --yes" >&2; exit 2; }
DC=${ACP_COMPOSE:-docker compose}
src=${ACP_RESTORE_DB:-acp_restore}
[[ "$src" =~ ^[a-z_][a-z0-9_]*$ && "$src" != "acp" ]] || { echo "invalid restore name" >&2; exit 2; }
keep="acp_before_$(date -u +%Y%m%dT%H%M%SZ | tr 'TZ' '_z' | tr '[:upper:]' '[:lower:]')"
$DC stop api
$DC exec -T db psql -U postgres -v ON_ERROR_STOP=1 -q \
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('acp', '$src') AND pid <> pg_backend_pid()" \
  -c "ALTER DATABASE acp RENAME TO $keep" \
  -c "ALTER DATABASE $src RENAME TO acp"
$DC start api
echo "live database replaced; previous copy kept as $keep"
