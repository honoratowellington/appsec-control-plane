# Changelog

## [Unreleased] v0.3 Customer Foundation

### Exclusão, login SAML e demonstração (2026-12-17)
- **Exclusão de organização ao fim do contrato** (risco residual 6): `python -m acp.cli org delete` com as credenciais do migrator. Sem `--yes` só mostra a contagem; com `--yes` apaga tudo da organização numa transação, só se o contrato estiver encerrado, o nome conferir e o cliente tiver exportado os dados (ou recusado, com `--without-export`). Contas que só existiam para essa organização vão junto. A auditoria da plataforma guarda `org.delete`. Migração 0011: o append-only continua valendo para todo o resto, e o `acp_app` não ganha permissão.
- **Login da empresa (SAML) pelo Keycloak** (ADR-0023): `deploy/keycloak/add-saml-idp.sh` cria o provedor SAML do cliente a partir do metadata e `python -m acp.cli sso set` liga o provedor a uma organização com os domínios permitidos. Tela de entrada ganha "Entrar com o login da empresa (SSO)". A API confere o domínio do e-mail no retorno, pode exigir o login da empresa (`sso_required`) e, quando o contrato diz que o IdP exige MFA, conta esse login como MFA só naquela organização. O realm passa a pedir TOTP pelo fluxo `acp browser` (só login com senha), então quem vem pelo SAML não cadastra autenticador. Ensaiado com Keycloak 26.8 real. Guia em `docs/ops/SSO-SAML.md`. Migração 0012.
- **Ambiente de demonstração:** `python -m acp.cli demo create --admin-email <e-mail>` cria "Demonstração · Loja Exemplo" com 13 semanas de histórico fictício (pessoas, sistemas, 2 repositórios, análises semanais, 29 vulnerabilidades com prazos vencidos, corrigidas, reabertas e triadas, política que passou de monitor a bloqueio, checks de PR e auditoria). Faixa "Ambiente de demonstração" em todas as páginas; `--replace` recria; só o operador marca uma organização como demonstração (migração 0013). Guia em `docs/ops/DEMONSTRACAO.md`.
- Corrigido: botões principais que são links dentro de cartões (Entrar, Próximo passo) ficavam com texto da mesma cor do fundo.

### Bloqueio de merge, painel de vulnerabilidades e fechamento da v0.3 (2026-12-17)
- **Bloqueio de merge pela CI do cliente (ADR-0022).** Regras de política aceitam `enforce` em SAST, dependências, segredos e IaC; monitor continua o padrão e ligar o bloqueio pede confirmação. No pull request o workflow envia cada SARIF para `POST /v1/ingest/gate` e o check `scan` falha quando uma regra em modo bloquear seleciona algo (severidade exata, branch alvo, linha de base diferencial, triagem, sistema mais rígido). O PR não altera as vulnerabilidades da branch padrão. Cada check fica em `gate_check` (append-only, RLS) e aparece em Análise de código; bloqueios vão para a auditoria. `pass` nunca é autorização (ADR-0008). Migração 0009.
- **Prazos de correção (SLA) e Métricas.** Prazo por severidade por organização (padrão 7/30/90/180 dias), editável por Administrador e AppSec, com versão e auditoria. Vulnerabilidades mostram o prazo e filtram "só vencidas". O módulo Métricas passa a existir: abertas, vencidas, a vencer, % dentro do prazo, tendência semanal, tempo médio para corrigir por severidade, próximos prazos, CSV e relatório para imprimir ou salvar em PDF. Migração 0010.
- **Exportação dos dados da organização** (risco residual 6, parcial): o Administrador baixa um JSON com tudo o que a organização tem, sem hashes de credenciais; o download é auditado. Passo a passo de encerramento de cliente no runbook.
- **Credenciais fora dos logs (SEC-02):** registros de log são limpos na criação (code e state do OIDC na URL, tokens `acp_ing_`), com teste automatizado; o Caddy também remove esses valores do log de acesso.

### Análise de código para a POC (2026-12-16)
- A CI do cliente roda Semgrep (SAST), Gitleaks (segredos) e Trivy (dependências e IaC) e envia SARIF 2.1.0 para `POST /v1/ingest/sarif` com um token de envio por repositório (só escrita, só hash guardado, revogável). A plataforma não clona nem executa código (ADR-0021).
- Normalizador SARIF sem trechos de código nem valor de segredos; relatório bruto não é guardado. Limites de 20 MB, 10 mil resultados e 20 runs.
- Vulnerabilidades com ciclo de vida por fingerprint: novas, corrigidas quando somem da análise da branch padrão, reabertas quando voltam. Triagem (risco aceito, falso positivo, reabrir) com motivo, versão e auditoria; histórico append-only.
- Limite de repositórios por organização (`org_entitlement`, padrão 1), definido pelo Owner no console e garantido no banco por trigger. Retirar o ativo ou desconectar revoga o token e mantém o histórico.
- Telas novas em PT-BR e EN-US: Vulnerabilidades, detalhe com triagem e histórico, Análise de código (conectar, token uma vez, workflow pronto, envio manual de SARIF, análises recebidas). Detalhe do sistema, visão geral, primeiros passos e console do Owner leem os dados reais.
- Migração 0008 com RLS forçada em todas as tabelas novas; Caddy aceita até 20 MB só nas rotas de SARIF.
- Roteiro e termo da POC atualizados (versão 2): todas as funcionalidades, 1 repositório, código não sai da CI do cliente. Guia em `docs/integracao/`.
- Merge continua desabilitado: resultado importado nunca libera nem bloqueia (ADR-0008).

### Deploy da POC numa VPS (2026-12-16)
- Stack de produção em `deploy/compose.yaml` para uma VPS de 4 GB (x86-64 ou ARM64): Caddy com HTTPS automático e rate limit por IP, frontend compilado, API, PostgreSQL 16 e Keycloak 26 em modo produção, com limites de memória. Só as portas 80 e 443 ficam públicas; console do Keycloak e realm master só por túnel SSH.
- Realm `acp` de produção: TOTP obrigatório para contas novas e claim `amr` (`pwd`, `otp`) via `deploy/keycloak/configure-realm.sh`. Login real com Keycloak e MFA ensaiado pelo navegador.
- Segredos gerados na VPS (`deploy/gen-secrets.sh`), fora do repositório; roles do banco com senhas próprias e banco separado para o Keycloak.
- Backup noturno agendado (`deploy/backup-nightly.sh`): banco da aplicação e do Keycloak, cifrado com `age` para uma chave que não fica na VPS, retenção de 14 dias e cópia externa opcional com rclone. Restore do backup cifrado verificado.
- Passo a passo em `docs/ops/DEPLOY-VPS.md`, incluindo os registros DNS e o ensaio local `deploy/test/smoke.sh`.

### M6 Fechamento (2026-12-16)
- Backup e restore verificados (SEC-05): `ops/backup`, `ops/restore` e `ops/promote-restore`, em PowerShell e bash, sobre o `docker compose`. O restore vai sempre para um banco separado e só vale se `python -m acp.dbcheck verify` confirmar dados, schema, políticas, triggers, RLS forçada e default deny (ADR-0020).
- Contenção de incidentes pela CLI (SEC-08): `python -m acp.cli user disable|enable` e `sessions revoke`, com motivo obrigatório e auditoria da plataforma. Migração 0007 libera essas escritas só ao migrator; o `acp_app` não ganha permissão.
- Runbook de incidentes com papéis, severidade, contenção, investigação, recuperação, modelo de comunicação e tabela de revogação e retenção (SEC-06), em `docs/ops/`.
- Exercícios executados e registrados: backup e restore, perda de dados com recuperação e conta comprometida no stack em containers (`docs/ops/EXERCICIO-2026-12-16.md`).
- Teste de restore no CI (`test_restore.py`), que falha em vez de ser pulado, e testes da contenção (`test_incident.py`).
- Relatório de fechamento com critérios, testes executados e riscos residuais em `docs/FECHAMENTO-v0.3.md`.

### M5 Console do Owner e acesso de consultor (2026-12-15)
- Console do Owner separado (OWN-01, OWN-02, OWN-05) em `/owner`: visão geral com clientes, contratos, capacidade e saúde; clientes com contagens agregadas; contrato com versão; carteira de consultores; equipe; auditoria da plataforma. Receita e custos aparecem como indisponíveis (ADR-0019, ADR-0012).
- O Owner não acessa sistemas, inventário, políticas, membros nem auditoria das organizações: a API responde 404 e o banco devolve 0 linhas, verificado em teste.
- Papel Owner só pela CLI de operação (`python -m acp.cli platform-role grant|revoke|list`), com auditoria da plataforma.
- Acesso de consultor (IAM-04, IAM-05): o Administrador concede em Administração > Consultores externos, com papel AppSec ou Auditor, motivo e prazo de até 90 dias. Expira sozinho, revogação corta na hora, MFA sempre exigido, entradas registradas na auditoria da organização.
- Espaço "Meus clientes" para o consultor e aviso permanente com papel e prazo enquanto ele está dentro de um cliente.
- Migração 0005: `platform_role`, `customer_contract`, `consultant_grant`, `org_usage` e `platform_audit_event`, com RLS forçada e agregados mantidos por triggers, sem BYPASSRLS.
- Ajuda: artigo "Consultores externos e operação da plataforma". Testes de navegador e axe cobrem as novas telas nas 5 larguras.

### M4 Frontend profissional (2026-12-15)
- Busca global (UX-04) com Ctrl+K ou `/`: páginas, sistemas e ativos, sempre no escopo do papel; nova rota `GET /v1/orgs/{org}/search` (ADR-0018).
- Central de ajuda (DOC-01..04): guias por papel, primeiros passos, papéis e permissões, políticas, segurança, solução de problemas, versão e limites, com busca, em PT-BR e EN-US.
- Primeiros passos na Visão geral para Administrador e AppSec, calculados a partir de dados reais.
- Diálogos acessíveis próprios para remover membro, deixar de exigir MFA e retirar ativo (motivo com no mínimo 10 caracteres), no lugar das caixas nativas do navegador.
- Acessibilidade: tabelas com rolagem focáveis e rotuladas; campos com nomes longos não alargam a página; rótulos de busca e diálogos com nome acessível exato.
- Testes de navegador no repositório e no CI (Playwright + axe, WCAG 2.1 AA) em 390, 1366, 1920, 2560 e 3440 px, com fluxo completo de administrador e desenvolvedor.

### M3 Central de políticas (2026-12-15)
- Política desejada por escopo (organização, sistema, ativo) com versões imutáveis, concorrência otimista e evento de auditoria `policy.version` (ADR-0017).
- Seleção exata por módulo: Critical e High, somente Critical ou somente High. "Somente High" exige confirmação explícita, porque não inclui Critical.
- Padrões de branch validados (até 20 por módulo), linha de base diferencial ou todos os achados, modo monitor apenas; `enforce` é recusado até a v0.5 (ADR-0013).
- Template recomendado (Critical e High em main, master, develop e dev para SAST, SCA, segredos e IaC).
- Política efetiva por módulo com origem (ativo > sistema > organização); ativo compartilhado mostra uma política por sistema.
- Migração 0004 com RLS forçada, histórico append-only e checagem de escopo na mesma organização.
- Frontend: Central de políticas (escopo, editor por módulo, aviso de "somente High", histórico de versões, escopos com política, leitura para Desenvolvedor e Auditor) e card de política efetiva no detalhe do sistema, em PT-BR e EN-US.

### M2 Sistemas e inventário (2026-12-15)
- Sistemas com criticidade de negócio, classificação de dados, responsáveis de negócio e técnico, controle de versão e desativação com motivo (ADR-0016).
- Inventário global de ativos (repositório, componente de monorepo, aplicação, API, workload) com identidade externa estável, renomeação sem perda de histórico e retirada com motivo.
- Vínculos M:N versionados entre sistemas e ativos; resumo que conta ativos compartilhados uma vez e destaca ativos sem sistema e sistemas sem classificação.
- Histórico append-only de responsáveis por sistema.
- Escopo do Desenvolvedor por atribuição de sistema (IAM-03), sem revelar nomes de sistemas fora do escopo.
- Migração 0003 com RLS forçada e triggers contra vínculos entre organizações.
- Frontend: páginas Sistemas (lista, resumo, criação, detalhe com vínculos, atribuições, histórico e desativação) e Inventário (filtros, criação, retirada).

### M1 Identidade, organização e RBAC (2026-12-15)
- Login OIDC (Authorization Code + PKCE) com verificação completa do ID token; sessão por cookie opaco e CSRF por token; logout com revogação (ADR-0015).
- Organizações: criação no onboarding (criador vira Administrador), cota por usuário, MFA exigida por padrão e configurável pelo Administrador.
- Papéis Administrador, AppSec, Desenvolvedor, Auditor e Faturamento, verificados no servidor em toda rota.
- Convites com link de uso único, 7 dias, vinculado ao e-mail verificado; revogação; troca de papel com controle de concorrência; remoção de membro com corte imediato de acesso; proteção do último administrador.
- Auditoria de todas as mutações administrativas e tela de Evidências e auditoria.
- Migração 0002: `app_user`, `membership`, `invitation`, `user_session`, `oidc_login` com RLS forçada.
- Frontend: tela de entrada, onboarding, seletor de organização, Administração (membros, convites, MFA) e Auditoria, em PT-BR e EN-US.

### M0 Fundação (2026-12-15)
- Repositório consolidado: piloto v0.2.0 (`legacy/v0.2`, sem alterações de código), kit de laboratório e blueprint v1.0.
- ADR-0001 a ADR-0014, incluindo a resolução das contradições entre backlog, prompt e arquitetura (escopo do slice, Policy Center só configuração, IdP de desenvolvimento, v0.2 congelada).
- API FastAPI: `/health`, `/v1/meta` com estado honesto das capacidades (todas indisponíveis, autorização de merge desabilitada), cabeçalhos de segurança, TrustedHost, docs desabilitadas fora de desenvolvimento.
- PostgreSQL: papéis `acp_migrator` e `acp_app` (sem BYPASSRLS), migração 0001 com `organization` e `audit_event` sob RLS forçada e default deny; auditoria append-only por privilégio e trigger.
- Frontend React/TS: shell com navegação por rotas e grupos, busca de módulos, PT-BR/EN-US com troca persistida, estados carregando/erro/planejado, skip link e foco visível, layout fluido.
- `compose.yaml` (Postgres, migração, API endurecida, Keycloak dev) e CI (lint, typecheck, testes API com Postgres real, testes web, build, testes da v0.2, gitleaks com checksum verificado).

### Breaking changes
- Nenhuma para a v0.2, que segue intacta. A v0.3 é uma aplicação nova; não há migração de dados da v0.2.
