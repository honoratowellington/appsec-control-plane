#!/usr/bin/env bash
# Local rehearsal of the production stack, without DNS or Let's Encrypt.
# Uses fake names (*.acp.test), Caddy's internal CA and throwaway secrets in deploy/test/.env.
# Usage (repository root, ports 80/443/8081 free): deploy/test/smoke.sh [down]
set -euo pipefail
cd "$(dirname "$0")/../.."
DC="docker compose -f deploy/compose.yaml -f deploy/test/compose.test.yaml --env-file deploy/test/.env"
if [[ "${1:-}" == "down" ]]; then $DC down -v; rm -f deploy/test/.env; exit 0; fi
if [[ ! -f deploy/test/.env ]]; then
  rnd() { od -An -N16 -tx1 /dev/urandom | tr -d ' \n'; }
  {
    echo "ACP_DOMAIN=sast.acp.test"
    echo "ACP_AUTH_DOMAIN=auth.sast.acp.test"
    echo "ACP_ACME_EMAIL=test@example.invalid"
    for v in PG_SUPERUSER MIGRATOR_DB APP_DB KEYCLOAK_DB KEYCLOAK_ADMIN; do echo "ACP_${v}_PASSWORD=$(rnd)"; done
    echo "ACP_OIDC_CLIENT_SECRET=$(rnd)"
  } > deploy/test/.env
fi
$DC up -d --build
$DC exec -T idp true 2>/dev/null || true
r="--resolve sast.acp.test:443:127.0.0.1 --resolve auth.sast.acp.test:443:127.0.0.1"
for i in $(seq 1 60); do
  # shellcheck disable=SC2086
  curl -sk $r -o /dev/null -w '%{http_code}' https://auth.sast.acp.test/realms/acp/.well-known/openid-configuration | grep -q 200 && break
  sleep 3
done
$DC exec -T idp bash /opt/keycloak/data/import/configure-realm.sh
fail=0
check() {
  # shellcheck disable=SC2086
  got=$(curl -sk $r -o /dev/null -w '%{http_code}' "$2")
  if [[ "$got" == "$1" ]]; then echo "ok   $got $2"; else echo "FAIL $got (want $1) $2"; fail=1; fi
}
check 200 https://sast.acp.test/
check 200 https://sast.acp.test/systems
check 200 https://sast.acp.test/api/health
check 404 https://sast.acp.test/api/docs
check 303 "https://sast.acp.test/api/auth/login?next=/"
check 200 https://auth.sast.acp.test/realms/acp/.well-known/openid-configuration
check 404 https://auth.sast.acp.test/admin/
check 404 https://auth.sast.acp.test/realms/master/protocol/openid-connect/token
check 200 http://127.0.0.1:8081/admin/master/console/
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'
exit $fail
