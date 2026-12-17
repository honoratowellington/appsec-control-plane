# AppSec Control Plane

Plataforma proprietária (nome provisório) de AppSec gerenciado para startups e pequenas empresas SaaS. Repositório privado. Não publicar.

## Estado

| Componente | Pasta | Estado |
|---|---|---|
| Piloto v0.2.0 | `legacy/v0.2/` | Laboratório local (Python stdlib/SQLite). Congelado; não é produção. |
| Kit de laboratório | `legacy/lab/` | Adaptador Trivy e guias de operação. |
| Blueprint v1.0 | `docs/blueprint/` | PRD, arquitetura, regras, UX, backlog (129 requisitos `Planned`). Documentação, não implementação. |
| v0.3 Customer Foundation | `api/`, `web/`, `db/`, `infra/` | M0 a M6 concluídos; pronta para POC com as ressalvas de `docs/FECHAMENTO-v0.3.md`. Roteiro e termo da POC em `docs/poc/`. Ver também `docs/adr/`, `docs/RUNNING-WINDOWS.md` e `docs/ops/`. |
| Deploy da POC | `deploy/` | Uma VPS com `docker compose`, HTTPS, Keycloak e backup cifrado. Passo a passo em `docs/ops/DEPLOY-VPS.md`. |

Análise de código pela CI do cliente: Semgrep, Gitleaks e Trivy enviam SARIF para a plataforma, que mostra e controla as vulnerabilidades (ADR-0021, guia em `docs/integracao/ANALISE-DE-CODIGO.md`). Políticas podem bloquear o merge por um check obrigatório na CI (ADR-0022) e Métricas mostra prazos de correção, tendência e relatório. Limite de repositórios por organização definido pelo Owner (1 na POC). Integração direta com SCM e billing ainda não existem. Dados de demonstração são sintéticos e identificados como tal.
