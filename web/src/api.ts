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

export interface Org { id: string; name: string; locale: string; mfa_required: boolean; role: RoleName }
export interface Me {
  id: string; email: string; email_verified: boolean; display_name: string; mfa: boolean;
  organizations: Org[];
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
};
