# ADR-0017 Modelo de políticas e precedência
**Estado:** Aceita (M3), modo `enforce` revisto no ADR-0022. **Data:** 2026-12-15.

## Contexto
O backlog pede seleção exata de Critical, High ou ambos por módulo e branch, com escopos de organização, sistema e ativo. O ADR-0013 limita a v0.3 a configuração em modo monitor. Faltava decidir como escopos se combinam e como evitar que "somente High" seja lido como "High ou pior".

## Decisão
- **Uma política por escopo** (`org`, `system`, `asset`), com **versões imutáveis** (`policy_version`, append-only por trigger). Cada gravação cria uma versão, exige `base_version` (concorrência otimista, 409 em conflito) e gera o evento de auditoria `policy.version`.
- **Regra por módulo** (`sast`, `sca`, `secrets`, `iac`, `container`): severidades exatas `CRITICAL`, `HIGH` ou ambas; 1 a 20 padrões de branch (letras, dígitos e `. _ / * -`, sem `..`, sem barra no início ou fim); linha de base `differential` (padrão) ou `all_findings`; modo `monitor`. `enforce` era recusado com `enforcement_unavailable` até a v0.5 (alterado pelo ADR-0022: aceito nos módulos com scanner).
- **"Somente High" não inclui Critical.** A API recusa com `high_only_requires_confirmation` sem `confirm_high_only: true`, a cada versão. A interface mostra o aviso e exige a confirmação explícita; a auditoria registra os módulos confirmados.
- **Precedência por módulo, sem mesclagem**: vale a regra do escopo mais específico que define o módulo (ativo > sistema > organização). Módulos sem regra aparecem como "sem política desejada", nunca como aprovado.
- **Ativo compartilhado** recebe uma política efetiva **por sistema vinculado**, para que diferenças entre sistemas fiquem visíveis em vez de combinadas em silêncio.
- Toda resposta carrega `state: "desired_only"`. Nada é aplicado no SCM.
- Desenvolvedor lê políticas da organização e dos sistemas atribuídos; políticas fora do escopo são omitidas da lista. Editam apenas Administrador e AppSec. Sistema desativado ou ativo retirado não recebe nova versão (409).

## Consequências
A avaliação real de achados contra a política (v0.4/v0.5) usará a política efetiva por sistema e o histórico de versões para explicar decisões. A interface da v0.3 edita escopos de organização e sistema; o escopo de ativo existe na API e será exposto na tela de inventário depois.
