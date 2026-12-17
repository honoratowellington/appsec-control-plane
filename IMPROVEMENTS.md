# Melhoria contínua

Backlog mantido pelos ciclos automáticos de melhoria. Prioridade: segurança/isolamento
(RLS, RBAC, OIDC) > bugs > testes faltando > performance > DX/docs. Mudanças de arquitetura,
de contratos de API, de ADRs ou do escopo do roadmap (M5+) são propostas aqui e esperam decisão.
Áreas do M5 (console do Owner, workspace do Consultor) ficam fora destes ciclos.

## Linha de base (2026-12-15, `main` em f9c529d)

- API: ruff, ruff format, mypy strict limpos; pytest 122 passando (com Postgres 16).
- Web: typecheck limpo; vitest 32 passando; `npm audit` sem vulnerabilidades.
- `pip-audit` sem vulnerabilidades conhecidas.

## Backlog

| # | Item | Área | Impacto | Esforço | Risco | Estado |
|---|---|---|---|---|---|---|
| 1 | HSTS quando servido por HTTPS | segurança (headers) | médio | baixo | baixo | feito |
| 2 | `/auth/login` sem autenticação grava uma linha em `oidc_login` por chamada e nada apaga as expiradas: crescimento ilimitado da tabela (DoS de armazenamento). Precisa de limpeza (migração + GRANT DELETE + política RLS) e/ou rate limit | segurança (OIDC) | alto | médio | médio (toca RLS/migração) | feito |
| 3 | Sessões expiradas/revogadas em `user_session` também nunca são removidas | higiene de dados | médio | médio | médio | feito (junto com o 2) |
| 4 | Cookies com prefixo `__Host-` em HTTPS (`__Host-acp_session`, `__Host-acp_csrf`) impedem sobrescrita por subdomínio | segurança (sessão) | médio | baixo | médio (muda nomes de cookie lidos pela web; ADR-0015) | feito (aprovado 2026-12-17) |
| 5 | Logout e login não geram evento de auditoria por organização | auditoria | baixo | baixo | baixo | feito (`auth.login`/`auth.logout` em cada org do membro) |
| 6 | Medir cobertura (pytest-cov / vitest coverage) na CI para impedir regressão | testes | médio | baixo | baixo (dependência dev nova, leve) | feito (API: pytest-cov, piso 90%, medido 92,6% com branches) |
| 7 | Testes unitários do `OidcClient` sem rede (issuer divergente, `azp`, nonce, alg `none`/HS256, kid desconhecido) | testes (OIDC) | médio | baixo | baixo | feito (+ exige `azp` quando há vários `aud`) |
| 9 | Transação de `org_context` só fazia commit DEPOIS da resposta (escopo padrão "request" do FastAPI para dependências com `yield`): cliente recebia 2xx mesmo se o commit falhasse, e a requisição seguinte podia não ver a linha (404 intermitente no E2E) | bug/consistência | alto | baixo | baixo | feito |
| 8 | Rate limiting de login (pendente no ADR-0015) | segurança | médio | médio | médio (decisão de infra) | feito (em memória por processo; contadores compartilhados ficam para multi-réplica) |

### UX / front (prioridade desde 2026-12-15: cliente vai testar)

| # | Item | Estado |
|---|---|---|
| U1 | Capacidades com nome e descrição traduzidos (antes: id técnico e nota em inglês) | feito |
| U2 | Visão geral com números reais do inventário, cada um com atalho para onde se age | feito |
| U3 | Identidade visual: logo (escudo), favicon, elevação dos cartões, destaque do item ativo | feito |
| U4 | axe também no modo escuro (antes não verificado, ADR-0018) | feito |
| U5 | Estados vazios com orientação e ação (sistemas, inventário, auditoria) | feito |
| U6 | Avisos de sucesso (toast acessível, `role=status`) após criar/editar | feito |
| U7 | Referências de mercado (padrões de painéis de AppSec) documentadas em `docs/ux/` | feito (`docs/ux/referencias.md`) |
| U8 | “Ativos sem sistema” na Visão geral abre o Inventário já filtrado (`?unlinked=1`) | feito |
| U9 | Estados vazios também em Auditoria e Políticas; aviso de escopo para Desenvolvedor | feito |
| U10 | Primeiros passos destacam a próxima etapa pendente como ação principal | feito |
| U11 | “Sistemas sem classificação” abre Sistemas já filtrado (`?unclassified=1`; API ganha filtro opcional `unclassified`) | feito |
| U13 | Dados de exemplo (fictícios, rotulados “Exemplo ·”) para a POC não começar vazia: só Admin, só org vazia, auditado | feito |
| U14 | Auditoria legível: ação com nome traduzido, detalhes chave/valor, autor pelo nome do membro, “Carregar eventos anteriores” e exportação CSV (com neutralização de fórmulas) | feito |
| U15 | Título da aba do navegador segue o h1 de cada página (WCAG 2.4.2) | feito |
| U16 | Exportar CSV do Inventário (filtros aplicados), helper CSV comum com proteção contra injeção de fórmulas | feito |
| U17 | Exportar CSV de Sistemas (responsáveis, criticidade, nº de ativos) | feito |
| U18 | Auditoria filtrável por tipo de ação (API: parâmetro opcional `action`, exato ou família) | PR aberto |
| U19 | “Atividade recente” na Visão geral (últimos 5 eventos, só para quem lê auditoria) | PR aberto |
| T1 | Testes do `acp.dbcheck` (diff do manifesto, invariantes de RLS, CLI): cobertura 62% → 93% | PR aberto |

## Feito

- 2026-12-15 — #1 HSTS (`max-age=31536000; includeSubDomains`) só quando `public_url` é HTTPS, com teste.
- 2026-12-15 — #9 commit antes da resposta (`Depends(org_context, scope="function")`), com teste que simula falha no commit.
- 2026-12-15 — #2/#3 limpeza limitada de `oidc_login` e `user_session` mortos a cada `/auth/login` (migração 0006, função SECURITY DEFINER; `acp_app` continua sem DELETE).
