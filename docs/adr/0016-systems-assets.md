# ADR-0016 Modelo de sistemas e ativos
**Estado:** Aceita (M2). **Data:** 2026-12-15.

## Decisão
- **Sistema** é a unidade de negócio e auditoria (criticidade, classificação de dados, responsável de negócio e técnico). Nome único entre sistemas ativos.
- **Ativo** (`repository`, `component`, `application`, `api`, `workload`) tem identidade estável `(org, provider, external_id)`. Renomear não muda a identidade. Componente de monorepo exige repositório pai e caminho; `external_id` padrão `repo#caminho`.
- **Vínculo sistema↔ativo é M:N e versionado**: desvincular fecha a linha (`unlinked_at`), nunca apaga. Contagens globais contam o ativo uma vez; ativos compartilhados são sinalizados.
- **Histórico de responsáveis** é append-only (`system_owner_event`), protegido por trigger.
- **Desativação/retirada** exige motivo, é auditada e é independente de cobertura: não marca nada como corrigido e não altera `coverage`. Até a v0.4 todo ativo é `not_monitored`.
- **Escopo do Desenvolvedor** (IAM-03): vê somente sistemas atribuídos (`system_assignment`) e ativos vinculados a eles (ou componentes desses repositórios). Nomes de outros sistemas não aparecem nem em ativos compartilhados.
- Triggers impedem vínculos e atribuições entre organizações diferentes mesmo fora da API.

## Consequências
Agrupamento assistido por IA, descoberta via SCM e campos de ambiente ficam para a v0.4. Relatórios por sistema/período usarão o histórico de vínculos e responsáveis.
