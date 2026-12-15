export type ModuleId =
  | "overview" | "systems" | "inventory" | "findings" | "scans" | "policies" | "approvals"
  | "risk" | "remediation" | "metrics" | "maturity" | "audit" | "integrations" | "admin" | "help";

export interface ModuleDef {
  id: ModuleId;
  path: string;
  group: "operate" | "govern" | "measure" | "configure";
  /** Release in which the module is planned to become functional (ADR-0012). */
  release: string;
}

export const MODULES: ModuleDef[] = [
  { id: "overview", path: "/", group: "operate", release: "0.3" },
  { id: "systems", path: "/systems", group: "operate", release: "0.3" },
  { id: "inventory", path: "/inventory", group: "operate", release: "0.3" },
  { id: "findings", path: "/findings", group: "operate", release: "0.4" },
  { id: "scans", path: "/scans", group: "operate", release: "0.4" },
  { id: "policies", path: "/policies", group: "govern", release: "0.3" },
  { id: "approvals", path: "/approvals", group: "govern", release: "0.5" },
  { id: "risk", path: "/risk", group: "govern", release: "0.5" },
  { id: "remediation", path: "/remediation", group: "govern", release: "0.6" },
  { id: "metrics", path: "/metrics", group: "measure", release: "0.6" },
  { id: "maturity", path: "/maturity", group: "measure", release: "0.7" },
  { id: "audit", path: "/audit", group: "measure", release: "0.3" },
  { id: "integrations", path: "/integrations", group: "configure", release: "0.4" },
  { id: "admin", path: "/admin", group: "configure", release: "0.3" },
  { id: "help", path: "/help", group: "configure", release: "0.3" },
];
