# Backup e restore (SEC-05)

Procedimento para o stack local (`docker compose`). Os scripts nunca sobrescrevem o banco vivo: o restore vai para um banco separado, é verificado, e só depois pode ser promovido.

| Script | Windows (PowerShell) | Linux/macOS/WSL (bash) |
|---|---|---|
| Backup | `ops\backup.ps1` | `ops/backup.sh` |
| Restore verificado em banco separado | `ops\restore.ps1 -Dump ...` | `ops/restore.sh ...` |
| Trocar o banco vivo pelo restore | `ops\promote-restore.ps1 -Yes` | `ops/promote-restore.sh --yes` |

Todos rodam na raiz do repositório, com o stack no ar (`docker compose up -d db migrate api`), e precisam da senha do superusuário do Postgres (a mesma do `.env`).

## Backup

```powershell
$env:ACP_PG_SUPERUSER_PASSWORD = "<valor de ACP_PG_SUPERUSER_PASSWORD no .env>"
.\ops\backup.ps1                # grava em backups\ (ignorado pelo git)
```

Gera três arquivos com o mesmo carimbo UTC:

- `acp-<ts>.dump`: `pg_dump` em formato custom, com schema, dados, políticas de RLS, triggers e funções.
- `acp-<ts>.manifest.json`: versão do schema, contagem de linhas e um hash do conteúdo de cada tabela, políticas, triggers e funções `SECURITY DEFINER`. Não contém dados.
- `acp-<ts>.sha256`: hash dos dois arquivos acima.

**O dump contém os dados de todos os clientes.** Guarde cifrado (por exemplo, volume BitLocker ou um cofre com criptografia), fora do repositório e fora da máquina que roda o banco. Não envie por e-mail ou chat.

## Restore verificado

```powershell
.\ops\restore.ps1 -Dump backups\acp-<ts>.dump            # cria acp_restore
```

O script:

1. confere o SHA-256 do dump e do manifesto;
2. recria o banco `acp_restore` (nunca `acp`), dono `acp_migrator`, com `CONNECT` para `acp_app`;
3. roda `pg_restore --exit-on-error`;
4. roda `python -m acp.dbcheck verify`, que compara com o manifesto e confere as invariantes de segurança:
   - mesmas tabelas, linhas e conteúdo (hash por tabela), mesma versão de schema, mesmas políticas, triggers e funções;
   - RLS ligada e forçada em todas as tabelas;
   - `acp_app` sem superusuário e sem BYPASSRLS;
   - triggers append-only presentes (auditoria, histórico de responsáveis, versões de política, auditoria da plataforma);
   - conectado como `acp_app`, as tabelas de cliente devolvem 0 linhas sem contexto de organização.

Resultado esperado: `"ok": true` e `"problems": []`. Qualquer outro resultado: **não promova**.

## Promover o restore (recuperação)

Só depois de um restore com `"ok": true`:

```powershell
.\ops\promote-restore.ps1 -Yes
```

Para a API, renomeia o banco atual para `acp_before_<data>` (nada é apagado), renomeia `acp_restore` para `acp` e sobe a API. Confira `http://127.0.0.1:8000/health`. Apague o `acp_before_*` só depois de concluir a investigação.

## O que ainda não existe

- Backup agendado, retenção e cópia fora do site no ambiente local. Na VPS de POC isso existe: `deploy/backup-nightly.sh` e `docs/ops/DEPLOY-VPS.md`, seção 7.
- RPO e RTO acordados. No exercício local, backup e restore com verificação levaram cerca de 2 a 3 segundos cada, com um banco pequeno. Isso não vale como estimativa para produção.
- Backup contínuo (WAL/PITR). Um restore volta ao momento do último dump.
- Backup do Keycloak no ambiente local. Na VPS, o backup noturno inclui o banco do Keycloak.
