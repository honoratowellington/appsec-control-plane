# Fechamento da v0.3 Customer Foundation

Estado em 2026-12-16, na branch do M6, revisto em 2026-12-17 (bloqueio de merge, métricas, exportação e logs). Escopo de referência: ADR-0012. "Atende" quer dizer que existe código e um teste automatizado ou um exercício registrado. Itens sem as duas coisas aparecem como parcial.

## Critérios do slice

| Req. | Critério do backlog | Estado | Evidência |
|---|---|---|---|
| UX-01 | Onboarding com estados explícitos | Atende | Onboarding e Primeiros passos a partir de dados reais; `App.test.tsx`, `flows.e2e.ts` |
| UX-02 | Sem overflow de 390 a 3440 px | Atende | `a11y.e2e.ts` nas 5 larguras, tema claro e escuro |
| UX-03 | Rotas independentes | Atende | `App.test.tsx` ("routing") |
| UX-04 | Busca global respeita escopo | Atende | `test_search.py`, `flows.e2e.ts` |
| UX-05 | Vazio, erro, pending e stale distinguíveis | Parcial | Vazio, erro e carregando existem. "Stale" só faz sentido com integrações (v0.4) |
| UX-06 | Teclado e foco visível | Atende | `a11y.e2e.ts` (axe WCAG 2.1 AA, skip link), diálogos com foco preso |
| IAM-01 | OIDC e MFA | Atende com ressalva | Testes com IdP simulado (RS256, JWKS, PKCE, `amr`). **Keycloak real não testado** |
| IAM-02 | RBAC no servidor | Atende | `test_identity.py`, `test_inventory.py`, `test_policies.py` |
| IAM-03 | Escopo do desenvolvedor | Atende | `test_inventory.py`, `test_search.py`, `flows.e2e.ts` |
| IAM-04 | Owner segregado | Atende | `test_platform.py` (0 linhas técnicas no banco, 404 na API) |
| IAM-05 | Consultor com prazo e auditoria | Atende | `test_platform.py`, `flows.e2e.ts` |
| IAM-06 | Auditor e faturamento independentes | Atende | Testes de RBAC. Não há cobrança real (ADR-0009) |
| SEC-01 | Isolamento entre clientes | Atende | Testes cruzados por tabela e RLS forçada; conferido também no banco restaurado |
| SEC-02 | Sem credenciais em logs e evidências | Atende | Tokens e convites só como hash; auditoria sem segredos; logs limpos na criação (`log_redaction.py`) e no Caddy; `test_export.py` |
| SEC-03 | Limites e cotas | Parcial | Cotas de organizações e convites; limpeza de estados de login (0006). **Sem rate limiting** |
| SEC-04 | Auditoria de mutações privilegiadas | Atende | Auditoria append-only por organização e da plataforma |
| SEC-07 | Worker e IA sem autoridade de gate | Atende | Não há worker nem IA. O check de PR só bloqueia; `merge_authorization` continua `disabled` (ADR-0022) |
| AST-01..06 | Sistemas, inventário, vínculos, monorepo, histórico, desativação | Atende | `test_inventory.py`, ADR-0016 |
| POL (v0.3) | Severidade exata, branches, herança, monitor por padrão | Atende | `test_policies.py`, ADR-0017 |
| POL (antecipado da v0.5) | Bloqueio de merge por regra | Atende com ressalva | `test_gate.py`, `test_policy_rules.py`, ADR-0022. Depende do check obrigatório configurado pelo cliente no GitHub |
| Métricas (antecipado da v0.6) | Prazos de correção, tendência, tempo para corrigir, relatório | Atende | `test_metrics.py`, `App.test.tsx`, axe em `/metrics` |
| DOC-01..04 | Ajuda, PT-BR/EN-US, quickstart, limites | Atende | Central de ajuda, `CHANGELOG.md`, `RUNNING-WINDOWS.md` |
| OWN-01 | Console separado | Atende | `/owner`, ADR-0019 |
| OWN-02 | Contrato independente do acesso | Atende | `test_platform.py` |
| OWN-05 | Capacidade e saúde | Parcial | Capacidade e saúde no carregamento. Sem histórico de incidentes nem monitoramento |
| OWN-03/04 | Receita, custos e margem | Fora | Movidos para a 0.6/0.8 (ADR-0012) |

## Critérios de saída

| Req. | Critério | Estado | Evidência |
|---|---|---|---|
| SEC-05 | Backup restaurado em ambiente segregado | Atende | Exercício 1 e 2 em `docs/ops/EXERCICIO-2026-12-16.md`; `test_restore.py` no CI |
| SEC-06 | Revogação e retenção verificadas | Atende, com lacuna | Testes de remoção, revogação, desativação e logout; tabela de retenção e encerramento de cliente no runbook; exportação (`test_export.py`) e exclusão da organização pela CLI (`test_org_delete.py`) |
| SEC-08 | Runbook e comunicação em exercício controlado | Parcial | Runbook escrito e contenção exercitada no stack (exercício 3). Comunicação não foi testada com pessoas |

## Testes executados em 2026-12-17

| Suíte | Resultado |
|---|---|
| API: ruff, ruff format, mypy strict | Limpos |
| API: pytest com PostgreSQL 16 | 228 passando; cobertura 94,1% (piso 90%) |
| Web: typecheck e vitest | Limpo; 67 passando |
| Navegador: Playwright e axe | Fluxos e axe em 390 e 1366 px passando, incluindo `/metrics` e `/findings?overdue=1` (as 5 larguras rodam no CI) |
| Caddy 2.11.9: configuração validada e log de acesso conferido sem `code`, `state`, `Authorization` e `Cookie` | Ok |

## Testes executados no fechamento (2026-12-16)

| Suíte | Resultado |
|---|---|
| API: ruff, ruff format, mypy strict | Limpos |
| API: pytest com PostgreSQL 16 | 144 passando, incluindo restore e incidente |
| Web: typecheck e vitest | Limpo; 42 passando |
| Navegador: Playwright e axe, 5 larguras | 13 passando; 4 pulados de propósito (modo escuro só em 1366 px) |
| `docker compose` (db, migrate, api) em Linux | Subiu, migrou até a 0007, `/health` ok |
| Scripts de backup, restore e promoção, bash e PowerShell 7 | Executados com sucesso (exercícios 1 e 2) |
| Contenção pela CLI no stack | Executada (exercício 3) |

## Riscos residuais

Ordenados por impacto para a primeira POC.

1. **Login real não validado.** O fluxo OIDC só rodou com IdP simulado. Sem o claim `amr`, MFA não é reconhecido e organizações que exigem MFA, o Owner e os consultores ficam bloqueados. Mitigação: testar com o IdP escolhido para a POC antes de convidar o cliente.
2. **Sem rate limiting.** Login, busca e escrita não têm limite por IP ou por usuário. Um cliente pode degradar outro. Mitigação: limite no proxy reverso da POC e item 8 do `IMPROVEMENTS.md`.
3. **Backup manual, sem agenda, sem cópia externa e sem PITR.** RPO e RTO não estão definidos. Mitigação: backup diário agendado e cifrado fora da máquina antes de ter dados reais.
4. **Ambiente da POC não definido.** O compose é de desenvolvimento: Keycloak em `start-dev`, senhas de desenvolvimento nos roles do banco, imagens fixadas por tag e não por digest, sem TLS. Não exponha esse stack.
5. **Nenhum teste em Windows real.** Scripts e compose foram executados em Linux (PowerShell 7). Docker Desktop e Windows PowerShell 5.1 ainda não.
6. **Encerramento de cliente pela CLI.** Exportação, corte de acesso e exclusão existem (runbook). A exclusão é manual, pelo operador, e as contas também precisam ser apagadas à mão no Keycloak. Os dados somem dos backups só quando a retenção vence (14 dias). A auditoria da organização vai junto com ela; o prazo de retenção pós-contrato ainda deve constar no termo com o cliente.
11. **Bloqueio de merge depende do cliente.** O check roda na CI dele: quem administra o repositório pode desligá-lo, e PRs de forks falham sem o segredo. Só a integração com GitHub App (v0.4) resolve de forma atestada.
7. **Credenciais do migrator são o ponto mais sensível.** Elas criam Owners, desativam contas e leem todos os clientes através das políticas do definer. Guarde-as fora da máquina da aplicação e use-as só pela CLI.
8. **Comunicação de incidente não exercitada** com pessoas e prazos reais. Não há canal de contato combinado com o cliente.
9. **Saúde e monitoramento.** Não há alerta, métricas nem log centralizado. Um incidente pode passar despercebido.
10. **Contraste e leitores de tela** foram verificados por axe e teclado, sem teste com leitor de tela real.

## Antes da primeira POC com cliente

- Escolher onde hospedar e qual IdP usar. Testar login e MFA reais.
- TLS, rate limiting no proxy, senhas e segredos fora do repositório, imagens fixadas por digest.
- Backup diário cifrado fora da máquina e um restore de teste nesse ambiente.
- Combinar com o cliente o canal de comunicação de incidentes.
