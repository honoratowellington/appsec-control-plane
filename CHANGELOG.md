# Changelog

## [Unreleased] v0.3 Customer Foundation

### M3 Central de políticas (2026-12-15)
- Política desejada por escopo (organização, sistema, ativo) com versões imutáveis, concorrência otimista e evento de auditoria `policy.version` (ADR-0017).
- Seleção exata por módulo: Critical e High, somente Critical ou somente High. "Somente High" exige confirmação explícita, porque não inclui Critical.
- Padrões de branch validados (até 20 por módulo), linha de base diferencial ou todos os achados, modo monitor apenas; `enforce` é recusado até a v0.5 (ADR-0013).
- Template recomendado (Critical e High em main, master, develop e dev para SAST, SCA, segredos e IaC).
- Política efetiva por módulo com origem (ativo > sistema > organização); ativo compartilhado mostra uma política por sistema.
- Migração 0004 com RLS forçada, histórico append-only e checagem de escopo na mesma organização.
- Frontend: Central de políticas (escopo, editor por módulo, aviso de "somente High", histórico de versões, escopos com política, leitura para Desenvolvedor e Auditor) e card de política efetiva no detalhe do sistema, em PT-BR e EN-US.

### M2 Sistemas e inventário (2026-12-15)
- Sistemas com criticidade de negócio, classificação de dados, responsáveis de negócio e técnico, controle de versão e desativação com motivo (ADR-0016).
- Inventário global de ativos (repositório, componente de monorepo, aplicação, API, workload) com identidade externa estável, renomeação sem perda de histórico e retirada com motivo.
- Vínculos M:N versionados entre sistemas e ativos; resumo que conta ativos compartilhados uma vez e destaca ativos sem sistema e sistemas sem classificação.
- Histórico append-only de responsáveis por sistema.
- Escopo do Desenvolvedor por atribuição de sistema (IAM-03), sem revelar nomes de sistemas fora do escopo.
- Migração 0003 com RLS forçada e triggers contra vínculos entre organizações.
- Frontend: páginas Sistemas (lista, resumo, criação, detalhe com vínculos, atribuições, histórico e desativação) e Inventário (filtros, criação, retirada).

### M1 Identidade, organização e RBAC (2026-12-15)
- Login OIDC (Authorization Code + PKCE) com verificação completa do ID token; sessão por cookie opaco e CSRF por token; logout com revogação (ADR-0015).
- Organizações: criação no onboarding (criador vira Administrador), cota por usuário, MFA exigida por padrão e configurável pelo Administrador.
- Papéis Administrador, AppSec, Desenvolvedor, Auditor e Faturamento, verificados no servidor em toda rota.
- Convites com link de uso único, 7 dias, vinculado ao e-mail verificado; revogação; troca de papel com controle de concorrência; remoção de membro com corte imediato de acesso; proteção do último administrador.
- Auditoria de todas as mutações administrativas e tela de Evidências e auditoria.
- Migração 0002: `app_user`, `membership`, `invitation`, `user_session`, `oidc_login` com RLS forçada.
- Frontend: tela de entrada, onboarding, seletor de organização, Administração (membros, convites, MFA) e Auditoria, em PT-BR e EN-US.

### M0 Fundação (2026-12-15)
- Repositório consolidado: piloto v0.2.0 (`legacy/v0.2`, sem alterações de código), kit de laboratório e blueprint v1.0.
- ADR-0001 a ADR-0014, incluindo a resolução das contradições entre backlog, prompt e arquitetura (escopo do slice, Policy Center só configuração, IdP de desenvolvimento, v0.2 congelada).
- API FastAPI: `/health`, `/v1/meta` com estado honesto das capacidades (todas indisponíveis, autorização de merge desabilitada), cabeçalhos de segurança, TrustedHost, docs desabilitadas fora de desenvolvimento.
- PostgreSQL: papéis `acp_migrator` e `acp_app` (sem BYPASSRLS), migração 0001 com `organization` e `audit_event` sob RLS forçada e default deny; auditoria append-only por privilégio e trigger.
- Frontend React/TS: shell com navegação por rotas e grupos, busca de módulos, PT-BR/EN-US com troca persistida, estados carregando/erro/planejado, skip link e foco visível, layout fluido.
- `compose.yaml` (Postgres, migração, API endurecida, Keycloak dev) e CI (lint, typecheck, testes API com Postgres real, testes web, build, testes da v0.2, gitleaks com checksum verificado).

### Breaking changes
- Nenhuma para a v0.2, que segue intacta. A v0.3 é uma aplicação nova; não há migração de dados da v0.2.
