# QA e evidências — v0.2.0

Ambiente Linux, Python 3.13, Node 22, Chromium/Playwright disponíveis. Fixtures sintéticas. Não foi utilizado ambiente externo, dados de clientes ou scanner ofensivo.

## Resultados

| Verificação | Status |
|---|---|
| Python unittest (política, CLI, HTTP real com SQLite temporário) | 23/23 aprovados |
| Python compileall | aprovado |
| Node --check app/ui.js | aprovado |
| PoC local da v0.1: relatório vazio exit 0; caminho truncado mesma fingerprint; SARIF sem results PASS | 3 comportamentos reproduzidos |
| Regressão v0.2: vazio UNVERIFIED/exit 2; fingerprints distintas; SARIF sem results rejeitado | aprovada |
| Renderização offline Chromium com código real de UI e API mock | aprovada, 1440px e 390px |
| Filtro severidade; DOM XSS literal; paginação 25/5; largura mobile | aprovados offline |
| E2E com navegador e API real | bloqueado por ERR_BLOCKED_BY_ADMINISTRATOR ao navegar para localhost; nenhum fluxo E2E concluído |
| Docker build/compose, GitHub Actions remoto, scanners reais, SAST/SCA/IaC/secrets externos, teste de carga, ASVS completo, revisão independente | não executados |

`python -m unittest discover -s tests -v` executa testes reais em loopback. `python -m tests.visual_qa` usa HTML/CSS/JS reais incorporados em documento offline e respostas mock, não prova integridade HTTP, CSP em runtime ou autenticação no browser. `python -m tests.browser_qa` contém o roteiro E2E para executar em máquina autorizada com Playwright/Chromium. Configure CHROMIUM_PATH; instalação e versões do ambiente QA devem ser gerenciadas separadamente, não são dependências de runtime. Os screenshots são sintéticos. `QA_SCREENSHOT` e `QA_MOBILE_SCREENSHOT` definem caminhos de saída.

## PoC reproduzida, antes/depois

- Original `python -m app.ci examples/pass.json` retornou PASS e exit 0. Revisado retorna UNVERIFIED, policy_result PASS, verified=false, merge_authorized=false e exit 2. `--allow-unverified-local` é demonstração explícita, não um required check.
- Original: dois locais com os mesmos primeiros 250 caracteres tinham fingerprint igual. Revisado: hashes distintos.
- Original: remover `results` do SARIF sintético resultava PASS. Revisado: ValueError e erro seguro na ingestão.

## Release decision

**Aprovado somente como piloto local de avaliação**, com QA parcial. Não aprovado para clientes ou gate de merge real. Antes de produção, fechar bloqueadores de SECURITY_REVIEW.md e obter teste independente. Antes de tornar público, rever titularidade/licença e configurar SECURITY contact. Nenhum push remoto realizado.
