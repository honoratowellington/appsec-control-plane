# Security review — v0.1.0 → v0.2.0

## Escopo e método

Revisão manual dos 24 arquivos do ZIP v0.1 (Python, JS, HTML/CSS, Docker, CI, exemplos, documentação e arquivos de configuração). Triagem por impacto no piloto e na arquitetura de produção. PoCs locais com fixtures sintéticas, sem targets externos. OWASP ASVS 5.0.0 e OWASP API Security Top 10 2023 como referências de controles, não checklist completo nem certificação. CWE são classificações aproximadas, não CVEs atribuídos ao produto. A severidade é qualitativa; não foram inventados escores CVSS.

## Triagem

| ID / prioridade | Componente da versão anterior | Causa e impacto | Correção v0.2 / evidência |
|---|---|---|---|
| ACP-01 crítica para integração de merge | `app/normalize.py:bundle`, `app/ci.py:main`, `app/server.py` | `completed` auto-declarado e relatório vazio permitiam PASS e exit 0, sem evidência de scanner. CWE-345. | Resultado de política separado de decisão: BLOCK ou UNVERIFIED; merge_authorized=false; CLI retorna 2 para resultado limpo não atestado por padrão. PoC reproduzida no original e regressão aprovada. Atestação de origem permanece bloqueador. |
| ACP-02 alta | `app/server.py:auth`, POST /api/scans | Token CI abrangia todos os projetos do tenant. CWE-863/API5. | Token aleatório vinculado ao projeto, hash SHA-256, rotação e rechecagem dentro da transação; teste cross-project, cross-tenant, token antigo e SHA. Sem TTL; produção pendente. |
| ACP-03 alta | `app/normalize.py:sarif,trivy` | SARIF sem results era tratado como zero findings; seções Trivy falsas/vazias de tipo inválido podiam ser ignoradas, status IaC desconhecido suprimido. CWE-20. | Campos estruturais e schema mais estritos; status desconhecido rejeitado; regressões. Não é validação integral dos schemas upstream. |
| ACP-04 média | `app/normalize.py:finding` | Truncamento antes de hash gerava colisão lógica em caminhos distintos. CWE-20. | Hash da representação JSON completa antes de truncar valores de exibição. PoC original reproduzida e regressão aprovada; não garante equivalência semântica cross-tool. |
| ACP-05 média | `app/server.py:dispatch,body` | Origin ausente aceita em mutações Basic; Host controlava origin esperado, sem allowlist. CWE-352 / configuração. | Origin obrigatória e exata, allowlist loopback, Fetch Metadata quando presente; testes negativos. Não substitui CSRF/session controls em produção. |
| ACP-06 média | `app/server.py:body,db,dispatch` | JSON ambíguo e valores não finitos, ausência de limites de threads/objetos persistidos, conexões sem fechamento explícito e consulta semanal mantinha findings de todos os scans. CWE-20/400, API4. | JSON estrito, framing, body 2 MB, quotas, 12 threads, timeout por operação, fechamento de DB e agregação mais enxuta. Testes de limites e JSON; stress/slowloris e carga não executados. |
| ACP-07 média | `app/ui.js` | Requisições sobrepostas podiam apresentar dados do scan anterior com projeto recém-selecionado; renderização de todos os findings. CWE-362 (integridade da apresentação). | Serialização de operações, desabilitação de controles, limpeza de estado anterior, 25 itens/página; inspeção de código e QA offline de paginação. E2E real bloqueado. |
| ACP-08 média | `app/ci.py` | Validação por prefixo de URL e proxy ambiental; risco de encaminhar token a endpoint não pretendido. CWE-918/20 (risco de configuração cliente). | Restrição a HTTP loopback, parsing estruturado, sem userinfo/query/path/fragment, sem redirecionamento/proxy; ainda não existe publicação remota de produção. Revisão estática; sem SSRF remoto. |
| ACP-09 baixa | `app/server.py`, `compose.yaml`, `setup_local.py` | Banner, headers incompletos, bind configurável, permissões locais e recursos de container. | Headers adicionais, loopback explícito, container opt-in, arquivos novos 0600 POSIX, limits de container. Headers testados; Docker não executado. |
| ACP-10 informativa | `app/ui.js`, SQL | Já usava textContent e parâmetros SQL; sem evidência de XSS/SQLi no fluxo revisado. | Preservados; regressão SQL real no backend e renderização literal XSS offline. Não equivale a pentest completo. |

## Threat model resumido

Ativos: findings e caminhos privados, token CI, política, identidade de tenant, evidências e audit. Fronteiras: navegador→API local, runner→ingestão, API→SQLite, futura SCM/cloud→gateway/runner. Atores: usuário de outro tenant, runner comprometido, colaborador que controla PR, relatório malicioso, operador local e atacante de rede. Controles essenciais: identidade e escopo, validação de origem/esquema, decisão determinística independente, least privilege, proteção de credenciais, segregação de dados e disponibilidade.

## Riscos residuais / bloqueadores de produção (P0/P1)

- P0: OIDC/MFA, RBAC individual, tokens curtos e revogação, TLS, framework HTTP endurecido e gateway; segredos locais e DB sem criptografia; isolamento lógico sem RLS. Admin local e host são confiáveis.
- P0: runner real e atestado; assinatura, proveniência, freshness, SHA/merge queue verificados; política versionada e independente de PR; não confiar em conteúdo de repositório. Gate remoto desabilitado intencionalmente.
- P0: quotas de bytes e retenção/deleção, rate limit distribuído, deadline absoluta, isolamento do parser/worker, filas e testes de concorrência/recuperação. Limites atuais não impedem consumo abusivo por identidade válida. Audit local não é append-only e não cobre todos os eventos de autenticação/negação. Telemetria e alarmes ausentes.
- P0: scan independente SAST/SCA/secrets/IaC, SBOM, licença/digest de imagem, DAST autorizado, revisão de dependências e E2E real. Não foi executado neste ambiente; nenhum resultado de ferramenta foi inventado.
- P1: classificação OWASP versionada e verificável, lifecycle de findings, regras de exceção/baseline, cloud connectors e onboarding, privacidade/LGPD/DPA, billing e observabilidade. Não são funcionalidades existentes.
- P1: validar Windows/Docker, migração da v0.1, compatibilidade com relatórios reais dos scanners, acessibilidade WCAG e outros navegadores, documentação de operação e testes de performance.

## Referências

- OWASP ASVS 5.0.0: https://asvs.owasp.org/
- OWASP API Security Top 10 2023: https://owasp.org/projects/api-security-project/
- OWASP ASVS logging/errors: https://github.com/OWASP/ASVS/blob/master/5.0/en/0x25-V16-Security-Logging-and-Error-Handling.md
