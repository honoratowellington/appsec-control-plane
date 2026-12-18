#!/usr/bin/env bash
# One-shot install of the POC on a fresh Ubuntu 24.04 VPS, for when you can only paste one line
# (phone, provider web console). Does sections 3 to 5 of docs/ops/DEPLOY-VPS.md:
# clone, bootstrap, secrets, wait for DNS, build and start, Keycloak realm, health check.
# Safe to run again: every step skips what is already done.
#
#   curl -fsSL https://raw.githubusercontent.com/honoratowellington/appsec-control-plane/main/deploy/install-vps.sh | bash -s -- you@example.com
#
# The e-mail goes only to Let's Encrypt (certificate notices). Full log: /var/log/acp-install.log
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 2; }
email=${1:-}
dir=${ACP_DIR:-/opt/acp}
ref=${ACP_REF:-main}
repo_url=${ACP_REPO_URL:-https://github.com/honoratowellington/appsec-control-plane.git}
step() { printf '\n=== %s ===\n' "$*"; }

# Everything runs inside main, so bash reads the whole script before any step. Under
# "curl | bash" a command that reads stdin would otherwise swallow the rest of the script.
main() {

step "1/6 codigo ($ref) em $dir"
command -v git >/dev/null || { apt-get update -q && apt-get install -y -q git; }
if [[ -d $dir/.git ]]; then
  git -C "$dir" fetch -q origin "$ref" && git -C "$dir" checkout -q FETCH_HEAD
else
  git clone -q --branch "$ref" "$repo_url" "$dir"
fi
cd "$dir"

step "2/6 servidor (docker, firewall, swap, backup)"
bash deploy/bootstrap-vps.sh

step "3/6 senhas (deploy/.env)"
if [[ -e deploy/.env ]]; then
  echo "deploy/.env ja existe; mantido"
else
  [[ -n $email ]] || { echo "falta o e-mail: ... | bash -s -- voce@exemplo.com" >&2; exit 2; }
  deploy/gen-secrets.sh "$email"
fi
set -a; . deploy/.env; set +a

step "4/6 DNS de $ACP_DOMAIN e $ACP_AUTH_DOMAIN"
myip=$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<NF;i++) if($i=="src") print $(i+1)}')
echo "IP desta VPS: $myip"
for i in $(seq 1 90); do
  a=$(getent ahostsv4 "$ACP_DOMAIN" | awk 'NR==1{print $1}')
  b=$(getent ahostsv4 "$ACP_AUTH_DOMAIN" | awk 'NR==1{print $1}')
  [[ $a == "$myip" && $b == "$myip" ]] && { echo "DNS ok"; break; }
  echo "aguardando DNS ($i/90): $ACP_DOMAIN=${a:-nada} $ACP_AUTH_DOMAIN=${b:-nada}"
  [[ $i == 90 ]] && { echo "DNS ainda nao aponta para $myip. Confira no Registro.br e rode de novo." >&2; exit 3; }
  sleep 20
done

step "5/6 build e subida (alguns minutos na primeira vez)"
dc="docker compose -f deploy/compose.yaml --env-file deploy/.env"
$dc up -d --build
for i in $(seq 1 40); do
  if $dc exec -T idp bash /opt/keycloak/data/import/configure-realm.sh; then echo "realm ok"; break; fi
  [[ $i == 40 ]] && { echo "Keycloak nao respondeu; veja: $dc logs idp" >&2; exit 4; }
  echo "aguardando Keycloak ($i/40)"; sleep 15
done
grep -q "alias acp=" ~/.bashrc || echo "alias acp='$dc'" | sed "s|deploy/|$dir/deploy/|g" >> ~/.bashrc

step "6/6 conferencia (HTTPS com Let's Encrypt)"
ok=""
for i in $(seq 1 30); do
  if curl -fsS --max-time 10 "https://$ACP_DOMAIN/api/health" && \
     curl -fsS --max-time 10 -o /dev/null "https://$ACP_AUTH_DOMAIN/realms/acp/.well-known/openid-configuration"; then
    ok=1; break
  fi
  echo "aguardando certificado ($i/30)"; sleep 10
done
$dc ps
if [[ -n $ok ]]; then
  printf '\nPRONTO: https://%s e https://%s no ar.\n' "$ACP_DOMAIN" "$ACP_AUTH_DOMAIN"
  echo "Guarde o conteudo de $dir/deploy/.env no seu gerenciador de senhas (cat $dir/deploy/.env)."
else
  echo "HTTPS ainda nao respondeu. Veja: $dc logs caddy | tail -50" >&2; exit 5
fi
}

main "$@" </dev/null > >(tee -a /var/log/acp-install.log) 2>&1
