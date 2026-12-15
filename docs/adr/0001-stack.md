# ADR-0001 Monólito modular FastAPI + PostgreSQL + React/TS
**Estado:** Aceita para v0.3. **Data:** 2026-12-15.

## Contexto
Blueprint ADR-01 propôs a stack como candidata. O piloto v0.2 é stdlib + SQLite e não suporta RLS, OIDC nem frontend profissional.

## Decisão
- Backend: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, PostgreSQL 16.
- Frontend: React + TypeScript + Vite, react-router, i18next (pt-BR e en-US desde a fundação), CSS próprio com design tokens. Componentes de terceiros (shadcn/TanStack Table/React Flow) só quando um módulo precisar, após checagem de licença.
- Execução local: `docker compose` (Docker Desktop no Windows). Versões pinadas em lockfiles.
- Sem microserviços, Kubernetes, fila ou graph DB na v0.3.

## Consequências
Dependências de terceiros passam a existir; CI roda SCA e secrets scanning do próprio código. Licenças: todas as dependências iniciais são MIT/BSD/Apache-2.0 ou PostgreSQL License (verificar a cada adição).
