/** Thin API client. Cookies carry the session; the CSRF token is echoed in a header. */

export class ApiError extends Error {
  constructor(public status: number, public code: string) {
    super(`${status} ${code}`);
  }
}

function csrfToken(): string {
  // Over HTTPS the server names it __Host-acp_csrf (ADR-0015).
  const m = document.cookie.match(/(?:^|;\s*)(?:__Host-)?acp_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();
  const r = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) {
    let code = "error";
    try {
      const data = (await r.json()) as { detail?: { code?: string } | unknown[] };
      if (data.detail && !Array.isArray(data.detail) && data.detail.code) code = data.detail.code;
      else if (r.status === 422) code = "validation";
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(r.status, code);
  }
  return (r.status === 204 ? undefined : await r.json()) as T;
}

export function loginUrl(next = window.location.pathname): string {
  return `/api/auth/login?next=${encodeURIComponent(next)}`;
}

/** Company login (SAML via Keycloak, ADR-0023): the e-mail's domain selects the IdP. */
export function ssoLoginUrl(email: string, next = window.location.pathname): string {
  return `/api/auth/login?sso=${encodeURIComponent(email.trim())}&next=${encodeURIComponent(next)}`;
}

export type RoleName = "org_admin" | "appsec" | "developer" | "auditor" | "billing";
export const ROLES: RoleName[] = ["org_admin", "appsec", "developer", "auditor", "billing"];

export interface Org {
  id: string; name: string; locale: string; mfa_required: boolean; role: RoleName;
  /** "consultant": reached through a customer's time-boxed grant (IAM-05). */
  access?: "member" | "consultant"; access_expires_at?: string | null;
  /** Company login, only on GET /v1/orgs/{id}; configured by the operator. */
  sso?: { domains: string[]; required: boolean; idp_mfa: boolean } | null;
  /** Demonstration organization: fictitious data, created by the operator. */
  demo?: boolean;
}
export type PlatformRole = "platform_owner" | "consultant";
export interface Me {
  id: string; email: string; email_verified: boolean; display_name: string; mfa: boolean;
  organizations: Org[]; platform_roles?: PlatformRole[];
}
export interface Member {
  user_id: string; email: string; display_name: string; role: RoleName;
  status: "active" | "revoked"; version: number;
}
export interface Invitation {
  id: string; email: string; role: RoleName; expires_at: string;
  status: "pending" | "accepted" | "revoked" | "expired"; token?: string;
}
export interface AuditEvent {
  id: number; actor: string; action: string; target: string | null;
  detail: Record<string, unknown>; occurred_at: string;
}

/** UI-only mirror of server permissions, used to hide controls. The server decides. */
export const CAN = {
  manageMembers: (r: RoleName) => r === "org_admin",
  readMembers: (r: RoleName) => ["org_admin", "appsec", "auditor"].includes(r),
  readAudit: (r: RoleName) => ["org_admin", "appsec", "auditor"].includes(r),
  updateOrg: (r: RoleName) => r === "org_admin",
  manageInventory: (r: RoleName) => r === "org_admin" || r === "appsec",
  readInventory: (r: RoleName) => r !== "billing",
  readPolicy: (r: RoleName) => r !== "billing",
  managePolicy: (r: RoleName) => r === "org_admin" || r === "appsec",
  readFindings: (r: RoleName) => r !== "billing",
  triageFindings: (r: RoleName) => r === "org_admin" || r === "appsec",
  manageCode: (r: RoleName) => r === "org_admin" || r === "appsec",
  exportOrg: (r: RoleName) => r === "org_admin",
};

export type Criticality = "unclassified" | "low" | "medium" | "high" | "critical";
export type DataClass = "unclassified" | "public" | "internal" | "confidential" | "restricted";
export type AssetKind = "repository" | "component" | "application" | "api" | "workload";
export const CRITICALITIES: Criticality[] = ["unclassified", "low", "medium", "high", "critical"];
export const DATA_CLASSES: DataClass[] = ["unclassified", "public", "internal", "confidential", "restricted"];
export const ASSET_KINDS: AssetKind[] = ["repository", "component", "application", "api", "workload"];

export interface SystemSummary {
  id: string; name: string; description: string; criticality: Criticality;
  data_classification: DataClass; business_owner_id: string | null; technical_owner_id: string | null;
  business_owner_email: string | null; technical_owner_email: string | null;
  status: "active" | "decommissioned"; decommissioned_at: string | null;
  decommission_reason: string | null; version: number; asset_count: number;
}
export interface SystemDetail extends SystemSummary {
  assets: { id: string; name: string; kind: AssetKind; status: "active" | "retired" }[];
  assignees: { user_id: string; email: string }[];
}
export interface OwnerEvent {
  owner_kind: "business" | "technical"; user_id: string | null; user_email: string | null;
  changed_by: string; changed_by_email: string | null; changed_at: string;
}
export interface Asset {
  id: string; kind: AssetKind; provider: string; external_id: string; name: string;
  parent_id: string | null; path: string | null;
  coverage: "not_monitored" | "monitored" | "stale" | "disconnected";
  status: "active" | "retired"; retired_at: string | null; retire_reason: string | null;
  version: number; systems: { id: string; name: string }[];
}
export interface InventorySummary {
  systems_active: number; systems_decommissioned: number; systems_unclassified: number;
  assets_unique: number; assets_unlinked: number; assets_shared: number;
}


/* Policy Center (ADR-0013): desired policy only, monitor mode, never applied to an SCM in v0.3. */
export type PolicyModule = "sast" | "sca" | "secrets" | "iac" | "container";
export const POLICY_MODULES: PolicyModule[] = ["sast", "sca", "secrets", "iac", "container"];
export type Severity = "CRITICAL" | "HIGH";
export type Baseline = "differential" | "all_findings";
export type PolicyScope = "org" | "system" | "asset";
/** Same rule as the API: letters, digits and . _ / * -, no "..", no leading or trailing "/". */
export const BRANCH_PATTERN = /^[A-Za-z0-9._/*-]{1,200}$/;
export function validBranch(b: string): boolean {
  return BRANCH_PATTERN.test(b) && !b.includes("..") && !b.startsWith("/") && !b.endsWith("/");
}

export interface PolicyRule {
  module: PolicyModule; severities: Severity[]; branches: string[]; baseline: Baseline;
  mode: PolicyMode;
}
export interface Policy {
  scope_type: PolicyScope; scope_id: string | null; scope_name: string; version: number;
  rules: PolicyRule[]; comment: string; updated_at: string | null; updated_by_email: string | null;
  state: "desired_only";
}
export interface PolicyVersion {
  version: number; rules: PolicyRule[]; comment: string; created_by_email: string | null; created_at: string;
}
export interface PolicyTemplate { id: string; rules: PolicyRule[] }
export interface EffectiveModule { module: PolicyModule; rule: PolicyRule | null; source: PolicyScope | null }
export interface EffectivePolicy {
  target_type: "system" | "asset"; target_id: string; state: "desired_only";
  contexts: { system_id: string | null; system_name: string | null; modules: EffectiveModule[] }[];
}

export interface SearchHit { type: "system" | "asset"; id: string; name: string; detail: string; kind: AssetKind | null; status: string }
export interface SearchResult { query: string; systems: SearchHit[]; assets: SearchHit[] }

/* Consultant grants (IAM-05) and Owner console (IAM-04, OWN-01/02/05). */
export interface ConsultantGrant {
  id: string; user_id: string; email: string; role: "appsec" | "auditor"; reason: string;
  granted_by_email: string | null; created_at: string; expires_at: string; revoked_at: string | null;
  status: "active" | "expired" | "revoked";
}
export interface ConsultantCustomer { org_id: string; name: string; role: "appsec" | "auditor"; expires_at: string; granted_at: string }
export type ContractStatus = "trial" | "active" | "suspended" | "ended";
export const CONTRACT_STATUSES: ContractStatus[] = ["trial", "active", "suspended", "ended"];
export interface Contract {
  status: ContractStatus; plan: string; starts_on: string | null; ends_on: string | null; notes: string;
  version: number; updated_at: string | null;
}
export interface PlatformCustomer {
  org_id: string; name: string; created_at: string; mfa_required: boolean; members_active: number;
  systems_active: number; assets_active: number; last_activity_at: string | null;
  active_consultant_grants: number; contract: Contract | null;
  code_repositories_active: number; findings_open: number; max_code_repositories: number;
  entitlement_version: number;
}
export interface PlatformOverview {
  api_version: string; schema_version: string; database: "ok"; customers: number;
  customers_by_contract: Record<string, number>; members_active: number; systems_active: number;
  assets_active: number; active_consultant_grants: number; active_customers_7d: number;
  revenue: "not_available"; costs: "not_available";
}
export interface PlatformStaff { user_id: string; email: string; role: PlatformRole; granted_by: string; granted_at: string }
export interface PortfolioEntry {
  grant_id: string; org_id: string; customer: string; consultant_email: string; role: "appsec" | "auditor";
  created_at: string; expires_at: string;
}
export interface PlatformAuditEvent { id: number; actor: string; action: string; target: string | null; detail: Record<string, unknown>; occurred_at: string }

/* Code analysis (ADR-0021): SARIF from the customer's CI, never a merge authorization. */
export type FindingSeverity = "critical" | "high" | "medium" | "low" | "info";
export const FINDING_SEVERITIES: FindingSeverity[] = ["critical", "high", "medium", "low", "info"];
export type FindingCategory = "sast" | "secrets" | "sca" | "iac";
export const FINDING_CATEGORIES: FindingCategory[] = ["sast", "secrets", "sca", "iac"];
export type FindingStatus = "open" | "fixed" | "accepted_risk" | "false_positive";
export type SeverityCounts = Record<FindingSeverity, number>;
export interface CodeSummary {
  max_repositories: number; repositories_active: number; open: SeverityCounts;
  open_by_category: Record<FindingCategory, number>; last_scan_at: string | null;
  merge_authorization: "disabled";
}
export interface CodeRepository {
  id: string; asset_id: string; asset_name: string; external_id: string; default_branch: string;
  enabled_at: string; last_scan_at: string | null; version: number;
  token: { prefix: string; created_at: string; last_used_at: string | null } | null;
  open: SeverityCounts; systems: { id: string; name: string }[];
}
export interface CodeRepositoryWithToken extends CodeRepository { ingest_token: string }
export interface Scan {
  id: string; code_repository_id: string; asset_name: string; tool: string; tool_version: string;
  categories: FindingCategory[]; source: "ci" | "upload"; commit_sha: string | null; ref: string | null;
  results_total: number; new_count: number; reopened_count: number; fixed_count: number; received_at: string;
}
export type PolicyMode = "monitor" | "enforce";
/** Modules a scanner reports today; only these accept "enforce" (ADR-0022). */
export const GATED_MODULES: PolicyModule[] = ["sast", "sca", "secrets", "iac"];
export interface GateItem {
  mode: PolicyMode; module: string; severity: FindingSeverity; rule_id: string; title: string;
  path: string; start_line: number | null; system: string | null;
}
export interface GateCheck {
  id: string; asset_name: string; tool: string; branch: string; commit_sha: string | null;
  decision: "pass" | "block"; results_total: number; blocking_count: number; monitor_count: number;
  items: GateItem[]; received_at: string;
}
export interface Finding {
  id: string; asset_id: string; asset_name: string; tool: string; category: FindingCategory;
  rule_id: string; title: string; severity: FindingSeverity; path: string; start_line: number | null;
  status: FindingStatus; first_seen_at: string; last_seen_at: string; version: number;
  /** Remediation deadline: only open findings of a severity with an SLA. */
  due_at: string | null;
}
export type SlaDays = Record<FindingSeverity, number | null>;
export interface FindingSla { days: SlaDays; version: number; default: boolean }
export interface SeverityMetric {
  severity: FindingSeverity; open: number; overdue: number; due_soon: number; sla_days: number | null;
  mean_days_to_fix: number | null; fixed_in_period: number;
}
export interface TrendPoint { week_start: string; open: number; new: number; fixed: number }
export interface FindingMetrics {
  generated_at: string; weeks: number; open: number; overdue: number; due_soon: number;
  within_sla_pct: number | null; new_in_period: number; fixed_in_period: number;
  oldest_open_days: number | null; by_severity: SeverityMetric[]; trend: TrendPoint[];
}
export interface FindingPage { total: number; items: Finding[] }
export interface FindingEvent {
  kind: "detected" | "fixed" | "reopened" | "triaged"; from_status: string | null; to_status: FindingStatus;
  reason: string | null; actor: string; actor_email: string | null; scan_id: string | null; occurred_at: string;
}
export interface FindingDetail extends Finding {
  message: string; end_line: number | null; cwe: string[]; cve: string | null; package: string | null;
  installed_version: string | null; fixed_version: string | null; help_uri: string | null;
  fixed_at: string | null; triage_reason: string | null; triaged_by_email: string | null;
  triaged_at: string | null; default_branch: string | null; systems: { id: string; name: string }[];
  events: FindingEvent[];
}

/** POST a file's text as-is (a SARIF report), with the same CSRF handling as api(). */
export async function uploadJson<T>(path: string, raw: string): Promise<T> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    throw new ApiError(422, "sarif_invalid");
  }
  return api<T>("POST", path, parsed);
}

/** Where the customer's CI sends SARIF: same origin as the app, under /api. */
export function ingestUrl(): string {
  return `${window.location.origin}/api/v1/ingest/sarif`;
}
