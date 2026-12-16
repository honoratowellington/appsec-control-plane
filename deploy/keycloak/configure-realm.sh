#!/usr/bin/env bash
# One-time hardening of the `acp` realm, after the first start. Idempotent: safe to re-run.
#   docker compose -f deploy/compose.yaml --env-file deploy/.env exec idp \
#     bash /opt/keycloak/data/import/configure-realm.sh
# - Every new user must enroll an authenticator app (TOTP) on first login.
# - The login steps report `pwd` and `otp` in the `amr` claim. Without this the API does not
#   recognize MFA and blocks MFA-required organizations, the Owner and consultants.
set -euo pipefail
kc=/opt/keycloak/bin/kcadm.sh
export HOME=/tmp
$kc config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null

$kc update authentication/required-actions/CONFIGURE_TOTP -r acp \
  -s enabled=true -s defaultAction=true
echo "required action CONFIGURE_TOTP: default for new users"

# Browser flow executions: add an "authentication reference" where none is configured.
$kc get authentication/flows/browser/executions -r acp \
  --fields id,providerId,authenticationConfig --format csv --noquotes |
while IFS=, read -r id provider config; do
  case "$provider" in
    auth-username-password-form) ref=pwd ;;
    auth-otp-form) ref=otp ;;
    *) continue ;;
  esac
  if [[ -n "$config" ]]; then
    echo "$provider: already configured"
    continue
  fi
  $kc create "authentication/executions/$id/config" -r acp \
    -s "alias=amr-$ref" -s "config.\"default.reference.value\"=$ref" \
    -s 'config."default.reference.maxAge"=0' >/dev/null
  echo "$provider: amr=$ref"
done
echo "realm acp configured"
