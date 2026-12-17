# Runbook de incidentes (SEC-08) e revogação de acesso (SEC-06)

Para o ambiente da v0.3 (local ou primeira POC). Os comandos de contenção usam a CLI de operação com as credenciais do migrator (`ACP_MIGRATION_DATABASE_URL`). Nada aqui depende de a aplicação estar saudável. Use só dados reais do incidente no registro interno; nos exercícios, só dados sintéticos.

## 1. Papéis

| Papel | Quem (POC) | Faz |
|---|---|---|
| Responsável pelo incidente | Owner da plataforma | Decide severidade, contenção e comunicação. Mantém a linha do tempo. |
| Operador | Quem tem as credenciais do migrator | Executa os comandos deste runbook. |
| Contato do cliente | Administrador da organização afetada | Recebe a comunicação e decide sobre membros e consultores da própria organização. |

Numa equipe pequena, a mesma pessoa pode acumular papéis. Registre isso na linha do tempo.

## 2. Severidade

| Nível | Exemplo | Primeira resposta |
|---|---|---|
| SEV1 | Acesso indevido a dados de outro cliente; credencial de Owner ou do migrator exposta | Imediata. Contenção antes de investigar. |
| SEV2 | Conta de cliente ou consultor comprometida; perda de dados de uma organização | Em até 1 hora útil. |
| SEV3 | Falha sem exposição de dados (API fora, migração falhou) | No mesmo dia. |

Esses prazos são metas internas da POC, não um SLA contratado.

## 3. Primeiros 15 minutos

1. Abra a linha do tempo (arquivo interno, fora do repositório): hora UTC, quem viu, o que viu.
2. Classifique a severidade.
3. Preserve evidência antes de mudar dados: rode `ops\backup.ps1` (o dump guarda sessões, auditoria e o estado atual).
4. Contenha (seção 4).

## 4. Contenção

Prepare o terminal com as credenciais do migrator (no Windows):

```powershell
cd api; .venv\Scripts\activate
$env:ACP_MIGRATION_DATABASE_URL = "postgresql+psycopg://acp_migrator:<senha>@127.0.0.1:5432/acp"
```

Com o stack em containers, use `docker compose run --rm --no-deps -T migrate python -m acp.cli ...`, que já tem essa variável.

| Situação | Comando ou ação | Efeito |
|---|---|---|
| Conta comprometida (qualquer usuário) | `python -m acp.cli user disable --email <e-mail> --reason "<motivo>"` | Desativa a conta e revoga todas as sessões. A próxima requisição recebe 401 e um novo login recebe 403. |
| Sessão roubada, conta ainda confiável | `python -m acp.cli sessions revoke --email <e-mail> --reason "<motivo>"` | Derruba todas as sessões. A pessoa entra de novo pelo IdP. |
| Membro que não deve mais acessar uma organização | Administrador da organização: Administração > Membros > Remover | Corta o acesso na próxima requisição; o histórico fica. |
| Consultor que não deve mais acessar um cliente | Administrador do cliente: Administração > Consultores externos > Revogar | Corta o acesso daquele cliente. |
| Consultor comprometido (todos os clientes) | Owner: Equipe da operação > Remover, ou `python -m acp.cli platform-role revoke --email <e-mail> --role consultant` | Corta o acesso a todos os clientes de uma vez. |
| Owner comprometido | `python -m acp.cli platform-role revoke --email <e-mail> --role platform_owner` e depois `user disable` | Remove o console do Owner e derruba as sessões. |
| Segredo do cliente OIDC exposto | Gire o segredo no IdP, atualize `ACP_OIDC_CLIENT_SECRET` e reinicie a API | Logins novos usam o segredo novo. Sessões existentes continuam; use `sessions revoke` se precisar. |
| Senha do banco exposta (`acp_app` ou `acp_migrator`) | `ALTER ROLE ... PASSWORD '...'` como superusuário, atualize o `.env` e reinicie a API | Conexões antigas caem no reinício. |

Todos os comandos da CLI exigem motivo (mínimo de 10 caracteres) e gravam `platform_audit_event` com o operador, a ação, o alvo e a quantidade de sessões revogadas.

## 5. Investigação

Consultas de leitura como superusuário (o superusuário ignora RLS; use só durante o incidente):

```sql
-- O que a pessoa fez nas organizações
SELECT occurred_at, org_id, action, target, detail FROM audit_event WHERE actor = '<user_id>' ORDER BY occurred_at;
-- Sessões da pessoa (sessões revogadas ou expiradas ficam 1 dia antes da limpeza automática)
SELECT created_at, expires_at, revoked_at, amr FROM user_session WHERE user_id = '<user_id>' ORDER BY created_at;
-- Ações da operação
SELECT occurred_at, actor, action, target, detail FROM platform_audit_event ORDER BY id DESC LIMIT 50;
-- Entradas de consultores num cliente
SELECT occurred_at, actor, detail FROM audit_event WHERE org_id = '<org_id>' AND action = 'consultant.access' ORDER BY occurred_at;
```

Leve as sessões para o registro do incidente logo no início: a limpeza automática remove sessões mortas um dia depois (migração 0006). O backup do passo 3 também as preserva.

## 6. Recuperação

- **Dados alterados ou apagados:** restaure o último backup bom em banco separado (`ops\restore.ps1`), confira `"ok": true` e promova (`ops\promote-restore.ps1 -Yes`). O banco anterior fica guardado como `acp_before_*` para investigação. Ações feitas depois do backup se perdem; registre quais.
- **Conta recuperada:** depois de trocar senha e MFA no IdP, `python -m acp.cli user enable --email <e-mail> --reason "<motivo>"`. As sessões antigas continuam revogadas.

## 7. Comunicação

Comunique o cliente afetado por um canal já combinado (nunca pelo canal que pode estar comprometido). Fale só do que foi confirmado.

Modelo (SEV1/SEV2):

> **Assunto:** [Incidente de segurança] <organização>, <data>
>
> Identificamos em <data e hora> <o que aconteceu, em uma frase>. Os dados afetados são <o que, de qual organização>, até onde confirmamos. Já fizemos <contenção>. Ainda estamos verificando <o que falta>. Próxima atualização: <hora>. Contato: <nome e canal>.

Não afirme que "nenhum dado foi acessado" sem evidência na auditoria. Obrigações legais (por exemplo, comunicar a ANPD e os titulares sob a LGPD) dependem de avaliação jurídica caso a caso. Este runbook não substitui essa avaliação.

## 8. Encerramento

- Linha do tempo completa, causa, o que funcionou e o que falhou.
- Ações corretivas com dono e prazo, registradas no backlog.
- Apague `acp_before_*` e dumps extras só depois de encerrar e guardar o que for evidência.

## Revogação e retenção (SEC-06)

| Ação | Corta o acesso | O que fica guardado |
|---|---|---|
| Remover membro | Na próxima requisição (teste `test_removed_member_loses_access_immediately`) | Linha de membership como revogada; eventos de auditoria |
| Revogar consultor (cliente ou Owner) | Na próxima requisição (`test_platform.py`) | A concessão com data e autor da revogação; auditoria |
| Desativar conta (`user disable`) | Na próxima requisição; novo login recusado (`test_incident.py`) | A conta (desativada), sessões revogadas por 1 dia, auditoria da plataforma |
| Logout | Na hora (`test_logout_revokes_session`) | Sessão revogada por 1 dia |

A auditoria das organizações e a da plataforma são append-only no banco. A auditoria de uma organização vai embora junto com ela na exclusão (passo 4 abaixo): o cliente leva uma cópia na exportação. A auditoria da plataforma nunca é apagada e guarda o registro da exclusão.

## Encerramento de cliente

Passo a passo para o fim de uma POC ou de um contrato.

1. **O Administrador do cliente baixa os dados** em Administração > Dados da organização (`GET /v1/orgs/{id}/export`). O arquivo traz membros, sistemas, inventário, políticas com versões, vulnerabilidades com histórico, análises, checks de pull request, prazos de correção e auditoria. Não traz hashes de credenciais nem o contrato do Owner. O download vai para a auditoria (`org.export`) e só o Administrador pode fazê-lo (`test_export.py`).
2. **O Owner marca o contrato como encerrado** no console. Isso é registro: não corta acesso (ADR-0019).
3. **Cortar o acesso:** o Administrador desconecta o repositório em Análise de código (revoga o token de envio), revoga consultores e remove os membros, por último ele mesmo, pela CLI se for o caso (`python -m acp.cli user disable`).
4. **Apagar os dados** pela CLI de operação, com as credenciais do migrator. Na VPS:

   ```bash
   cd ~/appsec-control-plane
   acp() { docker compose -f deploy/compose.yaml --env-file deploy/.env "$@"; }
   acp run --rm --no-deps -T migrate python -m acp.cli org list
   # Sem --yes só mostra o que seria apagado (contagem por tabela e contas afetadas).
   acp run --rm --no-deps -T migrate python -m acp.cli org delete \
     --org-id <uuid> --confirm-name "<nome exato>" --reason "Fim do contrato da POC"
   # Conferiu? Repita com --yes.
   ```

   Só apaga se o contrato estiver **encerrado** no console do Owner e se o nome conferir exatamente. Se o cliente nunca exportou os dados, a CLI recusa até você passar `--without-export` (use só quando o cliente recusou a exportação por escrito). Tudo vai numa transação: organização, membros, convites, consultores, inventário, políticas, repositórios, tokens, análises, vulnerabilidades com histórico, checks de PR, prazos, contrato, contadores e a auditoria da organização. Contas de pessoas que só estavam nessa organização são apagadas com as sessões; quem está em outra organização ou é da equipe da plataforma fica. A auditoria da plataforma recebe `org.delete` com nome, motivo e contagens (`test_org_delete.py`).
5. **Apagar as mesmas contas no Keycloak.** A CLI lista os e-mails apagados. No console do Keycloak (por túnel SSH), realm `acp` > Users, apague cada um.
6. **Backups.** Os backups cifrados ainda têm os dados até a retenção vencer (`ACP_BACKUP_KEEP_DAYS`, padrão 14 dias; e a cópia externa, se houver, pela regra dela). Diga isso ao cliente: os dados saem dos backups no máximo 14 dias depois da exclusão. Não restaure um backup anterior à exclusão sem apagar a organização de novo.
