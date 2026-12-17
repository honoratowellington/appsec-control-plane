/**
 * Help Center content (DOC-01..04). Plain strings rendered as text, never as HTML.
 * Describes only what exists in this version; planned items say so.
 */
import type { RoleName } from "../api";

export type Block =
  | { p: string }
  | { ul: string[] }
  | { ol: string[] }
  | { table: { head: string[]; rows: string[][] } }
  | { note: string }
  | { links: { to: string; label: string }[] };

export interface Article {
  id: string;
  title: string;
  summary: string;
  roles: RoleName[];
  blocks: Block[];
}

type Locale = "pt-BR" | "en-US";
const ALL: RoleName[] = ["org_admin", "appsec", "developer", "auditor", "billing"];

const pt: Article[] = [
  {
    id: "quickstart", title: "Primeiros passos", roles: ["org_admin", "appsec"],
    summary: "Da organização vazia à primeira política desejada, sem editar arquivos.",
    blocks: [
      { p: "Tudo é feito pelas telas. Nenhum passo exige JSON, terminal ou acesso ao banco." },
      { ol: [
        "Crie a organização na primeira entrada. Quem cria vira Administrador. O segundo fator (MFA) já vem exigido.",
        "Em Administração, convide as pessoas com o papel certo. O link vale 7 dias, é de uso único e só funciona para o e-mail convidado.",
        "Em Sistemas, cadastre cada sistema de negócio com criticidade, classificação de dados e responsáveis.",
        "Em Inventário, registre repositórios, componentes, aplicações e APIs. Depois vincule cada ativo aos sistemas a que pertence.",
        "No detalhe do sistema, atribua os desenvolvedores. Eles só enxergam sistemas atribuídos.",
        "Na Central de políticas, aplique o template recomendado e ajuste por sistema se precisar.",
        "Em Análise de código, conecte um repositório e cole o workflow na CI dele. As vulnerabilidades aparecem em Vulnerabilidades.",
      ] },
      { note: "Os scanners rodam na sua CI e só o relatório chega aqui. As políticas só monitoram até você escolher bloquear o merge." },
      { links: [{ to: "/admin", label: "Abrir Administração" }, { to: "/systems", label: "Abrir Sistemas" }, { to: "/policies", label: "Abrir Central de políticas" }] },
    ],
  },
  {
    id: "roles", title: "Papéis e permissões", roles: ALL,
    summary: "O que cada papel pode ver e fazer. O servidor confere em toda requisição.",
    blocks: [
      { table: { head: ["Papel", "Pode", "Não pode"], rows: [
        ["Administrador", "Gerenciar membros, convites, MFA, sistemas, inventário, políticas e análise de código; triar vulnerabilidades; ler auditoria", "Remover o último administrador"],
        ["AppSec", "Gerenciar sistemas, inventário, políticas e análise de código; triar vulnerabilidades; ler membros e auditoria", "Mudar papéis, convidar ou mudar MFA"],
        ["Desenvolvedor", "Ler sistemas atribuídos, seus ativos, políticas e vulnerabilidades", "Ver sistemas fora da atribuição, editar ou triar"],
        ["Auditor", "Ler tudo da organização, inclusive auditoria", "Alterar qualquer dado"],
        ["Faturamento", "Acessar a organização", "Ver sistemas, inventário, políticas ou auditoria"],
      ] } },
      { p: "Esconder um botão é só conveniência da interface. A permissão real é verificada na API, e uma organização da qual você não é membro responde como inexistente." },
    ],
  },
  {
    id: "dev-guide", title: "Guia do desenvolvedor", roles: ["developer"],
    summary: "O que você enxerga e como pedir acesso a um sistema.",
    blocks: [
      { ul: [
        "Você vê apenas os sistemas atribuídos a você, os ativos ligados a eles e as políticas que se aplicam.",
        "Se uma lista vier vazia, peça ao time de AppSec para atribuir o sistema. Nomes de outros sistemas nunca aparecem, nem em ativos compartilhados.",
        "A política efetiva de cada sistema mostra, por módulo, quais severidades geram alerta e de onde a regra vem.",
      ] },
      { links: [{ to: "/systems", label: "Meus sistemas" }, { to: "/policies", label: "Políticas" }] },
    ],
  },
  {
    id: "auditor-guide", title: "Guia do auditor", roles: ["auditor"],
    summary: "Onde encontrar evidências e como ler o histórico.",
    blocks: [
      { ul: [
        "Evidências e auditoria lista toda ação administrativa: convites, papéis, MFA, sistemas, vínculos, retiradas e versões de política.",
        "O registro é imutável no banco. Nem a aplicação consegue alterar ou apagar eventos.",
        "Cada política guarda todas as versões, com autor, data e comentário. A confirmação de \"somente High\" fica registrada.",
        "Responsáveis por sistema têm histórico próprio no detalhe do sistema.",
      ] },
      { links: [{ to: "/audit", label: "Abrir auditoria" }] },
    ],
  },
  {
    id: "billing-guide", title: "Guia de faturamento", roles: ["billing"],
    summary: "O que está disponível para o papel de faturamento nesta versão.",
    blocks: [
      { p: "Nesta versão o papel Faturamento só acessa a organização e a Central de ajuda. Planos, uso e faturas estão planejados para uma versão futura e não são exibidos até existirem dados reais." },
    ],
  },
  {
    id: "systems", title: "Sistemas e inventário", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "Como sistemas, ativos e vínculos se relacionam.",
    blocks: [
      { ul: [
        "Sistema é a unidade de negócio e de auditoria. Ativo é algo técnico: repositório, componente de monorepo, aplicação, API ou workload.",
        "Um ativo pode pertencer a vários sistemas. Nas contagens ele aparece uma vez e é marcado como compartilhado.",
        "O identificador externo é estável. Renomear o ativo não muda sua identidade.",
        "Desativar um sistema ou retirar um ativo exige motivo e fica na auditoria. Isso não marca nenhuma vulnerabilidade como corrigida.",
      ] },
    ],
  },
  {
    id: "policies", title: "Central de políticas", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "Seleção exata de severidade, branches, linha de base e precedência.",
    blocks: [
      { ul: [
        "Por módulo (SAST, SCA, segredos, IaC, contêineres) você escolhe exatamente: Critical e High, somente Critical ou somente High.",
        "\"Somente High\" não inclui Critical. Por isso a tela pede uma confirmação explícita antes de salvar.",
        "Branches aceitam curinga, como release/*. Até 20 por módulo.",
        "Linha de base diferencial considera só achados novos; \"todos os achados\" inclui os existentes.",
        "Precedência por módulo: ativo, depois sistema, depois organização. Módulo sem regra aparece como \"sem política desejada\", nunca como aprovado.",
      ] },
      { note: "Monitor é o padrão. Em modo bloquear, o check da CI falha no pull request quando a regra encontra algo novo; marque o check scan como obrigatório na proteção da branch. Contêineres ficam só em monitor até haver scanner de imagens." },
    ],
  },
  {
    id: "security", title: "Segurança da conta e da organização", roles: ALL,
    summary: "Login, MFA, sessões e convites.",
    blocks: [
      { ul: [
        "O login usa o provedor de identidade da sua empresa (OIDC). A plataforma não guarda senhas.",
        "Organizações exigem segundo fator por padrão. Se aparecer \"Esta organização exige segundo fator\", saia e entre de novo usando MFA.",
        "A sessão fica em cookie protegido e expira. Sair revoga a sessão no servidor.",
        "Remover um membro corta o acesso imediatamente.",
      ] },
    ],
  },
  {
    id: "consultants", title: "Consultores externos e operação da plataforma", roles: ["org_admin", "appsec", "auditor"],
    summary: "Como um consultor entra na sua organização, por quanto tempo, e o que a operação da plataforma enxerga.",
    blocks: [
      { p: "Consultores da operação não são membros. Eles só entram numa organização quando um Administrador dela concede acesso, em Administração, Consultores externos." },
      { ul: [
        "O papel é AppSec ou Auditor. Nunca Administrador.",
        "O prazo vai de 1 a 90 dias e o motivo é obrigatório. O acesso expira sozinho.",
        "O Administrador pode revogar a qualquer momento, com efeito imediato.",
        "Toda concessão, revogação e entrada do consultor fica na auditoria da organização.",
        "O consultor sempre entra com segundo fator (MFA), mesmo que a organização não exija.",
        "Um consultor não concede acesso a outro consultor.",
      ] },
      { p: "O Owner da plataforma usa um console separado. Ele vê nome do cliente, contrato e contagens agregadas (membros, sistemas, ativos), mas não abre sistemas, inventário, políticas, membros nem a auditoria da organização." },
      { note: "O contrato registrado pela operação não liga nem desliga o acesso de ninguém nesta versão." },
      { links: [{ to: "/admin", label: "Abrir Administração" }, { to: "/audit", label: "Abrir Evidências e auditoria" }] },
    ],
  },
  {
    id: "code", title: "Análise de código e vulnerabilidades", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "Como conectar o repositório, o que chega à plataforma e como tratar cada vulnerabilidade.",
    blocks: [
      { p: "A CI do seu repositório roda Semgrep (código), Gitleaks (segredos) e Trivy (dependências e IaC) e envia o relatório SARIF com um token de envio. Seu código não sai da CI." },
      { ol: [
        "Em Análise de código, escolha o repositório do inventário e confirme a branch padrão.",
        "Copie o token (aparece uma vez) e crie o segredo ACP_INGEST_TOKEN no repositório.",
        "Cole o workflow mostrado na tela em .github/workflows e faça push na branch padrão.",
        "Abra Vulnerabilidades. Comece pelas Críticas e Altas.",
      ] },
      { ul: [
        "Não guardamos trechos de código, o valor de segredos encontrados nem o relatório original.",
        "Só a branch padrão abre e fecha vulnerabilidades. Se um scanner deixa de encontrar, fica Corrigida; se volta, reabre.",
        "Risco aceito e falso positivo exigem motivo e ficam na auditoria. Só Administrador e AppSec fazem triagem.",
        "Desenvolvedores veem as vulnerabilidades dos repositórios dos sistemas atribuídos a eles.",
        "Na POC o limite é 1 repositório, com todas as funcionalidades. Desconectar libera a vaga e mantém o histórico.",
      ] },
      { note: "O resultado vem da sua CI e não é atestado pela plataforma. Ele pode bloquear um pull request (regras em modo bloquear), mas um check aprovado nunca é uma autorização nossa." },
      { links: [{ to: "/scans", label: "Abrir Análise de código" }, { to: "/findings", label: "Abrir Vulnerabilidades" }] },
    ],
  },
  {
    id: "troubleshooting", title: "Solução de problemas", roles: ALL,
    summary: "Mensagens comuns e o que fazer.",
    blocks: [
      { table: { head: ["Mensagem", "O que fazer"], rows: [
        ["Seu papel não permite esta ação", "Peça a um Administrador para revisar seu papel."],
        ["Não encontrado ou sem acesso", "O item não existe ou está fora do seu escopo. Desenvolvedores precisam de atribuição ao sistema."],
        ["Outra pessoa alterou este registro", "Atualize a página e refaça a alteração sobre a versão mais recente."],
        ["Sessão desatualizada. Recarregue a página", "Recarregue. Se persistir, saia e entre de novo."],
        ["Esta organização exige segundo fator", "Entre novamente usando MFA no seu provedor de identidade."],
        ["Não foi possível carregar", "Verifique se a API local está em execução e tente novamente."],
        ["Ativos como \"Não monitorado\"", "Esperado até a CI enviar a primeira análise do repositório (Análise de código)."],
        ["Seu plano já usa todos os repositórios", "Na POC é 1 repositório. Desconecte o atual em Análise de código para conectar outro."],
        ["A CI recebe 401 ao enviar", "Token errado ou trocado. Gere outro em Análise de código e atualize o segredo ACP_INGEST_TOKEN."],
      ] } },
    ],
  },
  {
    id: "limits", title: "Versão, limites e o que ainda não existe", roles: ALL,
    summary: "O que esta versão faz e o que ainda é planejado.",
    blocks: [
      { ul: [
        "Disponível: organização, membros e papéis, MFA, auditoria, sistemas, inventário, Central de políticas (monitor ou bloqueio pela CI), Métricas com prazos de correção e relatório, exportação dos dados da organização, análise de código pela CI (Semgrep, Gitleaks, Trivy) com triagem, e Central de ajuda.",
        "Planejado: integração direta com GitHub e comentários em pull request (v0.4), aprovações e riscos (v0.5), remediação (v0.6), maturidade (v0.7).",
        "Módulos planejados aparecem com a versão prevista e sem dados fictícios.",
        "Limites: até 5 organizações criadas por usuário, até 200 convites pendentes por organização, lista de ativos com até 500 itens por consulta, busca global com até 8 resultados por tipo.",
        "Toda a interface está em português do Brasil e inglês dos EUA.",
      ] },
    ],
  },
];

const en: Article[] = [
  {
    id: "quickstart", title: "Getting started", roles: ["org_admin", "appsec"],
    summary: "From an empty organization to the first desired policy, without editing files.",
    blocks: [
      { p: "Everything is done in the screens. No step needs JSON, a terminal or database access." },
      { ol: [
        "Create the organization the first time you sign in. The creator becomes Administrator. Second factor (MFA) is required from the start.",
        "In Administration, invite people with the right role. The link lasts 7 days, works once and only for the invited email.",
        "In Systems, register each business system with criticality, data classification and owners.",
        "In Inventory, register repositories, components, applications and APIs. Then link each asset to the systems it belongs to.",
        "On the system page, assign developers. They only see systems assigned to them.",
        "In the Policy Center, apply the recommended template and adjust per system if needed.",
        "In Code analysis, connect a repository and paste the workflow into its CI. Vulnerabilities show up in Vulnerabilities.",
      ] },
      { note: "The scanners run in your CI and only the report comes here. Policies only monitor until you choose to block merges." },
      { links: [{ to: "/admin", label: "Open Administration" }, { to: "/systems", label: "Open Systems" }, { to: "/policies", label: "Open Policy Center" }] },
    ],
  },
  {
    id: "roles", title: "Roles and permissions", roles: ALL,
    summary: "What each role can see and do. The server checks every request.",
    blocks: [
      { table: { head: ["Role", "Can", "Cannot"], rows: [
        ["Administrator", "Manage members, invitations, MFA, systems, inventory, policies and code analysis; triage vulnerabilities; read audit", "Remove the last administrator"],
        ["AppSec", "Manage systems, inventory, policies and code analysis; triage vulnerabilities; read members and audit", "Change roles, invite or change MFA"],
        ["Developer", "Read assigned systems, their assets, policies and vulnerabilities", "See systems outside the assignment, edit or triage"],
        ["Auditor", "Read everything in the organization, including audit", "Change any data"],
        ["Billing", "Access the organization", "See systems, inventory, policies or audit"],
      ] } },
      { p: "Hiding a button is only an interface convenience. The real permission is checked by the API, and an organization you are not a member of answers as if it did not exist." },
    ],
  },
  {
    id: "dev-guide", title: "Developer guide", roles: ["developer"],
    summary: "What you see and how to request access to a system.",
    blocks: [
      { ul: [
        "You only see systems assigned to you, the assets linked to them and the policies that apply.",
        "If a list is empty, ask the AppSec team to assign the system. Names of other systems never appear, not even on shared assets.",
        "Each system's effective policy shows, per module, which severities raise an alert and where the rule comes from.",
      ] },
      { links: [{ to: "/systems", label: "My systems" }, { to: "/policies", label: "Policies" }] },
    ],
  },
  {
    id: "auditor-guide", title: "Auditor guide", roles: ["auditor"],
    summary: "Where to find evidence and how to read the history.",
    blocks: [
      { ul: [
        "Evidence & Audit lists every administrative action: invitations, roles, MFA, systems, links, retirements and policy versions.",
        "The log is immutable in the database. Not even the application can change or delete events.",
        "Each policy keeps every version, with author, date and comment. The \"High only\" confirmation is recorded.",
        "System owners have their own history on the system page.",
      ] },
      { links: [{ to: "/audit", label: "Open audit" }] },
    ],
  },
  {
    id: "billing-guide", title: "Billing guide", roles: ["billing"],
    summary: "What is available to the billing role in this version.",
    blocks: [
      { p: "In this version the Billing role only reaches the organization and the Help Center. Plans, usage and invoices are planned for a future version and are not shown until real data exists." },
    ],
  },
  {
    id: "systems", title: "Systems and inventory", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "How systems, assets and links relate.",
    blocks: [
      { ul: [
        "A system is the business and audit unit. An asset is technical: repository, monorepo component, application, API or workload.",
        "An asset can belong to several systems. Counts show it once and mark it as shared.",
        "The external identifier is stable. Renaming an asset does not change its identity.",
        "Decommissioning a system or retiring an asset needs a reason and is audited. It never marks a vulnerability as fixed.",
      ] },
    ],
  },
  {
    id: "policies", title: "Policy Center", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "Exact severity selection, branches, baseline and precedence.",
    blocks: [
      { ul: [
        "Per module (SAST, SCA, secrets, IaC, containers) you choose exactly: Critical and High, Critical only or High only.",
        "\"High only\" does not include Critical, so the screen asks for explicit confirmation before saving.",
        "Branches accept wildcards such as release/*. Up to 20 per module.",
        "A differential baseline considers new findings only; \"all findings\" includes existing ones.",
        "Precedence per module: asset, then system, then organization. A module with no rule shows as \"no desired policy\", never as approved.",
      ] },
      { note: "Monitor is the default. In block mode, the CI check fails on the pull request when the rule finds something new; make the scan check required in branch protection. Containers stay monitor-only until there is an image scanner." },
    ],
  },
  {
    id: "security", title: "Account and organization security", roles: ALL,
    summary: "Sign-in, MFA, sessions and invitations.",
    blocks: [
      { ul: [
        "Sign-in uses your company's identity provider (OIDC). The platform stores no passwords.",
        "Organizations require a second factor by default. If you see \"This organization requires a second factor\", sign out and back in using MFA.",
        "The session lives in a protected cookie and expires. Signing out revokes it on the server.",
        "Removing a member cuts access immediately.",
      ] },
    ],
  },
  {
    id: "consultants", title: "External consultants and platform operations", roles: ["org_admin", "appsec", "auditor"],
    summary: "How a consultant enters your organization, for how long, and what platform operations can see.",
    blocks: [
      { p: "Operations consultants are not members. They enter an organization only when one of its Administrators grants access, under Administration, External consultants." },
      { ul: [
        "The role is AppSec or Auditor. Never Administrator.",
        "The duration is 1 to 90 days and a reason is required. Access expires on its own.",
        "The Administrator can revoke it at any time, effective immediately.",
        "Every grant, revocation and consultant entry is recorded in the organization's audit log.",
        "Consultants always sign in with a second factor (MFA), even if the organization does not require it.",
        "A consultant cannot grant access to another consultant.",
      ] },
      { p: "The platform Owner uses a separate console. It shows customer name, contract and aggregate counts (members, systems, assets), but never opens the organization's systems, inventory, policies, members or audit log." },
      { note: "The contract recorded by operations does not turn anyone's access on or off in this version." },
      { links: [{ to: "/admin", label: "Open Administration" }, { to: "/audit", label: "Open Evidence & Audit" }] },
    ],
  },
  {
    id: "code", title: "Code analysis and vulnerabilities", roles: ["org_admin", "appsec", "developer", "auditor"],
    summary: "How to connect the repository, what reaches the platform and how to handle each vulnerability.",
    blocks: [
      { p: "Your repository's CI runs Semgrep (code), Gitleaks (secrets) and Trivy (dependencies and IaC) and sends the SARIF report with an upload token. Your code never leaves CI." },
      { ol: [
        "In Code analysis, pick the repository from the inventory and confirm the default branch.",
        "Copy the token (shown once) and create the ACP_INGEST_TOKEN secret in the repository.",
        "Paste the workflow shown on screen into .github/workflows and push to the default branch.",
        "Open Vulnerabilities. Start with Critical and High.",
      ] },
      { ul: [
        "We do not store code excerpts, the value of secrets found, nor the original report.",
        "Only the default branch opens and closes vulnerabilities. If a scanner stops finding one, it becomes Fixed; if it comes back, it reopens.",
        "Risk accepted and false positive need a reason and go to the audit log. Only Administrators and AppSec triage.",
        "Developers see vulnerabilities of the repositories in the systems assigned to them.",
        "In the POC the limit is 1 repository, with every feature. Disconnecting frees the slot and keeps history.",
      ] },
      { note: "Results come from your CI and are not attested by the platform. They can block a pull request (rules in block mode), but a passing check is never an authorization from us." },
      { links: [{ to: "/scans", label: "Open Code analysis" }, { to: "/findings", label: "Open Vulnerabilities" }] },
    ],
  },
  {
    id: "troubleshooting", title: "Troubleshooting", roles: ALL,
    summary: "Common messages and what to do.",
    blocks: [
      { table: { head: ["Message", "What to do"], rows: [
        ["Your role does not allow this action", "Ask an Administrator to review your role."],
        ["Not found or no access", "The item does not exist or is outside your scope. Developers need a system assignment."],
        ["Someone else changed this record", "Refresh the page and redo the change on the latest version."],
        ["Session out of date. Reload the page", "Reload. If it persists, sign out and back in."],
        ["This organization requires a second factor", "Sign in again using MFA at your identity provider."],
        ["Could not load", "Check that the local API is running and try again."],
        ["Assets shown as \"Not monitored\"", "Expected until CI sends the repository's first analysis (Code analysis)."],
        ["Your plan already uses every repository", "The POC allows 1 repository. Disconnect the current one in Code analysis to connect another."],
        ["CI gets 401 when sending", "Wrong or replaced token. Create a new one in Code analysis and update the ACP_INGEST_TOKEN secret."],
      ] } },
    ],
  },
  {
    id: "limits", title: "Version, limits and what does not exist yet", roles: ALL,
    summary: "What this version does and what is still planned.",
    blocks: [
      { ul: [
        "Available: organization, members and roles, MFA, audit, systems, inventory, Policy Center (monitor or blocking through CI), Metrics with remediation deadlines and a report, organization data export, code analysis from CI (Semgrep, Gitleaks, Trivy) with triage, and Help Center.",
        "Planned: direct GitHub integration and pull request comments (v0.4), approvals and risks (v0.5), remediation (v0.6), maturity (v0.7).",
        "Planned modules show their target version and no made-up data.",
        "Limits: up to 5 organizations created per user, up to 200 pending invitations per organization, asset list up to 500 items per query, global search up to 8 results per type.",
        "The whole interface is available in Brazilian Portuguese and US English.",
      ] },
    ],
  },
];

export function articles(locale: string): Article[] {
  return (locale as Locale) === "en-US" ? en : pt;
}
