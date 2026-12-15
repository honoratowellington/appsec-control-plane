# ADR-0013 Policy Center na v0.3 somente como configuração
**Estado:** Aceita para v0.3.

## Contexto
O CSV coloca POL-* na 0.5; o prompt de continuidade pede Policy Center na 0.3.

## Decisão
Na 0.3: política **desejada** persistida, versionada e auditada; seleção exata `CRITICAL`, `HIGH` ou `CRITICAL+HIGH` por módulo e branch (High sozinho não implica Critical e exige confirmação explícita); modo `monitor` apenas. A UI rotula "política desejada, não aplicada no SCM". Avaliação, gate diferencial e enforcement ficam na 0.5, dependentes de evidência confiável (ADR-0008).
