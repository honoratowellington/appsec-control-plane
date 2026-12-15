> Histórico da visão v0.1. O estado atual e as restrições de gate v0.2 estão no README e SECURITY.md; os módulos/planos abaixo são roadmap, não entregas comerciais.

# Product blueprint — AppSec Control Plane

## Vision and ICP

ASP/ASPM control plane with AppSec-as-a-Service for SMBs and mid-market teams that have Git repositories, cloud and engineering teams but lack a dedicated AppSec program. Start with PR gates and actionable remediation; grow into multi-cloud posture. Orca is an inspiration for onboarding, not a claim of equivalent agentless CNAPP coverage. Competitive moat: normalized asset graph, policy-as-code, evidence lifecycle, low-friction onboarding, and human weekly remediation review in Portuguese. Avoid competing on raw finding count.

## Product modules and backlog

| Module | Engine / direction | v0.1 status | Acceptance for production |
|---|---|---|---|
| SAST | Bandit for Python; SARIF adapters; own reviewed rules | SARIF ingestion only | language/coverage matrix; precision validation |
| SCA | Trivy, OSV-Scanner | Trivy JSON ingestion | lockfile evidence, transitive path, fix version, fresh DB |
| IaC | Trivy, Checkov | Trivy JSON ingestion | Terraform/K8s/CloudFormation coverage, policy IDs |
| Secrets | Trivy, Gitleaks CLI | Trivy JSON ingestion | redact before transfer; rotation workflows; history coverage |
| Container/SBOM | Trivy, Syft/CycloneDX | Container JSON adapter | immutable image digest, signed SBOM and provenance |
| DAST/API | ZAP passive/baseline; explicit authorized scope | generic SARIF import only | safe scheduled scans, verified targets, approval for active testing |
| CSPM | Prowler, native cloud findings | generic SARIF import only | read-only AWS/GCP/Azure connector and inventory |
| OSS licenses | Trivy, SBOM license data | basic ingestion | SPDX normalization, policy, exception workflow |
| Taxonomy | CVE, CWE, OWASP, EPSS/KEV | CVE/CWE extraction | versioned OWASP Top 10 Web/API mappings with provenance, CVSS vector, enrichment cache |
| PR/MR gate | GitHub checks/rulesets, GitLab pipeline | CLI + guides | verified checks on exact commit, baseline, audit, exceptions |
| Findings lifecycle | dedup, ownership, SLA, retest | scan-level dedup, history | open/resolved/reopened/accepted, stable fingerprints, ticketing |
| AppSec weekly | dashboard + analyst | 7-day JSON summary | trend, SLA, accepted risks, remediation backlog, agreed deliverables |
| AI | evidence summarization, fix suggestions, routing | not implemented | opt-in, redact, human review, no executable agent actions, grounded sources |

## Architecture

```mermaid
flowchart LR
  SCM[GitHub / GitLab / Azure DevOps] --> EVT[Verified webhook ingress]
  CLOUD[AWS / GCP / Azure] --> EVT
  EVT --> Q[Queue / scheduler]
  Q --> RUN[Isolated read-only scanners]
  RUN --> NORM[Normalize / attest]
  NORM --> DB[(Postgres with tenant RLS)]
  NORM --> OBJ[(Encrypted evidence)]
  DB --> POL[Policy engine]
  POL --> CHECK[Commit-bound checks]
  DB --> API[API + OIDC / RBAC]
  API --> UI[Customer portal]
  API --> REVIEW[Weekly analyst cockpit]
  API --> AI[Optional evidence-grounded AI]
```

The shipped code implements only a small local subset (SQLite/stdlib HTTP, manual ingestion, dashboard and gate). Production candidate: FastAPI, PostgreSQL, transactional outbox, managed queue, S3-compatible encrypted object storage, React/Next.js, OpenTelemetry, Terraform. Use a modular monolith first, split workers from API. No Kubernetes until workload or isolation needs justify it. Separate control plane and customer-side execution to reduce exposure of private source. Runners have ephemeral read-only mounts, no Docker socket, no shared secrets, resource limits, restricted egress; do not execute untrusted repo code or allow arbitrary commands. Track scan state queued/running/completed/failed/stale, per-module coverage, scanner version, ruleset version, target, immutable SHA/digest and signed artifact. Dashboard graph reflects actual events, not simulated agent counts. Use SSE/WebSockets after event persistence.

## Onboarding

GitHub App: installation scoped to selected repos, short-lived tokens, least privilege (metadata/contents read, PR read, checks write as necessary); HMAC verification, delivery ID deduplication, replay controls, installation-to-tenant binding, pagination and rate-limit handling. Gate attaches to evaluated commit/merge queue; independently protected workflows. GitLab: project/group integration with narrowly scoped tokens, verified webhook secret and protected pipelines. Azure DevOps: service hooks and least-privilege app integration. AWS: cross-account read-only IAM role with unique external ID, temporary STS creds; GCP: Workload Identity Federation and least privilege; Azure: workload identity/service principal with read-only security permissions. Avoid static cloud access keys. Connector disconnect revokes access; test inventory and report ownership. No automatic modification to client cloud assets. Use Terraform onboarding wizard only after reviewing permissions.

## Gate policy

Default critical blocks; unknown severity, failed scan, missing required modules, stale results and wrong SHA fail closed. Production default may be new critical/high with separate legacy remediation SLA after baseline approval. Track each decision with policy version and SHA, prevent client-supplied attestations, forbid bypass except authorized security role. Exceptions: reason, ticket, owner, scope, expiry, two-person approval when warranted, audit and expiration. Distinguish CVSS base from exploitability, reachability, exposure, business criticality and evidence confidence. CVE may not exist for custom code flaws; CWE and OWASP tags are not substitutes for severity. Use deterministic policy independent of LLM. Risk lifecycle requires confirmed fixed by retest, not disappearance from failed scan.

## Commercial model (pricing hypotheses, BRL/month; not market research)

| Plan | Indicative price | Proposed entitlements |
|---|---:|---|
| Starter | R$ 499–999 | 5 repos, basic scanners/gates, limits on compute, self-service |
| Growth | R$ 1,990–3,990 | 20 repos, cloud posture allowance, reporting, tickets, higher quota |
| Managed AppSec | R$ 5,000–12,000 | Growth plus weekly analyst review, triage, remediation guidance, agreed monthly hours |
| Enterprise | negotiated | SSO, dedicated runner, audit exports, contractual SLA and data residency |

Validate willingness-to-pay with 3–5 design partners, measure cost per scan and analyst hours, include explicit usage quotas and overage or upgrade, no unlimited compute. Pentest and retest separately scoped. Example unit economics: R$ 2,990 MRR minus R$ 400 infra/compute, R$ 150 support/tools, R$ 800 analyst time = R$ 1,640 contribution before tax/sales/admin (illustrative only). Weekly service: triage, high-risk findings with owner and deadline, false-positive review, PR blockers and exceptions, scan coverage gaps, remediation progress, next-week actions. SLA agreed in contract; no claim 24/7 SOC.

## Roadmap and release gates

1. **0.1 local pilot (delivered):** run UI, create tenant/project, ingest fixtures, gate test, docs. Acceptance: tests green. 
2. **0.2 scanner runner:** verified pins, real Trivy/Bandit fixtures, scan failure/timeout handling, signed results, build SBOM; support Python first. Acceptance: known vulnerable and fixed test repos with real reports; no target execution.
3. **0.3 GitHub plug-and-play:** GitHub App installation and webhook/queue, commit-bound check and branch ruleset instructions, baseline/exception handling. Acceptance: real private test repo blocks critical PR, allows clean PR, fails closed on runner outage, prevents cross-tenant access and fork credential leak.
4. **0.4 SaaS foundation:** Postgres RLS, OIDC/MFA, role/tenant membership, TLS, queue, quotas, tenant encryption/storage, audit, retention/deletion, backup/restore, monitoring. Acceptance: threat model, independent security test, load and restore tests.
5. **0.5 design partners:** managed weekly reports, ticketing, billing, terms, DPA, onboarding and support. Acceptance: authorized paid pilots, actual remediation outcomes, predictable costs. No public production before security readiness.
6. **0.6–1.0 expansion:** GitLab/Azure DevOps, multi-cloud read-only connectors, SBOM, image scans, passive DAST, OWASP mappings, AI evidence-based assistance, enterprise controls. Prioritize by customer demand.

Suggested issues: RUN-01 trusted scanner runner; RUN-02 signed artifacts; SCM-01 GitHub App; SCM-02 required checks; SEC-01 RLS and isolation tests; SEC-02 OIDC; FIND-01 lifecycle; TAX-01 versioned OWASP mapping; REV-01 review backlog; BILL-01 metering; CLOUD-01 AWS connector; OPS-01 restore test. No delivery calendar promised.

## Licensing and legal

Prefer permissive tools, verify version-specific license, rule packs, data sources, API terms, trademarks, distribution notices and SBOM. No third-party scanner binary or rule pack is included here. Trivy, Checkov, Bandit and Prowler repositories specify Apache-2.0; Gitleaks CLI and action terms differ; verify separately. Semgrep CE engine and Semgrep-maintained rules have different licenses; official rules restrict competing SaaS use. Do not bundle these rules in a competing offering without authorization; consider own rules or permissively licensed alternatives. Own code has no license chosen; keep repo private until cofounder/IP assignment and commercial/open-core strategy are agreed. Consider LGPD roles, DPA, subprocessors, data location, deletion/retention, incident notice, authorized test scope, limitation of liability, source code confidentiality and security disclosure policy with counsel. Do not assume open-source code means SaaS rights for all assets.

Sources reviewed: https://github.com/aquasecurity/trivy ; https://github.com/PyCQA/bandit ; https://github.com/bridgecrewio/checkov ; https://github.com/google/osv-scanner ; https://github.com/gitleaks/gitleaks ; https://github.com/prowler-cloud/prowler ; https://semgrep.dev/legal/rules-license/ ; https://www.zaproxy.org/docs/docker/baseline-scan/ ; https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries ; https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets .
