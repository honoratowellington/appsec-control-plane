# AppSec Control Plane — v0.2.0 (local security-hardening release)

**Piloto local, não SaaS de produção.** Centraliza avaliações AppSec e resultados indicativos de políticas. Nome provisório; nenhuma licença própria definida. Não exponha a porta na internet ou ingira dados reais de clientes.

## Executar

Python 3.11+; runtime sem dependências Python de terceiros. Abra a pasta do projeto no terminal:

```bash
python -m app.setup_local
python -m app.setup_local --serve
```

Acesse http://127.0.0.1:8080, usuário `demo`, senha gerada no primeiro comando. Em **Gerenciar projeto e credencial CI**, crie um projeto; importe `examples/block.json`, `examples/pass.json` e `examples/incomplete.json`. São fixtures sintéticas. Nenhuma origem foi atestada. Proteja `.env` e `data/` e não faça commit. Prefira uma instalação nova; não foi testada migração completa de um banco v0.1 com dados existentes. Tokens CI antigos não funcionam.

Alternativa (Docker não executado no QA): `python -m app.setup_local`, `docker compose up --build`. A porta é publicada apenas em loopback; não exponha diretamente o container nem altere o bind. A imagem base ainda precisa de digest verificado e scan antes de distribuir.

## Implementado

- Console responsivo em português, busca, filtros por severidade/módulo, paginação, exportação semanal e trilha de auditoria.
- API JSON, SQLite, isolamento lógico por tenant, autenticação Basic local com senha aleatória e tokens CI por projeto, armazenados como hash e rotacionáveis.
- Ingestão Trivy JSON v2 e SARIF 2.1.0 com validação estrutural parcial; normalização de CVE/CWE e deduplicação. Nenhum scanner incluído ou executado.
- Política determinística: `policy_result` avalia os findings (`PASS`/`BLOCK`); decisão externa `UNVERIFIED` ou `BLOCK`, `verified=false`, `merge_authorized=false`. Nenhuma importação pode autorizar merge. Relatórios vazios não provam cobertura.
- Limites locais (2 MB por bundle, 5.000 findings, 100 projetos, 100 scans por projeto e 500 por workspace), limite de threads e de falhas de autenticação. Sem garantia contra DoS distribuído; veja SECURITY.md.

## Testes

```bash
python -m unittest discover -s tests -v
python -m compileall -q app
node --check app/ui.js
python -m app.ci examples/pass.json
python -m app.ci examples/block.json
python -m app.ci examples/incomplete.json
```

CLI: 1 = bloqueio; 2 = não verificado/erro; 0 apenas com `--allow-unverified-local` em demonstração offline. **Não configurar como required check de produção.** O E2E opcional requer Playwright e Chromium instalados em ambiente separado: `python -m tests.browser_qa`. Configure `CHROMIUM_PATH` se necessário. O teste real de navegação não pôde executar no ambiente de entrega devido a bloqueio administrativo do navegador; ver `docs/QA.md`.

## API local

| Método | Endpoint | Papel |
|---|---|---|
| GET | /health | público local |
| GET, POST | /api/projects | admin |
| POST | /api/projects/ID/token | admin, rotação |
| GET | /api/scans?project=ID | admin |
| POST | /api/scans | admin ou token CI vinculado ao projeto |
| GET | /api/scans/ID | admin |
| GET | /api/weekly | admin |
| GET | /api/audit | admin |

POST administrativo exige Origin exata do servidor local e JSON. Ingestão CI exige SHA hexadecimal de 40/64 caracteres, mas SHA informado não é atestação. Token exibido uma vez na rotação, não em endpoints GET. `APPSEC_TENANTS` aceita `{"demo":{"password":"<senha aleatória>"}}`. `APPSEC_URL` do CLI só aceita HTTP loopback; a publicação é apenas para laboratório, não libera merge.

## Próximas versões

1. Runner confiável e isolado, scanner real, cobertura atestada, artefatos assinados e commit imutável.
2. GitHub App, GitLab e checks protegidos, exceções auditadas, fail-closed e merge queue.
3. OIDC/MFA, RBAC, Postgres RLS, TLS, filas, storage, quotas, observabilidade, backup/restore, política LGPD.
4. Cloud read-only, SCA/IaC/secrets/SAST/DAST, SBOM, CWE/CVE/OWASP versionados, AI copilot, serviço semanal e billing.

Mantenha o repositório privado. `git init -b main`, `git add .`, `git commit -m "release: local hardening v0.2.0"`. Revise arquivos ignorados antes de configurar remote e push. Nenhum repositório remoto foi criado.

- [Visão do produto (histórico e roadmap)](docs/PRODUCT.md)
- [Revisão de segurança e threat model](docs/SECURITY_REVIEW.md)
- [QA e evidências](docs/QA.md)
- [Prompt de engenharia e release](docs/ENGINEERING_PROMPT.md)
- [Limites de segurança](SECURITY.md)
