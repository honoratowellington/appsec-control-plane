# AppSec Control Plane — Análise do handoff e plano v0.3

Data: 15/12/2026. Base: pacote `appsec-handoff-claude-2026-12-10.zip` (74 arquivos, manifesto SHA-256 incluso).

## 1. O que foi verificado agora (não apenas relatado)

| Item | Resultado |
|---|---|
| Testes do piloto v0.2.0 (`python -m unittest discover -s tests`) | **23/23 OK** em Python 3.13, executado em 15/12 neste ambiente (Linux) |
| Execução no Windows | Não reexecutada por mim; relato do usuário de UI em 127.0.0.1:8080 e Juice Shop em 127.0.0.1:3000 |
| Blueprint v1.0 | Documentação + protótipo HTML offline com dados fictícios. **Não é implementação.** 129 requisitos, todos `Planned` |
| Integrações reais (GitHub App, scanners, OIDC, Postgres) | Inexistentes. Nenhuma importação SCA real concluída pelo usuário |

## 2. Inventário

- **03-CODIGO-PILOTO (v0.2.0):** Python stdlib + SQLite, HTTP Basic local, tokens CI por projeto (hash, rotação), ingestão SARIF 2.1.0 / Trivy JSON v2, dedup por fingerprint, política indicativa (`merge_authorized=false` sempre), auditoria, UI vanilla JS. Revisão de segurança ACP-01..10 corrigida e documentada.
- **02-BLUEPRINT v1.0:** PRD, arquitetura (ADR-01..10), regras de negócio, UX, backlog CSV (129 itens, 23 domínios), 52 cenários de aceitação, protótipo HTML.
- **04-LABORATORIO:** adaptador `make_sca_bundle.py` (Trivy → bundle) e guias PT/EN.
- **06-HISTORICO:** contexto consolidado (requisitos não negociáveis) e cronologia.

## 3. Contradições e lacunas encontradas (viram ADRs, não escolhas silenciosas)

1. **Escopo P0 da v0.3 é grande demais para um vertical slice.** O CSV marca 35 itens como P0 em 0.3, incluindo `OWN-03/04` (receita, custos, margem), `SEC-05` (restore testado) e `SEC-08` (exercício de incidente). Proposta: manter P0 no slice apenas o que destrava o produto (IAM, isolamento, sistemas, policy center, onboarding, docs base) e mover OWN-03/04, SEC-05/08 para "gate de saída 0.3" com escopo mínimo (console Owner com dados sintéticos marcados; runbook de restore executado uma vez localmente).
2. **Policy Center está no 0.5 no CSV, mas o prompt de continuidade o coloca no 0.3** ("policy center com seleção exata Critical/High/ambos e branches"). Proposta: na 0.3 entra a **configuração persistida e auditada** (política desejada, modo monitor); avaliação/enforcement continua 0.5. A UI mostra "política desejada, não aplicada no SCM".
3. **OIDC gerenciado (IAM-01) vs execução local no Windows.** Sem IdP externo contratado. Proposta ADR-11: Keycloak em container local como IdP de desenvolvimento (OIDC + TOTP), mantendo a aplicação agnóstica de provedor; decisão do IdP de produção (Auth0/Entra/Cognito/Zitadel…) fica pendente.
4. **Importação de JSON.** v0.2 depende de importar bundles; o requisito diz que o cliente não importa JSON na jornada normal. Proposta: v0.2 congelada como laboratório; na v0.3 a importação vira recurso interno/"lab", sem autoridade de merge e fora do onboarding.
5. **Stack.** ADR-01 (FastAPI + PostgreSQL + React/TS) é "candidata". Precisa virar decisão para começar código (ver seção 5).
6. **Backlog vs consolidação.** O contexto consolidado traz requisitos ausentes do CSV (ex.: Board Kanban nativo, ticket agrupado opcional, VEX, pausas de SLA governadas, histórico de renomeação de ativos). Ação: reconciliar o CSV numa v1.1 com IDs novos, sem duplicar.

## 4. Riscos da própria plataforma a tratar já na fundação

- Autorização server-side em toda rota + **RLS default deny** no Postgres com papel de aplicação sem `BYPASSRLS`; `tenant_id` vem da sessão, nunca do cliente.
- Testes negativos cruzados (tenant A não lê/escreve B; Dev fora do escopo; Owner sem delegação não lê findings).
- Sessão por cookie `HttpOnly`/`SameSite=Lax` + CSRF; CSP estrita; auditoria append-only (trigger que nega UPDATE/DELETE).
- Segredos fora do repositório; nenhum dado real de cliente; dados sintéticos rotulados.

## 5. Plano de implementação v0.3 "Customer Foundation" (testável)

Stack proposta: FastAPI + SQLAlchemy/Alembic + PostgreSQL 16 (RLS); React + TypeScript + Vite + i18next (PT-BR/EN-US); Keycloak local (OIDC/MFA); `docker compose` para rodar no Windows via Docker Desktop. Versões pinadas e licenças checadas antes de fixar.

| Marco | Entrega | Testes/evidência |
|---|---|---|
| M0 | Repositório, ADRs 01–12, CI (lint, typecheck, testes, SAST/SCA/secrets do próprio código), compose | CI verde; `docker compose up` sobe API+DB+IdP |
| M1 | Identidade e tenancy: login OIDC, MFA, organização, convites, RBAC Admin/AppSec/Dev (+ Auditor, Billing), RLS | Testes de isolamento cruzado e de papel (positivos/negativos) |
| M2 | Sistemas e ativos: sistemas, repositórios/componentes M:N, owner técnico/negócio, histórico de ownership, desativação ≠ correção | Testes de não-duplicação global e escopo de Dev |
| M3 | Policy Center (configuração): Critical / High / ambos (High só não implica Critical, com confirmação), branches por nome, modo monitor, versões e auditoria | Testes de regra e de auditoria; UI deixa claro "não aplicado no SCM" |
| M4 | Frontend profissional: shell com navegação por rotas, busca global com escopo, estados vazio/erro/pending/stale, onboarding guiado, Help Center integrado, i18n | Playwright em 390/1366/1920/2560/3440 px, teclado, axe |
| M5 | Console Owner segregado e workspace do Consultor (atribuição explícita, acesso expira, auditado) | Owner não lê findings sem delegação; acesso do consultor expira |
| M6 | Fechamento: docs de execução no Windows, changelog, riscos residuais, restore local executado | Relatório de testes realmente executados |

A v0.2 permanece intacta como laboratório até o slice substituí-la.

## 6. O que preciso decidir com você

- Onde o código vai morar (repositório privado no GitHub é o recomendado: histórico, CI e PRs revisáveis).
- Confirmar a stack da seção 5 (posso seguir com ela como padrão reversível).
