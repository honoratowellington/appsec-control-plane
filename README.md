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

Nenhuma integração real (SCM, scanner, IdP de produção, billing) existe ainda. Dados de demonstração são sintéticos e identificados como tal.
