# Changelog

## [Unreleased] v0.3 Customer Foundation

### M0 Fundação (2026-12-15)
- Repositório consolidado: piloto v0.2.0 (`legacy/v0.2`, sem alterações de código), kit de laboratório e blueprint v1.0.
- ADR-0001 a ADR-0014, incluindo a resolução das contradições entre backlog, prompt e arquitetura (escopo do slice, Policy Center só configuração, IdP de desenvolvimento, v0.2 congelada).
- API FastAPI: `/health`, `/v1/meta` com estado honesto das capacidades (todas indisponíveis, autorização de merge desabilitada), cabeçalhos de segurança, TrustedHost, docs desabilitadas fora de desenvolvimento.
- PostgreSQL: papéis `acp_migrator` e `acp_app` (sem BYPASSRLS), migração 0001 com `organization` e `audit_event` sob RLS forçada e default deny; auditoria append-only por privilégio e trigger.
- Frontend React/TS: shell com navegação por rotas e grupos, busca de módulos, PT-BR/EN-US com troca persistida, estados carregando/erro/planejado, skip link e foco visível, layout fluido.
- `compose.yaml` (Postgres, migração, API endurecida, Keycloak dev) e CI (lint, typecheck, testes API com Postgres real, testes web, build, testes da v0.2, gitleaks com checksum verificado).

### Breaking changes
- Nenhuma para a v0.2, que segue intacta. A v0.3 é uma aplicação nova; não há migração de dados da v0.2.
