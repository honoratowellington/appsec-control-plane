# ADR-0019 Console do Owner e acesso de consultor
**Estado:** Aceita (M5). **Data:** 2026-12-15.

## Contexto
O handoff pede um console do Owner separado (OWN-01, OWN-02, OWN-05) e um espaço de consultor (IAM-04, IAM-05). Há três tensões:

1. O Owner precisa ver clientes, contratos e capacidade, mas os princípios dizem que a operação não acessa dados técnicos do cliente sem autorização.
2. Agregados por cliente (membros, sistemas, ativos) vêm de tabelas com RLS por organização. Uma consulta do Owner a essas tabelas exigiria contornar a RLS.
3. Consultores atendem vários clientes, mas não podem ter acesso permanente nem se autoconceder.

Receita, custos e margem (OWN-03/04) continuam fora, como decidido no ADR-0012.

## Decisão
- **Papéis da plataforma separados dos papéis da organização.** Tabela `platform_role` (`platform_owner`, `consultant`). O Owner é concedido e removido só pela CLI de operação (`python -m acp.cli platform-role ...`), com as credenciais do migrator e registro em `platform_audit_event`. A API recusa `platform_owner` (`owner_via_cli_only`); o Owner habilita e remove consultores pela tela.
- **Console do Owner sem dados técnicos.** Rotas em `/v1/platform/*`, sempre atrás de papel ativo e MFA. O contexto do banco recebe `app.platform = 'owner'`, que abre apenas `customer_contract`, `org_usage`, `platform_role`, `platform_audit_event`, nome e data de criação da organização e e-mail de quem é da equipe. Sistemas, ativos, políticas, membros e auditoria das organizações continuam com 0 linhas para o Owner, e as rotas de organização respondem 404. Isto é verificado em teste direto no banco.
- **Agregados mantidos por triggers, sem BYPASSRLS.** `org_usage` é atualizada por funções `SECURITY DEFINER` do `acp_migrator` disparadas em membership, system, asset e audit_event. Políticas de leitura específicas para o definer (`acp_is_definer()`) permitem as contagens sem dar ao `acp_app` nenhuma permissão nova.
- **Consultor só entra por concessão do cliente.** `consultant_grant` é criada pelo Administrador da organização (nunca por um consultor), com papel AppSec ou Auditor, motivo obrigatório e prazo de 1 a 90 dias garantido no banco. O acesso exige concessão ativa e papel de consultor ativo, além de MFA sempre. Expira sozinho; revogar a concessão ou o papel de consultor corta o acesso na próxima requisição. Concessão, revogação e entrada do consultor (no máximo um evento por hora por concessão) vão para a auditoria da organização.
- **Contrato independente de acesso.** `customer_contract` (avaliação, ativo, suspenso, encerrado; plano; datas; notas) tem versão e concorrência otimista e não liga nem desliga acesso nesta versão. Suspensão com efeito real fica para quando houver billing (ADR-0009).
- **Mesma SPA, outro shell.** `/owner/*` usa um shell próprio, sem navegação de tenant nem seletor de organização. Separar em outro domínio ou build fica para quando houver deploy (ADR-0003).

## Consequências
- O Owner vê o nome do cliente e contagens, não o conteúdo. Para ajudar no dia a dia, depende de o cliente conceder acesso a um consultor.
- A saúde no console é uma leitura no momento do carregamento. Não há monitoramento contínuo.
- A CLI é a única porta para criar um Owner. Perder todos os Owners exige acesso às credenciais do migrator.
- A política `acp_is_definer()` depende de o migrator nunca ser usado pela aplicação. Isso já é regra desde o ADR-0005 e agora passa a ser também uma condição de segurança do console.
