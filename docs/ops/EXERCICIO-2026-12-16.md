# Exercícios executados em 2026-12-16 (SEC-05, SEC-06, SEC-08)

Registro do que foi realmente executado, com dados sintéticos. Horários em UTC.

## Ambiente

- `docker compose` do repositório (serviços `db`, `migrate` e `api`) em Linux, Docker 29.9.3 e Compose 5.7.1, schema na versão 0007.
- Para o build da imagem da API funcionar atrás do proxy deste ambiente, foi usado um Dockerfile local que só adiciona o certificado do proxy ao `pip`. Esse arquivo não faz parte do repositório.
- O Keycloak (`quay.io`) não pôde ser baixado neste ambiente. Por isso a sessão do exercício de incidente foi criada direto no banco, com um token sintético, e não por login real.
- Os scripts `.ps1` rodaram em PowerShell 7.5.4 no Linux, não em Windows PowerShell 5.1 nem no Docker Desktop.
- Dados: `ops/drill/seed-synthetic.sql`, com duas organizações sintéticas (A e B), dois usuários, sistemas, ativos, vínculos e eventos de auditoria.

## Exercício 1: backup e restore em banco separado

| Passo | Resultado |
|---|---|
| `ops/backup.sh` | Dump de 98 KB, manifesto e SHA-256 em cerca de 2 s |
| `ops/restore.sh` | SHA-256 conferido, restore em `acp_restore` e verificação em cerca de 2,5 s |
| Verificação | `"ok": true`, 20 tabelas, 17 linhas, schema 0007, nenhum problema |
| Isolamento no restaurado | Como `acp_app` com contexto da Org A: só "Checkout (sintético)"; sem contexto: 0 linhas |
| Adulteração proposital no restaurado (RLS sem FORCE em `system` e uma linha apagada) | `"ok": false`, com os dois problemas apontados e código de saída 1 |

## Exercício 2: perda de dados e recuperação

1. Linhas da Org B apagadas no banco vivo (simulação de perda).
2. `ops/restore.sh` com o backup anterior: `"ok": true`.
3. `ops/promote-restore.sh` sem `--yes` recusou. Com `--yes`: API parada, banco antigo guardado como `acp_before_20261216_150709z`, restore promovido e API de volta.
4. `/health` respondeu ok, e a verificação do banco vivo contra o manifesto deu `"ok": true` (17 linhas, incluindo as da Org B).

O mesmo ciclo rodou com `ops/backup.ps1`, `ops/restore.ps1` (banco `acp_restore_ps`) e `ops/promote-restore.ps1 -Yes`, todos com sucesso. O `.sha256` gerado pelo PowerShell foi conferido com `sha256sum -c`.

## Exercício 3: conta comprometida (SEC-08)

Cenário: a credencial de `ana.sintetica@example.com` (administradora da Org A) vazou.

```
15:10:30Z  sessão sintética ativa (MFA): GET /v1/me = 200; sistemas da Org A = 200 (só Checkout)
15:10:30Z  contenção: python -m acp.cli user disable --email ana.sintetica@example.com --reason "Exercício SEC-08: credencial comprometida"
15:10:32Z  mesma sessão: GET /v1/me = 401
15:10:32Z  auditoria da plataforma: cli:acp | user.disable | {"reason": "...", "sessions": 1}; sessões ativas: 0 de 1
           recuperação: user enable após troca de credencial; a sessão antiga continua 401
```

Da decisão ao corte efetivo: cerca de 2 s, incluindo a subida do container da CLI.

## Testes automáticos que cobrem o mesmo

- `api/tests/test_restore.py`: dump, restore em `acp_restore_test`, comparação com o manifesto, invariantes, isolamento e detecção de adulteração. Roda no CI com `ACP_REQUIRE_PG_TOOLS=1`, então falha em vez de ser pulado.
- `api/tests/test_incident.py`: revogação de sessões, desativação (401 e login recusado com 403), reativação, auditoria, motivo obrigatório e prova de que o `acp_app` não consegue desativar contas nem revogar sessões de outros.

## O que não foi exercitado

- Comunicação com um cliente real e prazos com pessoas reais. O modelo de mensagem foi escrito, não enviado.
- Docker Desktop no Windows e Windows PowerShell 5.1.
- Login real com Keycloak, MFA real e rotação de segredo no IdP.
- Restore de um banco grande. Os tempos acima valem só para este volume.
