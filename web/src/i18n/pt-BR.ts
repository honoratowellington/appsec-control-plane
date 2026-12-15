export const ptBR = {
  app: { name: "AppSec Control Plane", skip: "Pular para o conteúdo", menu: "Menu", closeMenu: "Fechar menu" },
  lang: { label: "Idioma", "pt-BR": "Português (Brasil)", "en-US": "English (US)" },
  search: { label: "Buscar módulo", placeholder: "Buscar módulo…", empty: "Nenhum módulo encontrado" },
  groups: { operate: "Operação", govern: "Governança", measure: "Medição", configure: "Configuração" },
  modules: {
    overview: "Visão geral", systems: "Sistemas", inventory: "Inventário", findings: "Vulnerabilidades",
    scans: "Avaliações", policies: "Central de políticas", approvals: "Aprovações",
    risk: "Riscos e exceções", remediation: "Remediação", metrics: "Métricas", maturity: "Maturidade",
    audit: "Evidências e auditoria", integrations: "Integrações", admin: "Administração", help: "Central de ajuda",
  },
  state: {
    planned: "Planejado para a versão {{release}}",
    plannedBody: "Este módulo ainda não está disponível. Nenhum dado é exibido até existir uma fonte real.",
    building: "Em construção na versão {{release}}",
    loading: "Carregando…",
    error: "Não foi possível carregar. Verifique se a API local está em execução.",
    retry: "Tentar novamente",
  },
  overview: {
    title: "Visão geral",
    intro: "Estado real das capacidades da plataforma neste ambiente.",
    capabilities: "Capacidades",
    merge: "Autorização de merge",
    mergeDisabled: "Desabilitada: nenhuma evidência confiável disponível",
    version: "Versão da API",
    cap: {
      not_available: "Indisponível", not_connected: "Não conectada", pending: "Pendente",
      healthy: "Saudável", error: "Com erro", revoked: "Revogada",
    },
  },
  notFound: { title: "Página não encontrada", back: "Voltar para a visão geral" },
};
export type Messages = typeof ptBR;
