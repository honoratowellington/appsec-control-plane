# ADR-0020 Backup verificado e contenção de incidentes pela CLI
**Estado:** Aceita (M6). **Data:** 2026-12-16.

## Contexto
O ADR-0012 pôs SEC-05 (restore em ambiente segregado), SEC-06 (revogação e retenção) e SEC-08 (runbook exercitado) como critério de saída da 0.3. Um restore pode "dar certo" e ainda perder o que mais importa aqui: RLS forçada, políticas e triggers append-only. Para conter um incidente, é preciso desativar contas e derrubar sessões sem dar essa capacidade ao `acp_app`.

## Decisão
- **Restore sempre em banco separado** (`acp_restore`), nunca por cima de `acp`. A troca é um passo à parte (`promote-restore`) que guarda o banco anterior como `acp_before_*`.
- **Manifesto e verificação** (`python -m acp.dbcheck`). O backup grava contagem e hash de conteúdo por tabela, versão do schema, políticas, triggers e funções `SECURITY DEFINER`. O restore só vale com `"ok": true`, depois de conferir também RLS forçada em todas as tabelas, `acp_app` sem BYPASSRLS ou superusuário, triggers append-only e default deny para o `acp_app` sem contexto.
- **Scripts para Windows e bash** sobre o `docker compose`, sem exigir cliente do Postgres no host. O manifesto não contém dados.
- **Contenção pela CLI de operação** (`user disable|enable`, `sessions revoke`), com motivo obrigatório e auditoria da plataforma. A migração 0007 abre ao definer (`acp_is_definer()`) apenas `UPDATE` em `app_user` e `SELECT`/`UPDATE` em `user_session`. O `acp_app` não ganha nada.
- **Restore no CI**: `test_restore.py` roda com `ACP_REQUIRE_PG_TOOLS=1` e falha em vez de ser pulado.

## Consequências
- As credenciais do migrator passam a cobrir também a contenção. Isso concentra poder, e o runbook manda guardá-las fora da máquina da aplicação.
- O hash por tabela lê o banco inteiro. Serve para o volume da POC; para bancos grandes, trocar por amostragem ou checksums nativos.
- Backup agendado, retenção, cópia externa e PITR ficam para quando houver ambiente de POC.
