# ADR-0006 Eventos append-only e outbox/inbox
**Estado:** Aceita.

Mutações relevantes geram eventos de auditoria append-only (UPDATE/DELETE negados por trigger e por privilégio). Entregas externas usam outbox/inbox com idempotência; prometemos at-least-once, não exactly-once.
