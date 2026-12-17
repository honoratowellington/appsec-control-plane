# ADR-0021 Análise de código pela CI do cliente, com SARIF
**Estado:** Aceita para a POC. **Data:** 2026-12-16.

## Contexto
A POC precisa mostrar vulnerabilidades no código do cliente, com todas as funcionalidades, limitada a **um repositório**. O ADR-0004 previa scanners num runner confiável na v0.4 e o ADR-0008 proíbe que resultado importado libere merge. Avaliamos dois modos:

| | **A. CI do cliente envia SARIF** | **B. Plataforma clona e escaneia** |
|---|---|---|
| Código sai do cliente | Não. Só o relatório. | Sim: clone na nossa infraestrutura. |
| Credencial guardada por nós | Token de envio, só escrita, de um repositório | Token de leitura do SCM (ou GitHub App) |
| Execução de código não confiável | Nenhuma do nosso lado | Scanners e, às vezes, build do projeto: exige sandbox, rede isolada e limpeza |
| Custo na VPS de US$ 5 | Desprezível | CPU, disco e memória por scan; Trivy baixa bases de vulnerabilidade |
| Prazo | Dias | Semanas, com revisão de segurança própria |
| Termo da POC | Muda pouco (só metadados de vulnerabilidade) | Muda muito (custódia de código-fonte) |
| Confiança no resultado | Importado, não atestado | Atestado por nós |

## Decisão
- **Modo A na POC.** A CI do cliente roda Semgrep (SAST), Gitleaks (segredos) e Trivy (dependências e IaC) e envia cada SARIF 2.1.0 para `POST /v1/ingest/sarif`. A plataforma nunca clona nem executa código. O modo B fica para depois, como runner isolado (ADR-0004), quando o produto precisar de resultado atestado para bloquear merge.
- **Token de envio por repositório.** `acp_ing_` + 256 bits aleatórios, mostrado uma vez, guardado só como SHA-256, revogável e trocável. Só serve para enviar SARIF daquele repositório: não lê nada. A rota não usa cookie nem CSRF; o token é localizado por `app.ingest_hash` (mesmo padrão das sessões) e a transação passa a valer só para a organização dele.
- **Sem código e sem segredo no banco.** O normalizador (`acp/sarif.py`) não lê `snippet` nem `contextRegion` e descarta a mensagem do scanner de segredos. O SARIF bruto não é guardado. Texto é limpo de caracteres de controle e limitado; links só `https://`. Limites: 20 MB por envio, 10 mil resultados, 20 runs.
- **Ciclo de vida por fingerprint.** Cada resultado vira um `finding` único por (repositório, fingerprint). A fingerprint usa a do scanner quando ela sobrevive a mudança de linha (Semgrep) e ignora a versão instalada em dependências. Uma análise de uma ferramenta abre os novos, reabre os corrigidos que voltaram e marca como corrigidos os que sumiram, **só para a mesma ferramenta e só na branch padrão** (envio de outra branch é recusado, para um PR não "corrigir" nada). Triagem (risco aceito, falso positivo, reabrir) exige motivo, tem versão e vai para a auditoria. Histórico em `finding_event` e `scan`, append-only por trigger.
- **Limite por organização.** `org_entitlement.max_code_repositories`, padrão 1 quando não há linha, alterado só pelo Owner (console ou contexto do migrator). O banco garante o limite com trigger sob advisory lock por organização; a API checa antes para dar erro claro (`repo_limit_reached`). Desconectar libera a vaga e mantém o histórico. Reduzir o limite não desconecta nada.
- **Mesmo isolamento de sempre.** RLS forçada em todas as tabelas novas, triggers de mesma organização, escopo de Desenvolvedor pelos sistemas atribuídos. O Owner vê só contagens (`org_usage`).
- **Merge continua desabilitado.** Resultado importado é evidência para priorizar, nunca para liberar ou bloquear merge (ADR-0008).

## Consequências
- O cliente precisa colar um workflow e um segredo na CI. A tela gera o workflow pronto e há envio manual de SARIF para quem quer ver antes de mexer na CI.
- Um cliente mal-intencionado pode enviar SARIF falso para a própria organização. Isso só afeta os dados dele e é a razão de o resultado não ser atestado.
- Rodar as regras do Semgrep Registry dentro da CI do cliente é uso do próprio cliente. Antes de oferecer regras nossas ou rodar scanners na nossa infraestrutura (modo B), revisar licenças (Semgrep Rules License, Trivy Apache-2.0, Gitleaks MIT) e cadeia de suprimentos (ADR-0004). Imagens dos scanners estão fixadas por versão; o guia recomenda fixar por digest, sobretudo depois do incidente de cadeia de suprimentos do Trivy em 2026 (CVE-2026-33634).
- Integração direta com GitHub (App, checks, comentários em PR) continua na v0.4.
