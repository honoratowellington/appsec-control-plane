# Business Rules | 1.0

## BR-01 — Identidade e estado
Finding é ocorrência persistente de uma fraqueza em escopo definido, não cada alerta de scan. Fingerprint por módulo (regra + localização semântica; pacote + identidade de componente + advisory; recurso + controle; secret redigido), tenant e escopo. Não presumir equivalência quando incerta; revisão auditada, merge/split preservam histórico. CVE não é identidade universal. Observações são imutáveis, associadas a execução, versão e evidência. Estado técnico (present/fixed/unverified), validação (pending/confirmed/false_positive), tratamento (remediate/accepted/mitigated/by_design/not_applicable), classe temporal (legacy/new/worsened/reintroduced/disclosed/detected/unknown), cobertura, exceção e ticket são independentes. Reabertura incrementa episódio, preserva first_seen.

## BR-02 — Baseline
Baseline de onboarding versionado por ativo, branch, commit, módulo e versão de fonte; só registrar como legado após avaliação aplicável conclusiva. Escopo incompleto = unknown. Operational baseline compara candidato e destino sob condições comparáveis; classificar alteração causal, não só data/linhas. Novo risco em código antigo pode decorrer de PR; advisory recém-divulgado e regra nova não imputam culpa. Renovar referência operacional sem promover automaticamente novos riscos ao conjunto legado. Ratchet remove tolerância de finding corrigido verificado; reaparecimento é regressão. Reset excepcional com aprovação, justificativa, diff e versão; não altera história. Repo renomeado/recriado exige reconciliação; nenhum reset silencioso.

## BR-03 — Gate
1. Resolver tenant/ativo/branch destino e policy_version. Herança proposta: organização → sistema → repo → branch; múltiplos sistemas conflitantes exigem resolução explícita, não escolher regra mais permissiva. Override menos restritivo requer aprovação. Branch fora do escopo ou monitor: informar decisão hipotética; nunca contar bloqueio real.
2. Validar commit/revisão, origem, cobertura aplicável, integridade, validade temporal, ruleset e módulos obrigatórios. PENDING/ERROR/STALE/UNVERIFIED não são PASS. N/A apenas com regra justificada.
3. Classificar novo/agravado/reintroduzido versus legado conforme política. Unknown causalidade pede revisão, não liberação automática. Default proposto new+worsened+reintroduced; opção all e monitor.
4. Aplicar severidade selecionada exata por módulo (Critical only, High only, ambos; nenhum = monitor para módulo). High only alerta por não bloquear Critical. Severidade original default; effective ou max como opção autorizada e versionada. Nenhum downgrade altera fonte.
5. Considerar apenas decisão de tratamento/exceção aprovada, vigente, escopo exato e contexto equivalente; exceção não substitui avaliação obrigatória. Emergency bypass por PR/revisão/branch com validade, aprovação independente e justificativa. Não permitir IA aprovar.
6. Agregar resultados; um bloqueante não dispensado impede PASS. Registrar decisão e evidências, publicar check confiável, confirmar enforcement do provedor. Monitorar bypass externo, direct push e drift. Gate impede merge somente se required check realmente aplicado; não confundir check falho com bloqueio real.

## BR-04 — Scan e cobertura
Avaliação completa recorrente a cada 24h no escopo cadastrado, PR em cada nova revisão, eventos de novas CVEs, reteste e discovery. Agendamento com fuso, jitter dentro da janela e retry. Reaproveitamento somente se mesma revisão, configuração, bases de conhecimento e validade comprovadas; exibir reuso e não mascarar execução perdida. DAST separado, escopo autorizado e supervisão; sem testes ativos automáticos nesta fase. Cobertura por módulo/ativo/branch, last_valid_scan e falhas; falta de dados nunca é ausência de risco.

## BR-05 — Ticket e reteste
1:1 finding ↔ ticket principal por default. Agrupamento explícito pode associar vários findings a uma tarefa, sem remover identidade individual. Idempotência por tenant/finding/destination; conservar ID remoto mesmo que chave/nome mude. Fechamento externo marca awaiting_retest e não fixed. Reteste conclusivo comparável no escopo/revisão relevante: presente → reabrir mesmo ticket se workflow permite; fix comprovado → concluir; inconclusivo → pendente e alerta. Agrupado só fecha como corrigido se todos comprovados; disposições diferentes registradas separadamente. Falha de integração tem fila/estado, não simular sucesso. Excluído → alerta e recriação somente conforme autorização; tombstone do vínculo antigo. Reabertura por regressão conserva first_seen e separa novo episódio. Loop prevention por correlation ID e conciliação periódica. Não fechar finding por evento do ticket.

## BR-06 — Disposições
Solicitante descreve motivo, evidência, escopo e validade/reavaliação. AppSec independente valida falso positivo, by design, não aplicável, mitigação e reclassificação; business owner aprova aceitação de risco residual. Dev não autoaprova. Não permitir escalada de privilégio por Admin sem registro e política. False positive: detector errado. By design: comportamento previsto e requisito de segurança não violado. Not applicable: contexto torna fraqueza inaplicável. Accepted: risco real permanece. Mitigated: controle compensatório e residual. Snooze: adiamento de tratamento sem declarar correção; não dispensa gate por si. Override: severidade contextual, fonte imutável, histórico. Aprovação com validade/condição; aceitação/bypass sempre expiram; falso positivo pode persistir enquanto evidências válidas. Revogar ou revalidar após mudança relevante; voltar ao fluxo quando expirar. Operações em massa com preview e aprovação adicional. SLA não reseta por rescan/reassign; pausa somente política explícita, relatada separadamente. Nunca suprimir obrigações legais por regra de negócio.

## BR-07 — Correção e perda de cobertura
Fixed exige evidência válida de que ocorrência não existe no escopo técnico originalmente afetado; para risco em produção requer correspondência com artefato/ambiente implantado. Arquivo/dependência removido pode ser fix se ausência e caminho de execução verificados. Repo apagado, conexão revogada, scanner falhou ou filtro mudou → perda de cobertura/unverified, sem fix. Desativação comprovada → redução por retirada de ativo, não fix. Não apagar histórico por remoção operacional; retenção legal/contratual e direitos de titular tratados separadamente.

## BR-08 — Métricas (dicionário mínimo)
Todos por janela [início,fim), timezone exibido, tenant, escopo, versão de definição e drilldown. Sem denominador → N/A. Não somar sobreposição de sistemas.
| Indicador | Numerador/denominador e regra |
|---|---|
| PRs bloqueados | PRs únicos com evidência de required check aplicado e impedimento no período |
| Findings bloqueantes | ocorrências distintas associadas a decisão de bloqueio efetiva, não reexecuções |
| Prevenção verificada | ocorrência introduzida cujo PR comprovadamente não incorporou o risco ao destino (fix validado ou abandono verificado e sem incorporação correlata); separar abandono e fix, não contar bypass |
| Correções verificadas | episódios com transição present→fixed comprovada; exibir ocorrências únicas também |
| Recorrência | episódios de reintrodução / coorte de findings corrigidos elegíveis, janela definida |
| Redução legado | episódios legados iniciais corrigidos verificados / conjunto inicial elegível; retirar ativos e FP em colunas próprias |
| Bypass rate | PRs bloqueados com bypass na mesma coorte / PRs bloqueados |
| Cobertura | escopos módulo-ativo-branch aplicáveis com evidência válida <=24h / escopos aplicáveis cadastrados; desconhecido separado |
| SLA compliance | obrigações com vencimento na janela atendidas até prazo / todas obrigações vencidas na janela; política de pausas versionada |
| Tempo de remediação | mediana e p90 de first_seen/episode_open→verified_fixed; backlog não concluído separado |
| Qualidade do reteste | retestes conclusivos aprovados / conclusivos; inconclusivos à parte |
| False discovery rate | FP confirmados / (FP+TP adjudicados) em coorte; não generalizar para todos os alerts |
| Atribuição dev/squad | novos findings causalmente atribuídos / PRs únicos avaliados ×100; desconhecido, confiança e volume exibidos |
| Gate latency | p50/p95 entre solicitação válida e decisão; falhas e cancelamentos separados |
| Backlog | saldo inicial + entradas/reaberturas − saídas por motivo; riscos aceitos permanecem no estoque técnico; backlog de remediação pode excluir aceitos com reconciliação |

## BR-09 — Billing e maturidade
PWU diário = soma de ativos lógicos distintos protegidos × peso vigente. Proposta: repo 1, VM 1, host container 1, serviço container 0,5, runner 0,5, função 0,1, DB 0,5, aplicação independente 1; evitar cobrança duplicada host/serviço conforme catálogo aprovado; ambiente lógico não soma. Média de 3 meses completos = soma dos PWUs diários / dias observados contratados, ponderada por dias; dias faltantes marcam cálculo incompleto, não zero; política de estimativa/ajuste requer acordo. Novos clientes: dias desde ativação, sem cobrar pré-contrato. Pesos, moeda, impostos e preços versionados; serviço/hora independente, aprovação de extra. MRR só receita recorrente contratada, não pagamentos avulsos; caixa separado. NIST CSF: índice interno = pontos avaliados / máximo dos aplicáveis avaliados; cobertura = avaliados / aplicáveis; N/A justificado. Tiers não são nota percentual; SAMM separado. Benchmark por setor/porte/versão/cobertura, opt-in, mínimo sugerido 20, supressão e revisão privacy; sem números sintéticos apresentados como reais.
