# ADR-0018 Busca global, diálogos e verificação de frontend
**Estado:** Aceita (M4). **Data:** 2026-12-15.

## Contexto
O M4 pede busca global com escopo (UX-04), Help Center (DOC-01..04), diálogos acessíveis e verificação em 390 a 3440 px com teclado e axe. Os marcos anteriores usavam `window.confirm/prompt` e uma verificação de navegador fora do repositório.

## Decisão
- **Busca global no servidor para dados, no cliente para páginas.** `GET /v1/orgs/{org}/search?q=` (2 a 100 caracteres, até 8 por tipo) aplica o mesmo escopo das listas: Desenvolvedor só encontra sistemas atribuídos e seus ativos; Faturamento recebe 403 e a interface busca só páginas. Curingas `%` e `_` são tratados como texto. Atalhos: Ctrl+K e `/`. Debounce de 250 ms.
- **Diálogos próprios sobre `<dialog>` nativo** (modal, foco preso, Esc cancela, foco volta ao gatilho). Ações destrutivas abrem com o foco em Cancelar. `window.confirm/prompt/alert` não são mais usados.
- **Help Center com conteúdo versionado no código** (texto puro, nunca HTML), em PT-BR e EN-US, descrevendo só o que existe; o planejado aparece como planejado com a versão. Guias por papel e busca local.
- **Primeiros passos a partir de dados reais**: cada etapa vem da API; se a leitura falha, a etapa aparece como indisponível, nunca como feita.
- **E2E no repositório e no CI**: Playwright + axe-core (WCAG 2.1 A/AA) em 390, 1366, 1920, 2560 e 3440 px, mais o fluxo completo de administrador e desenvolvedor. O harness `api/tests/e2e_server.py` usa a API real, um PostgreSQL descartável e o IdP simulado dos testes; recusa iniciar sem `ACP_E2E=1` e só escuta em 127.0.0.1.
- Regiões com rolagem horizontal (tabelas) são focáveis e rotuladas, para leitura por teclado.

## Consequências
O IdP simulado aprova qualquer identidade sintética: nunca deve ser empacotado nem exposto. Login real com Keycloak continua sem teste automatizado. Contraste em modo escuro não é verificado pelo axe no CI (só o tema claro é renderizado no Chromium headless padrão).
