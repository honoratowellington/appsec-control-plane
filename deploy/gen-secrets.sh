#!/usr/bin/env bash
# Writes deploy/.env from deploy/env.example with fresh random secrets. Refuses to overwrite.
# Usage: deploy/gen-secrets.sh [acme-email]
set -euo pipefail
cd "$(dirname "$0")"
[[ ! -e .env ]] || { echo "deploy/.env already exists; not overwriting" >&2; exit 2; }
umask 077
rnd() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
email=${1:-}
while IFS= read -r line; do
  case "$line" in
    ACP_ACME_EMAIL=) echo "ACP_ACME_EMAIL=$email" ;;
    *_PASSWORD=|ACP_OIDC_CLIENT_SECRET=) echo "${line}$(rnd)" ;;
    *) echo "$line" ;;
  esac
done < env.example > .env
chmod 600 .env
echo "wrote deploy/.env (mode 600). Keep a copy in your password manager."
