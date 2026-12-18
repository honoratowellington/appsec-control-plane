# Deploy da POC numa VPS

Passo a passo para colocar a v0.3 no ar numa VPS só, com `docker compose`, em:

- **https://sast.honorato-cyber.com.br**: aplicação web e API (`/api`);
- **https://auth.sast.honorato-cyber.com.br**: login (Keycloak).

O site principal continua no GitHub Pages. Nada muda nos registros atuais do Registro.br (GitHub Pages, `www`, Zoho): só entram dois registros novos.

## Como fica o servidor

```
Internet ──443──> Caddy ──┬── /api/*  ──> API (FastAPI) ──> PostgreSQL (banco acp)
  (HTTPS automático,      ├── resto   ──> arquivos do frontend (build do web/)
   rate limit por IP)     └── auth.sast ──> Keycloak ─────> PostgreSQL (banco keycloak)
```

| Serviço | Limite de memória | Uso medido no ensaio |
|---|---|---|
| PostgreSQL 16 | 512 MB | ~100 MB |
| API | 384 MB | ~75 MB |
| Keycloak 26 | 1 GB (heap até 60%) | ~600 MB |
| Caddy | 256 MB | ~25 MB |

Cabe numa VPS de 4 GB com folga, e o bootstrap ainda cria 2 GB de swap para os builds. Só o Caddy publica portas (80 e 443). Banco, API e Keycloak ficam na rede interna do Docker. O console de administração do Keycloak só abre por túnel SSH.

Arquivos: `deploy/compose.yaml`, `deploy/caddy/`, `deploy/keycloak/`, `deploy/db-init/`, scripts em `deploy/*.sh`.

## 1. Criar a VPS

Qualquer um destes serve. Confira o preço e a disponibilidade na hora de criar, porque a Hetzner reajustou preços em 2026 e os planos mais baratos às vezes aparecem como indisponíveis.

| Opção | Plano | Observação |
|---|---|---|
| Hetzner (recomendado) | **CX23** (x86, 2 vCPU, 4 GB; sucessor do CX22) ou **CAX11** (ARM, 4 GB) | Por volta de €6/mês com IPv4. Se só o CPX22 (~€20) estiver disponível, prefira a Oracle |
| Oracle Cloud Free Tier | **VM.Standard.A1.Flex** (ARM), 2 OCPU e 8 GB | Grátis. Veja as notas da Oracle no fim |

Ao criar:

1. Imagem **Ubuntu 24.04**.
2. Em **SSH key**, cole a sua chave pública (no Windows: `type $env:USERPROFILE\.ssh\id_ed25519.pub`; se não existir, `ssh-keygen -t ed25519`). Com a chave, o bootstrap desliga o login por senha.
3. Localização na Europa (Hetzner) ou São Paulo (Oracle). Anote o **IPv4**.

Não use IPv6 público para esses nomes (sem registro AAAA). Assim o rate limit sempre vê o IP real do cliente.

## 2. DNS no Registro.br

Na zona DNS de `honorato-cyber.com.br`, adicione:

| Tipo | Nome | Valor |
|---|---|---|
| A | `sast` | IPv4 da VPS |
| A | `auth.sast` | IPv4 da VPS |

Não mexa nos outros registros. Antes de subir o stack, confira que os dois nomes já respondem com o IP (pode levar alguns minutos):

```bash
getent hosts sast.honorato-cyber.com.br auth.sast.honorato-cyber.com.br
```

O certificado HTTPS só sai quando o DNS já aponta para a VPS.

## Atalho: instalação numa linha só

Quando só dá para colar uma linha (celular, console web do provedor), `deploy/install-vps.sh` faz as seções 3 a 5 de uma vez: clona o repositório em `/opt/acp`, roda o bootstrap, gera o `deploy/.env`, espera o DNS apontar para a VPS, sobe o stack, configura o realm do Keycloak e confere o HTTPS. Como root, na VPS:

```bash
curl -fsSL https://raw.githubusercontent.com/honoratowellington/appsec-control-plane/main/deploy/install-vps.sh | bash -s -- seu-email@exemplo.com
```

Pode rodar de novo quantas vezes quiser (por exemplo, se o DNS ainda não tinha propagado). O log fica em `/var/log/acp-install.log`. Depois, siga a partir da seção 6 e não esqueça a chave dos backups (seção 4).

## 3. Preparar o servidor

Entre na VPS (`ssh root@<IP>`). O repositório é público, então o clone não precisa de chave. (Se ele voltar a ser privado, crie uma deploy key só de leitura: `ssh-keygen -t ed25519 -N "" -f ~/.ssh/acp_deploy`, cole a `.pub` em **Settings > Deploy keys** sem "Allow write access" e clone por `git@github.com:`.)

```bash
git clone https://github.com/honoratowellington/appsec-control-plane.git /opt/acp
cd /opt/acp
bash deploy/bootstrap-vps.sh
```

O `bootstrap-vps.sh` instala Docker, `age` e `rclone`, cria 2 GB de swap, liga o firewall (SSH, 80 e 443), ativa atualizações automáticas de segurança, desliga o login SSH por senha (se houver chave) e agenda o backup noturno.

## 4. Segredos

```bash
deploy/gen-secrets.sh seu-email@exemplo.com
```

Gera `deploy/.env` com senhas aleatórias (modo 600, fora do git). O e-mail é só para avisos do Let's Encrypt. **Copie o conteúdo do `deploy/.env` para o seu gerenciador de senhas**: sem ele, os backups do banco ainda abrem, mas você perde a senha do admin do Keycloak e das contas do banco. Não mande esse arquivo por chat ou e-mail.

### Chave dos backups

Os backups saem cifrados para uma chave pública. A chave privada fica **no seu computador**, nunca na VPS. No seu PC:

```powershell
winget install FiloSottile.age          # Linux/macOS: apt install age / brew install age
age-keygen -o acp-backup-key.txt         # guarde este arquivo no gerenciador de senhas
```

O comando mostra `Public key: age1...`. Na VPS:

```bash
echo 'age1...' > deploy/backup-recipient.txt
```

## 5. Subir

```bash
cd /opt/acp
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
```

O primeiro build leva alguns minutos (frontend, Caddy com o módulo de rate limit, Keycloak). Depois, uma vez só:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec idp \
  bash /opt/keycloak/data/import/configure-realm.sh
```

Esse script faz todo login com senha pedir o código de um app autenticador (TOTP), com cadastro no primeiro login, e faz o Keycloak enviar os claims `amr` (`pwd`, `otp`) e `idp` (login da empresa, `docs/ops/SSO-SAML.md`). Sem ele a API não reconhece o MFA e bloqueia o Owner, os consultores e as organizações que exigem MFA. Pode rodar de novo sem problema.

Conferir:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env ps
curl -s https://sast.honorato-cyber.com.br/api/health
```

Para não digitar o `-f ... --env-file ...` toda vez:

```bash
echo "alias acp='docker compose -f /opt/acp/deploy/compose.yaml --env-file /opt/acp/deploy/.env'" >> ~/.bashrc
```

## 6. Usuários e o Owner

O console do Keycloak não fica exposto na internet. Abra um túnel a partir do seu PC:

```powershell
ssh -L 8081:127.0.0.1:8081 root@<IP>
```

e acesse **http://127.0.0.1:8081** com o usuário `admin` e a senha `ACP_KEYCLOAK_ADMIN_PASSWORD` do `deploy/.env`. Troque para o realm **acp**.

Para cada pessoa: **Users > Add user**, e-mail, nome, **Email verified** ligado; depois **Credentials > Set password** com **Temporary** ligado. Não há e-mail automático nem autocadastro: você passa a senha temporária à pessoa por um canal seguro.

No primeiro acesso a pessoa troca a senha e cadastra o autenticador. **Esse primeiro login ainda não conta como MFA** (o Keycloak só registra `otp` quando o código é pedido no login). Peça para sair e entrar de novo.

Owner da plataforma: entre uma vez com a sua conta (duas, por causa do MFA) e conceda o papel pela CLI:

```bash
acp run --rm --no-deps migrate python -m acp.cli platform-role grant \
  --email seu-email@exemplo.com --role platform_owner
```

O console do Owner fica em https://sast.honorato-cyber.com.br/owner.

## 7. Backup

Agendado pelo bootstrap em `/etc/cron.d/acp-backup`, todo dia às 03:30 no horário do servidor (UTC na Hetzner, 00:30 em Brasília). Cada execução:

1. roda `ops/backup.sh` (dump, manifesto e SHA-256 do banco da aplicação);
2. faz o dump do banco do Keycloak (contas, senhas e autenticadores);
3. junta tudo num `.tar.age` cifrado para a sua chave pública, em `/var/backups/acp`;
4. apaga cópias com mais de 14 dias (`ACP_BACKUP_KEEP_DAYS`);
5. se `ACP_BACKUP_RCLONE_DEST` estiver preenchido no `deploy/.env`, copia para fora da VPS.

Rode uma vez à mão para conferir: `deploy/backup-nightly.sh` e veja `/var/log/acp-backup.log` nos dias seguintes.

**Cópia fora da VPS.** Um backup que só existe na VPS some junto com ela. Duas opções simples:

- Baixar para o seu PC de vez em quando: `scp root@<IP>:/var/backups/acp/*.tar.age .` (o arquivo é cifrado; pode ficar em qualquer lugar).
- Automático, com um bucket (por exemplo Cloudflare R2, que tem cota grátis, ou Hetzner Object Storage): `rclone config` na VPS para criar o remoto e `ACP_BACKUP_RCLONE_DEST=r2:acp-backups` no `deploy/.env`.

### Restaurar

No servidor onde vai restaurar, com o stack no ar, copie o `.tar.age` e a sua chave privada **temporariamente**:

```bash
mkdir -p /root/restore && cd /root/restore
age -d -i acp-backup-key.txt acp-backup-<ts>.tar.age | tar -x
shred -u acp-backup-key.txt
cd /opt/acp
set -a; . deploy/.env; set +a
export ACP_COMPOSE="docker compose -f deploy/compose.yaml --env-file deploy/.env"
ops/restore.sh /root/restore/app/acp-<ts>.dump      # restaura em acp_restore e verifica
ops/promote-restore.sh --yes                        # só se a verificação deu "ok": true
```

O procedimento completo e as invariantes conferidas estão em `docs/ops/BACKUP-RESTORE.md`. O dump do Keycloak (`keycloak-<ts>.dump`) volta com `pg_restore --clean` no banco `keycloak`, com o serviço `idp` parado.

## 8. Atualizar

```bash
cd /opt/acp && git pull
acp up -d --build
```

As migrações rodam sozinhas antes da API subir. Faça um backup antes de atualizar.

## Ensaio local

`deploy/test/smoke.sh` sobe o mesmo stack na sua máquina com nomes falsos (`*.acp.test`), certificados da CA interna do Caddy e segredos descartáveis, e confere as rotas principais. `deploy/test/smoke.sh down` apaga tudo. Precisa das portas 80, 443 e 8081 livres.

Ensaio feito em 2026-12-16 (Linux, x86-64): stack completo subiu, login real com Keycloak e TOTP pelo navegador, claim `amr` recebido pela API (`otp`), Owner concedido pela CLI, rate limit respondendo 429, backup cifrado gerado, decifrado e restaurado com `"ok": true`. Não foi ensaiado em ARM nem com Let's Encrypt de verdade (isso só acontece com o DNS apontando).

## Notas da Oracle Cloud (ARM)

As imagens são multi-arquitetura, então o mesmo comando funciona. Diferenças:

- Abra 80 e 443 também na **Security List** da VCN (Networking > Virtual Cloud Networks > subnet > Security List > Ingress Rules).
- A imagem Ubuntu da Oracle traz regras de `iptables` próprias que bloqueiam tudo além do SSH. Se o site não abrir depois do bootstrap, rode `iptables -I INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT && netfilter-persistent save`.
- Contas Free Tier com instância parada por muito tempo podem ser recuperadas pela Oracle. Mantenha o backup fora da VPS.

## O que ainda falta para dados reais de cliente

- Imagens fixadas por digest (hoje por tag).
- Monitoramento e alerta (no mínimo um uptime check externo em `/api/health`).
- SMTP no Keycloak para recuperação de senha. Hoje reset é manual pelo console.
- Conta de admin permanente no Keycloak, com MFA, no lugar do admin inicial.
- Itens de `docs/FECHAMENTO-v0.3.md` (encerramento de cliente, comunicação de incidente).
