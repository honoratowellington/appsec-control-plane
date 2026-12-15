/** Thin API client. Cookies carry the session; the CSRF token is echoed in a header. */

export class ApiError extends Error {
  constructor(public status: number, public code: string) {
    super(`${status} ${code}`);
  }
}

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)acp_csrf=([^;]+)/);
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

export type RoleName = "org_admin" | "appsec" | "developer" | "auditor" | "billing";
export const ROLES: RoleName[] = ["org_admin", "appsec", "developer", "auditor", "billing"];

export interface Org {
  id: string; name: string; locale: string; mfa_required: boolean; role: RoleName;
  /** "consultant": reached through a customer's time-boxed grant (IAM-05). */
  access?: "member" | "consultant"; access_expires_at?: string | null;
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
  mode: "monitor" | "enforce";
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
