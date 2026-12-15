# ADR-0007 Evidência de correção independente de ticket
**Estado:** Aceita; implementação na 0.6.

Fechar ticket externo é declaração, não prova: dispara reteste. Persistência reabre o mesmo ticket principal (1:1). Exclusão de repositório, desativação de scanner ou perda de integração geram `unverified`/perda de cobertura, nunca `fixed`.
