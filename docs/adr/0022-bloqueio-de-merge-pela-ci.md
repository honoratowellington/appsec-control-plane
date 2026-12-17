# ADR-0022 Bloqueio de merge pela CI do cliente
**Estado:** Aceita. **Data:** 2026-12-17. Antecipa parte da v0.5 prevista nos ADRs 0013 e 0017.

## Contexto
As políticas da v0.3 só eram registradas (modo monitor). O cliente quer que Critical e High novos parem o merge. A integração direta com o GitHub (App, Checks API) continua na v0.4 e o ADR-0008 proíbe que resultado importado **libere** merge. Faltava um jeito de **bloquear** sem guardar credencial do SCM e sem mudar configuração do cliente.

## Decisão
- **Modo por regra.** Cada regra de módulo tem `mode`: `monitor` (padrão, só aponta) ou `enforce` (bloqueia). `enforce` é aceito só onde um scanner alimenta o módulo (`sast`, `sca`, `secrets`, `iac`). Em `container` continua recusado com `enforcement_unavailable`, porque uma regra que nunca encontra nada daria falsa sensação de proteção. Ligar o bloqueio pede confirmação explícita na tela e fica na auditoria (`policy.version`, campo `enforced`).
- **Check na CI do cliente.** No `pull_request`, o mesmo workflow roda os scanners e envia cada SARIF para `POST /v1/ingest/gate?branch=<branch alvo>&commit=<sha>`, com o mesmo token de envio. A resposta traz `decision` (`pass` ou `block`), os itens selecionados e um resumo em texto. O passo termina com erro quando a decisão é `block`. O cliente marca o check `scan` como obrigatório na proteção da branch e o GitHub impede o merge. A plataforma não altera nenhuma configuração do repositório.
- **Avaliação.** Para cada resultado do relatório, vale a política efetiva do repositório (ativo > sistema > organização, ADR-0017), uma vez por sistema ligado ao repositório. A regra seleciona o resultado se o módulo bate, a severidade está na seleção exata (somente High não inclui Critical) e a branch alvo casa com um dos padrões (`*` é o único curinga). Risco aceito e falso positivo nunca contam. Com linha de base `differential`, o que já está aberto na branch padrão não bloqueia (dívida antiga não trava todo PR); um achado corrigido que volta conta de novo. Com `all_findings`, tudo conta. Se um sistema bloqueia e outro só monitora, vale o mais rígido, e o item informa qual sistema bloqueou.
- **Só pode endurecer.** `pass` não é autorização: a resposta mantém `merge_authorization: "disabled"` (ADR-0008). O relatório vem da CI do cliente e não é atestado; quem controla a CI pode pular o passo. O bloqueio protege contra erro e descuido do time, não contra quem administra o repositório.
- **PR não muda a visão da branch padrão.** O check não cria, corrige nem reabre achados. Cada avaliação vira uma linha em `gate_check` (append-only, RLS por organização, só metadados dos itens, no máximo 50 por relatório). Bloqueios também entram na auditoria (`code.gate_block`). A tela Análise de código lista os últimos checks.
- **Falha fechada.** Se a plataforma estiver fora do ar ou o token for inválido, o `curl` falha e o check falha. O cliente pode trocar isso por `continue-on-error` se preferir falhar aberto, sabendo o risco.

## Consequências
- PRs de forks não recebem segredos no GitHub Actions; nesses casos o check falha por falta de token. Repositórios que aceitam forks precisam decidir entre exigir o check e aceitar esses PRs manualmente.
- O check usa a mesma severidade que o scanner envia. Uma regra Semgrep marcada como `error` vira High (mapeamento em `acp/sarif.py`).
- Quando a v0.4 trouxer o GitHub App, o resultado pode virar um check run nosso, com anotações no diff, e a avaliação continua a mesma.
