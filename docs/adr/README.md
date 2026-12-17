# Architecture Decision Records

Formato: contexto, decisão, consequências, estado. ADR-0001 a 0010 formalizam as decisões candidatas do blueprint v1.0 (docs/blueprint/02-ARCHITECTURE.md). ADR-0011 em diante resolvem contradições encontradas na análise de 15/12/2026.

| ID | Título | Estado |
|---|---|---|
| 0001 | Monólito modular FastAPI + PostgreSQL + React/TS | Aceita para v0.3 |
| 0002 | Identidade via OIDC gerenciado, sem IdP próprio | Aceita |
| 0003 | Planos de controle, execução e inteligência separados | Aceita |
| 0004 | Integrações por adaptadores versionados, GitHub primeiro | Aceita (implementação 0.4) |
| 0005 | Isolamento de tenant com RLS default deny | Aceita |
| 0006 | Eventos append-only e outbox/inbox | Aceita |
| 0007 | Evidência de correção independente de ticket | Aceita (implementação 0.6) |
| 0008 | Importação não atestada nunca libera merge | Aceita |
| 0009 | Preço e entitlement versionados em ledger | Proposta |
| 0010 | Sem saída de dados para IA por padrão | Aceita |
| 0011 | Keycloak local como IdP de desenvolvimento | Aceita para v0.3 |
| 0012 | Escopo do vertical slice v0.3 | Aceita para v0.3 |
| 0013 | Policy Center na v0.3 somente como configuração | Aceita para v0.3 |
| 0014 | v0.2 congelada como laboratório | Aceita |
| 0015 | Sessões, CSRF e contexto do banco | Aceita (M1) |
| 0016 | Modelo de sistemas e ativos | Aceita (M2) |
| 0017 | Modelo de políticas e precedência | Aceita (M3) |
| 0018 | Busca global, diálogos e verificação de frontend | Aceita (M4) |
| 0019 | Console do Owner e acesso de consultor | Aceita (M5) |
| 0020 | Backup verificado e contenção de incidentes pela CLI | Aceita (M6) |
| 0021 | Análise de código pela CI do cliente, com SARIF | Aceita para a POC |
| 0022 | Bloqueio de merge pela CI do cliente | Aceita |
| 0023 | Login da empresa (SAML) pelo Keycloak | Aceita |
