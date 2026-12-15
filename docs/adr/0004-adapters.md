# ADR-0004 Integrações por adaptadores versionados
**Estado:** Aceita; implementação na 0.4.

Cada provedor (SCM, scanner, tickets, cloud) implementa um contrato versionado. GitHub App primeiro, com permissões mínimas, webhooks verificados e deduplicados. Scanners com versão pinada, licença de uso SaaS verificada e avaliação de supply chain antes de integrar. A UI sempre mostra o estado real da integração (não conectada, pendente, saudável, com erro, revogada).
