#!/usr/bin/env bash
# One-time hardening of the `acp` realm, after the first start. Idempotent: safe to re-run.
#   docker compose -f deploy/compose.yaml --env-file deploy/.env exec idp \
#     bash /opt/keycloak/data/import/configure-realm.sh
# - Login with a password always asks for an authenticator app code (TOTP); people without one
#   enroll it on their first login. This lives in the realm's own browser flow ("acp browser"),
#   not in a default required action, so people who arrive through a company login (SAML,
#   ADR-0023) are not asked to enroll a second, useless authenticator in Keycloak.
# - The login steps report `pwd` and `otp` in the `amr` claim. Without this the API does not
#   recognize MFA and blocks MFA-required organizations, the Owner and consultants.
# - The ID token carries `idp` when a company login brokered the session.
set -euo pipefail
kc=/opt/keycloak/bin/kcadm.sh
export HOME=/tmp
realm=${ACP_REALM:-acp}
flow="acp browser"
forms="acp browser forms"
$kc config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null

executions() { # flow -> "id,providerId,requirement,authenticationConfig,displayName" lines
  $kc get "authentication/flows/${1// /%20}/executions" -r "$realm" \
    --fields id,providerId,requirement,authenticationConfig,displayName --format csv --noquotes
}
add_execution() { # flow provider requirement
  local id
  id=$($kc create "authentication/flows/${1// /%20}/executions/execution" -r "$realm" \
    -s "provider=$2" -i)
  $kc update "authentication/flows/${1// /%20}/executions" -r "$realm" \
    -b "{\"id\":\"$id\",\"requirement\":\"$3\"}"
}

if ! $kc get authentication/flows -r "$realm" --fields alias --format csv --noquotes |
     grep -qx "$flow"; then
  $kc create authentication/flows -r "$realm" -s "alias=$flow" -s providerId=basic-flow \
    -s topLevel=true -s builtIn=false -s "description=Password + TOTP; company login by hint" \
    >/dev/null
  add_execution "$flow" auth-cookie ALTERNATIVE
  # Honors kc_idp_hint: "company login" goes straight to the customer's IdP.
  add_execution "$flow" identity-provider-redirector ALTERNATIVE
  sub=$($kc create "authentication/flows/${flow// /%20}/executions/flow" -r "$realm" \
    -s "alias=$forms" -s type=basic-flow -s provider=registration-page-form -i)
  sub_exec=$(executions "$flow" | while IFS=, read -r id p r c n; do
    [[ "$n" == "$forms" ]] && echo "$id"; done)
  $kc update "authentication/flows/${flow// /%20}/executions" -r "$realm" \
    -b "{\"id\":\"$sub_exec\",\"requirement\":\"ALTERNATIVE\"}"
  add_execution "$forms" auth-username-password-form REQUIRED
  add_execution "$forms" auth-otp-form REQUIRED
  echo "flow $flow: created (${sub:0:8})"
else
  echo "flow $flow: already exists"
fi
$kc update "realms/$realm" -s "browserFlow=$flow"
# Enrollment now comes from the required OTP step, only for password logins.
$kc update "authentication/required-actions/CONFIGURE_TOTP" -r "$realm" \
  -s enabled=true -s defaultAction=false
echo "browser flow: $flow (password + TOTP)"

# Add an "authentication reference" where none is configured (amr claim).
executions "$forms" | while IFS=, read -r id provider requirement config name; do
  case "$provider" in
    auth-username-password-form) ref=pwd ;;
    auth-otp-form) ref=otp ;;
    *) continue ;;
  esac
  if [[ -n "$config" ]]; then
    echo "$provider: already configured"
    continue
  fi
  $kc create "authentication/executions/$id/config" -r "$realm" \
    -s "alias=amr-$ref-acp" -s "config.\"default.reference.value\"=$ref" \
    -s 'config."default.reference.maxAge"=0' >/dev/null
  echo "$provider: amr=$ref"
done

# Company login (ADR-0023): the ID token says which identity provider brokered the login.
# New realms get this mapper from acp-realm.json; this adds it to realms imported before.
client=$($kc get clients -r "$realm" -q clientId=acp-api --fields id --format csv --noquotes)
if $kc get "clients/$client/protocol-mappers/models" -r "$realm" --fields name --format csv \
   --noquotes | grep -qx idp; then
  echo "mapper idp: already configured"
else
  $kc create "clients/$client/protocol-mappers/models" -r "$realm" \
    -s name=idp -s protocol=openid-connect -s protocolMapper=oidc-usersessionmodel-note-mapper \
    -s 'config."user.session.note"=identity_provider' -s 'config."claim.name"=idp' \
    -s 'config."jsonType.label"=String' -s 'config."id.token.claim"=true' \
    -s 'config."access.token.claim"=false' -s 'config."userinfo.token.claim"=false' >/dev/null
  echo "mapper idp: added"
fi
echo "realm $realm configured"
