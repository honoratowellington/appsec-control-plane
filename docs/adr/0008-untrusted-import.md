# ADR-0008 Importação não atestada nunca libera merge
**Estado:** Aceita. Preserva o comportamento da v0.2 (ACP-01): `merge_authorized=false` para qualquer resultado importado ou não atestado; pending/error/stale/unverified nunca equivalem a PASS.
