#!/usr/bin/env bash
# Company login (SAML) for one Enterprise customer, brokered by Keycloak (ADR-0023).
# Run inside the Keycloak container, then tie the alias to the organization with the API CLI:
#   docker compose -f deploy/compose.yaml --env-file deploy/.env exec idp \
#     bash /opt/keycloak/data/import/add-saml-idp.sh <alias> <metadata-url> ["Display name"]
#   ... run --rm --no-deps -T migrate python -m acp.cli sso set --org-id <uuid> \
#     --alias <alias> --domains empresa.com.br --reason "..." [--required] [--idp-mfa]
#
# <alias>: lower case letters, digits and dashes (e.g. acme-saml); it appears in the URLs the
#   customer configures (docs/ops/SSO-SAML.md).
# <metadata-url>: the customer's IdP federation metadata (Entra ID, Okta, Google, ADFS...).
# Attribute names default to Okta/Google style; for Entra ID / ADFS set before running:
#   SAML_EMAIL_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress
#   SAML_FIRST_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/givenname
#   SAML_LAST_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/surname
# Re-running with the same alias updates the provider (new metadata, certificates).
set -euo pipefail
alias=${1:?alias}
metadata=${2:?metadata URL}
display=${3:-Login da empresa}
realm=${ACP_REALM:-acp}
[[ "$alias" =~ ^[a-z0-9][a-z0-9-]{1,62}$ ]] || { echo "invalid alias: $alias" >&2; exit 2; }
[[ "$metadata" =~ ^https:// || "${ACP_ALLOW_HTTP_METADATA:-}" == 1 ]] ||
  { echo "metadata URL must be https" >&2; exit 2; }

kc=/opt/keycloak/bin/kcadm.sh
export HOME=/tmp
$kc config credentials --server http://localhost:8080 --realm master \
  --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null

# Keycloak reads the metadata: SSO URL, entity ID, signing certificates.
config=$($kc create identity-provider/import-config -r "$realm" \
  -s providerId=saml -s "fromUrl=$metadata" -o)

common=(
  -s "displayName=$display" -s enabled=true
  # Only reachable through kc_idp_hint (the app's "company login"): never listed on the form.
  -s hideOnLogin=true
  # The customer's IdP is authoritative for name and e-mail; the API still checks the domain.
  -s trustEmail=true
  -s "firstBrokerLoginFlowAlias=first broker login"
)
if $kc get "identity-provider/instances/$alias" -r "$realm" >/dev/null 2>&1; then
  $kc update "identity-provider/instances/$alias" -r "$realm" "${common[@]}" -s "config=$config"
  echo "identity provider $alias: updated from metadata"
else
  $kc create identity-provider/instances -r "$realm" -s "alias=$alias" -s providerId=saml \
    "${common[@]}" -s "config=$config" >/dev/null
  echo "identity provider $alias: created"
fi
# Hardening on top of the metadata: signed assertions only, POST binding, e-mail as NameID.
$kc update "identity-provider/instances/$alias" -r "$realm" \
  -s config.validateSignature=true -s config.wantAssertionsSigned=true \
  -s config.postBindingResponse=true -s config.postBindingAuthnRequest=true \
  -s config.nameIDPolicyFormat=urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress \
  -s config.principalType=SUBJECT -s config.syncMode=FORCE \
  -s config.allowedClockSkew=30

mapper() { # name attribute user-attribute
  local existing="" id name
  # No awk/jq in the Keycloak image: plain bash.
  while IFS=, read -r id name; do
    [[ "$name" == "$1" ]] && existing=$id
  done < <($kc get "identity-provider/instances/$alias/mappers" -r "$realm" \
    --fields id,name --format csv --noquotes)
  local args=(-s "name=$1" -s "identityProviderAlias=$alias"
    -s identityProviderMapper=saml-user-attribute-idp-mapper
    -s 'config.syncMode=INHERIT' -s "config.\"attribute.name\"=$2"
    -s "config.\"user.attribute\"=$3")
  if [[ -n "$existing" ]]; then
    $kc update "identity-provider/instances/$alias/mappers/$existing" -r "$realm" "${args[@]}"
  else
    $kc create "identity-provider/instances/$alias/mappers" -r "$realm" "${args[@]}" >/dev/null
  fi
  echo "mapper $1: $2 -> $3"
}
mapper email "${SAML_EMAIL_ATTR:-email}" email
mapper firstName "${SAML_FIRST_ATTR:-firstName}" firstName
mapper lastName "${SAML_LAST_ATTR:-lastName}" lastName

base=${KC_HOSTNAME:-https://<auth domain>}
echo
echo "Send to the customer (service provider data for their IdP):"
echo "  Metadata:  ${base%/}/realms/$realm/broker/$alias/endpoint/descriptor"
echo "  Entity ID: ${base%/}/realms/$realm"
echo "  ACS (Reply URL, POST): ${base%/}/realms/$realm/broker/$alias/endpoint"
echo "  NameID: e-mail address; attributes: e-mail, first name, last name"
