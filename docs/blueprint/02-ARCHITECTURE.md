# Architecture Design | 1.0
## Decisões candidatas (ADR)
ADR-01: monólito modular Python/FastAPI + PostgreSQL; React/TypeScript com design system e i18n. Queue durável e workers isolados separados. Não antecipar microserviços, Kubernetes ou graph DB; avaliar quando demanda justificar. ADR-02: OIDC gerenciado, MFA, sessões seguras e autorização server-side, sem IdP próprio. ADR-03: separar control plane (autorização, política, dados), execution plane (workers de análise restritos), intelligence plane (IA opcional, somente assistência). ADR-04: integração por adaptadores e contratos versionados; GitHub primeiro. ADR-05: Postgres com tenant_id, RLS default deny, papéis sem bypass RLS; teste cruzado incluindo jobs, caches, exports e objetos. ADR-06: eventos de domínio append-only com retenção e privacy, projeções transacionais; outbox/inbox para entregas pelo menos uma vez; não prometer exactly-once externo. ADR-07: identidade estável e escopo explícito; evidência de correção independente de ticket. ADR-08: evidência gerada por origem confiável; resultados importados não liberam merge. ADR-09: preço/entitlement versionado, ledger auditável. ADR-10: sem saída de dados para IA por padrão; consentimento, isolamento e controles de egress.

## Fluxo lógico
```mermaid
flowchart LR
 U[Customer portal] --> A[API / OIDC / RBAC]
 O[Owner console separado] --> A
 C[Consultant workspace] --> A
 G[SCM / ticket / cloud] --> I[Verified event ingress]
 I --> Q[Durable queue]
 A --> DB[(Postgres RLS / outbox)]
 Q --> W[Isolated read-only workers]
 W --> E[Evidence normalization]
 E --> DB
 E --> S[(Encrypted object store)]
 DB --> P[Deterministic policy and lifecycle]
 P --> Q
 Q --> G
 DB --> AI[Optional redacted advisory AI]
```

## Entidades e restrições (modelo lógico, não migração)
| Entidade | Chaves/relacionamentos | Invariantes |
|---|---|---|
| tenant, membership, role_grant | tenant + subject + scope | RBAC por ação e escopo, MFA; nenhum owner global de dados |
| integration, external_asset | tenant + provider + installation + external_id | identidade externa estável; revogação e cobertura |
| system, asset, system_asset | tenant + UUID, M:N | vínculos versionados, sem duplicação global |
| branch_scope, revision | asset + ref + SHA/digest | destino e revisão imutáveis por avaliação |
| scan_job, scan_result, coverage | tenant + scope + module + revision | estado, versão scanner/rules/advisory, freshness, conclusão |
| evidence | tenant + object_id + digest | origem, integridade, retenção, minimização, redaction |
| finding, observation | tenant + stable fingerprint, finding + scan | fingerprints específicos por módulo e histórico de equivalência |
| finding_event, disposition | finding + sequence, request/approval | estado técnico independente de tratamento, aprovação e escopo |
| baseline, baseline_entry | scope + revision + policy_version | onboarding imutável, operacional comparável, ratchet auditado |
| policy, policy_version, decision | scope + version + revision | seleção exata de severidades, base de severidade, precedência |
| remediation_task, task_finding, ticket_link | M:N opcional; principal único por finding | vínculo por ID externo estável, histórico, sincronização idempotente |
| event_inbox, event_outbox | tenant + source + event_id | dedup, retry, DLQ, reconciliação |
| metric_snapshot | tenant + metric_version + cohort + window | fonte e drilldown, unidades e denominadores |
| assessment, control, evidence_link | tenant + framework_version + scope | aplicabilidade, cobertura, avaliação, evidências |
| usage_day, price_version, invoice_line | tenant + date + logical_asset | ausência não é zero, peso e preço vigentes, cálculo reproduzível |
| service_contract, time_entry, approval | tenant + consultant + scope | horas aprovadas, acesso independente e temporário |

## Interfaces e confiança
API interna versão /v1: organizations, systems, assets, integrations, findings, dispositions, approvals, policies, scans, tasks, metrics, billing, services, docs. Identidade do tenant derivada de sessão e membership; IDs do usuário nunca autorizam por si. Validar schema, limites, paginação, idempotency key em mutações repetíveis, concurrency version, logs sem segredos. Webhooks autenticar origem, dedup e escopo da instalação; eventos fora de ordem conciliados com estado do provedor. Conector GitHub App usa tokens curtos e privilégios mínimos; confirmar autorização, capacidades do plano e required checks efetivos. Configuração de proteção somente com ação administrativa autorizada. Publicação de check vinculada à revisão exata e versão da política, erro/pending/stale não equivale a sucesso. Nenhum exemplo executa contra provedor real.

## Segurança, operação e privacidade
Isolamento do worker, sem execução de código de repo não confiável, sem Docker socket, sem comandos arbitrários, mounts read-only, quotas, timeout, egress controlado, escopo autorizado. Artefatos com digest e procedência verificada; ingress não confiável não aprova merge. Tratar secrets com redaction antes de persistir. Rate limits por usuário/tenant/IP/contexto, CSRF/CSP, TLS, secrets manager/KMS, backups e restore testado, observabilidade por correlação, WAF/DDOS e backpressure, auditoria de acessos privilegiados. Proteção de dados: DPA, papéis, retenção, exclusão/exportação, suboperadores e jurisdição a definir com jurídico. Sem declarar compliance/certificação. Benchmark em pipeline estatístico separado; limiar, supressão e controle de inferência. IA sem instruções executáveis vindas de repo/relatório, sem acesso a credenciais, ferramentas de escrita ou capacidade de aprovar gate; testar prompt injection e fuga de dados defensivamente.

## Threat model resumido (STRIDE)
Spoofing: identidade/webhooks falsos → OIDC, assinatura e binding. Tampering: resultados falsificados e alteração de política → origem verificada, versões, trilha. Repudiation: exceção negada → auditoria com identidade e timestamps. Information disclosure: tenant escape, secrets e IA → RLS, escopo e minimização. DoS: scans/eventos em massa → quota, fila e limite de custo. Elevation: suporte/owner ou dev aprovando exceção → segregação e JIT. Validar controles com testes negativos independentes; este documento não é auditoria.

## Migração e release
v0.2 SQLite e HTTP Basic são apenas laboratório; preservar cópia antes da migração, importador versionado e dry-run, não migrar credenciais de demo para produção. Fase 0.3: identidade, tenant, UX, sistemas, modelo e docs; 0.4: integração e avaliação confiável; 0.5: baseline, gate e governance; 0.6: remediação, métricas, serviços; 0.7: inteligência e maturidade; 0.8: cloud/dinâmico e metering ampliado; 1.0: gates de segurança, disponibilidade, restore, suporte, legal e cobrança aprovados. Não habilitar funcionalidade incompleta por feature flag padrão. Dependências e versões a fixar após avaliação técnica/licença.
