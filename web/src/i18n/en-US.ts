import type { Messages } from "./pt-BR";

export const enUS: Messages = {
  app: { name: "AppSec Control Plane", skip: "Skip to content", menu: "Menu", closeMenu: "Close menu" },
  lang: { label: "Language", "pt-BR": "Português (Brasil)", "en-US": "English (US)" },
  search: { label: "Search modules", placeholder: "Search modules…", empty: "No module found" },
  groups: { operate: "Operate", govern: "Govern", measure: "Measure", configure: "Configure" },
  modules: {
    overview: "Overview", systems: "Systems", inventory: "Inventory", findings: "Findings",
    scans: "Scans", policies: "Policy Center", approvals: "Approvals",
    risk: "Risk & Exceptions", remediation: "Remediation", metrics: "Metrics", maturity: "Maturity",
    audit: "Evidence & Audit", integrations: "Integrations", admin: "Administration", help: "Help Center",
  },
  state: {
    planned: "Planned for version {{release}}",
    plannedBody: "This module is not available yet. No data is shown until a real source exists.",
    building: "Being built in version {{release}}",
    loading: "Loading…",
    error: "Could not load. Check that the local API is running.",
    retry: "Retry",
  },
  overview: {
    title: "Overview",
    intro: "Actual state of platform capabilities in this environment.",
    capabilities: "Capabilities",
    merge: "Merge authorization",
    mergeDisabled: "Disabled: no trusted evidence available",
    version: "API version",
    cap: {
      not_available: "Not available", not_connected: "Not connected", pending: "Pending",
      healthy: "Healthy", error: "Error", revoked: "Revoked",
    },
  },
  notFound: { title: "Page not found", back: "Back to overview" },
};
