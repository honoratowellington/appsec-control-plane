import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import i18n from "../i18n";
import { api, ApiError, CAN, ROLES, type ConsultantGrant, type Invitation, type Member, type Org, type RoleName } from "../api";
import { downloadText, today } from "../components/csv";
import { useDialog } from "../components/Dialog";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { LoadState } from "./States";

function errorText(e: unknown): string {
  const code = e instanceof ApiError ? e.code : "generic";
  return i18n.t(`errors.${code}`, { defaultValue: i18n.t("errors.generic") });
}

export function Admin() {
  const { t } = useTranslation();
  const { org } = useSession();
  if (!org) return null;
  if (!CAN.readMembers(org.role)) {
    return (
      <>
        <header className="page-header"><h1>{t("modules.admin")}</h1></header>
        <p role="alert" className="state state--error">{t("errors.forbidden")}</p>
      </>
    );
  }
  return (
    <>
      <header className="page-header">
        <h1>{t("modules.admin")}</h1>
        <p className="page-header__intro">{org.name}</p>
      </header>
      <div className="stack">
        {CAN.updateOrg(org.role) && <OrgSettings org={org} />}
        <Members org={org} />
        {CAN.manageMembers(org.role) && <Invitations org={org} />}
        <ConsultantGrants org={org} />
        {CAN.exportOrg(org.role) && <OrgExport org={org} />}
      </div>
    </>
  );
}

/** Everything the organization holds, in one JSON file (LGPD, end of contract). Audited. */
function OrgExport({ org }: { org: Org }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  async function run() {
    setBusy(true);
    setMsg(null);
    try {
      const data = await api<unknown>("GET", `/v1/orgs/${org.id}/export`);
      downloadText(`organizacao-${today()}.json`, JSON.stringify(data, null, 1), "application/json");
      setMsg({ tone: "ok", text: t("admin.exportDone") });
    } catch (e) {
      setMsg({ tone: "error", text: errorText(e) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card" aria-labelledby="export-h">
      <h2 id="export-h">{t("admin.exportTitle")}</h2>
      <p className="small">{t("admin.exportBody")}</p>
      <p className="small muted">{t("admin.exportExcluded")}</p>
      {msg && <p role={msg.tone === "error" ? "alert" : "status"} className={msg.tone === "error" ? "state state--error" : "muted"}>{msg.text}</p>}
      <button type="button" onClick={() => void run()} disabled={busy}>{busy ? t("state.loading") : t("admin.exportButton")}</button>
    </section>
  );
}

function OrgSettings({ org }: { org: Org }) {
  const { t } = useTranslation();
  const { reload } = useSession();
  const dialog = useDialog();
  const [msg, setMsg] = useState<string | null>(null);
  async function toggle() {
    if (org.mfa_required && !(await dialog.confirm({
      title: t("admin.disableMfa"), body: t("admin.mfaOffConfirm"), confirmLabel: t("admin.disableMfa"), tone: "danger",
    }))) return;
    try {
      await api("PATCH", `/v1/orgs/${org.id}`, { mfa_required: !org.mfa_required });
      await reload();
      setMsg(null);
    } catch (e) {
      setMsg(errorText(e));
    }
  }
  return (
    <section className="card" aria-labelledby="sec-h">
      <h2 id="sec-h">{t("admin.security")}</h2>
      <SsoStatus orgId={org.id} />
      <p>
        {t("admin.mfa")}:{" "}
        <span className={`badge ${org.mfa_required ? "badge--info" : "badge--warn"}`}>
          {t(org.mfa_required ? "admin.mfaOn" : "admin.mfaOff")}
        </span>
      </p>
      <button type="button" onClick={toggle}>{t(org.mfa_required ? "admin.disableMfa" : "admin.enableMfa")}</button>
      {msg && <p role="alert" className="state state--error">{msg}</p>}
    </section>
  );
}

function SsoStatus({ orgId }: { orgId: string }) {
  const { t } = useTranslation();
  const [load] = useApi<Org>(`/v1/orgs/${orgId}`);
  const sso = load.kind === "ready" ? load.data.sso : null;
  return (
    <p>
      {t("admin.sso")}:{" "}
      {sso ? (
        <>
          <span className="badge badge--info">{t(sso.required ? "admin.ssoRequired" : "admin.ssoOn")}</span>{" "}
          <span className="muted">{t("admin.ssoDomains", { domains: sso.domains.join(", ") })}
            {sso.idp_mfa ? ` · ${t("admin.ssoMfa")}` : ""}</span>
        </>
      ) : (
        <span className="muted">{t("admin.ssoOff")}</span>
      )}
    </p>
  );
}

function Members({ org }: { org: Org }) {
  const { t } = useTranslation();
  const { state } = useSession();
  const [load, retry] = useApi<Member[]>(`/v1/orgs/${org.id}/members`);
  const [msg, setMsg] = useState<string | null>(null);
  const manage = CAN.manageMembers(org.role);
  const dialog = useDialog();
  const myId = state.kind === "ready" ? state.me.id : "";

  async function change(m: Member, role: RoleName) {
    try {
      await api("PATCH", `/v1/orgs/${org.id}/members/${m.user_id}`, { role, version: m.version });
      setMsg(null);
    } catch (e) {
      setMsg(errorText(e));
    }
    retry();
  }
  async function remove(m: Member) {
    if (!(await dialog.confirm({
      title: t("admin.removeTitle"), body: t("admin.removeConfirm", { email: m.email }),
      confirmLabel: t("admin.remove"), tone: "danger",
    }))) return;
    try {
      await api("DELETE", `/v1/orgs/${org.id}/members/${m.user_id}`);
      setMsg(null);
    } catch (e) {
      setMsg(errorText(e));
    }
    retry();
  }

  return (
    <section className="card" aria-labelledby="members-h">
      <h2 id="members-h">{t("admin.members")}</h2>
      {msg && <p role="alert" className="state state--error">{msg}</p>}
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("admin.members")}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">{t("admin.email")}</th>
                <th scope="col">{t("admin.role")}</th>
                {manage && <th scope="col"><span className="visually-hidden">{t("admin.actions")}</span></th>}
              </tr>
            </thead>
            <tbody>
              {load.data.map((m) => (
                <tr key={m.user_id}>
                  <th scope="row">
                    {m.email}
                    {m.user_id === myId && <span className="muted"> ({t("admin.you")})</span>}
                  </th>
                  <td>
                    {manage ? (
                      <select
                        aria-label={t("admin.roleFor", { email: m.email })}
                        value={m.role}
                        onChange={(e) => void change(m, e.target.value as RoleName)}
                      >
                        {ROLES.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
                      </select>
                    ) : (
                      t(`roles.${m.role}`)
                    )}
                  </td>
                  {manage && (
                    <td className="actions">
                      <button type="button" className="button--danger" onClick={() => void remove(m)}>
                        {t("admin.remove")}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Invitations({ org }: { org: Org }) {
  const { t } = useTranslation();
  const [load, retry] = useApi<Invitation[]>(`/v1/orgs/${org.id}/invitations`);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<RoleName>("developer");
  const [link, setLink] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function invite(e: FormEvent) {
    e.preventDefault();
    try {
      const inv = await api<Invitation>("POST", `/v1/orgs/${org.id}/invitations`, { email, role });
      setLink(`${window.location.origin}/invite#${inv.token}`);
      setEmail("");
      setMsg(null);
      retry();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  async function revoke(inv: Invitation) {
    try {
      await api("DELETE", `/v1/orgs/${org.id}/invitations/${inv.id}`);
    } catch (err) {
      setMsg(errorText(err));
    }
    retry();
  }

  return (
    <section className="card" aria-labelledby="inv-h">
      <h2 id="inv-h">{t("admin.invitations")}</h2>
      <form className="inline-form" onSubmit={invite}>
        <label className="field">
          <span>{t("admin.email")}</span>
          <input type="email" required maxLength={320} value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          <span>{t("admin.role")}</span>
          <select value={role} onChange={(e) => setRole(e.target.value as RoleName)}>
            {ROLES.map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}
          </select>
        </label>
        <button className="button button--primary" type="submit">{t("admin.invite")}</button>
      </form>
      {msg && <p role="alert" className="state state--error">{msg}</p>}
      {link && (
        <div className="callout" role="status">
          <p>{t("admin.linkOnce")}</p>
          <code className="break">{link}</code>
          <button type="button" onClick={() => void navigator.clipboard?.writeText(link)}>{t("admin.copy")}</button>
        </div>
      )}
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && load.data.length > 0 && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("admin.invitations")}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">{t("admin.email")}</th>
                <th scope="col">{t("admin.role")}</th>
                <th scope="col">{t("admin.status")}</th>
                <th scope="col">{t("admin.expires")}</th>
                <th scope="col"><span className="visually-hidden">{t("admin.actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {load.data.map((inv) => (
                <tr key={inv.id}>
                  <th scope="row">{inv.email}</th>
                  <td>{t(`roles.${inv.role}`)}</td>
                  <td><span className="badge badge--muted">{t(`inviteStatus.${inv.status}`)}</span></td>
                  <td>{new Date(inv.expires_at).toLocaleString()}</td>
                  <td className="actions">
                    {inv.status === "pending" && (
                      <button type="button" onClick={() => void revoke(inv)}>{t("admin.revoke")}</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const GRANT_TONE: Record<ConsultantGrant["status"], string> = {
  active: "badge--info", expired: "badge--muted", revoked: "badge--outline",
};

/** Time-boxed access for an external consultant (IAM-05). Only members grant; consultants never do. */
function ConsultantGrants({ org }: { org: Org }) {
  const { t, i18n } = useTranslation();
  const dialog = useDialog();
  const [load, retry] = useApi<ConsultantGrant[]>(`/v1/orgs/${org.id}/consultant-grants`);
  const [form, setForm] = useState({ email: "", role: "auditor" as ConsultantGrant["role"], days: 30, reason: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const canGrant = CAN.manageMembers(org.role) && org.access !== "consultant";

  async function grant(e: FormEvent) {
    e.preventDefault();
    try {
      await api("POST", `/v1/orgs/${org.id}/consultant-grants`, form);
      setDone(t("grants.created", { email: form.email, days: form.days }));
      setForm({ ...form, email: "", reason: "" });
      setMsg(null);
      retry();
    } catch (err) {
      setDone(null);
      setMsg(errorText(err));
    }
  }
  async function revoke(g: ConsultantGrant) {
    if (!(await dialog.confirm({
      title: t("grants.revokeTitle"), body: t("grants.revokeBody", { email: g.email }),
      confirmLabel: t("admin.revoke"), tone: "danger",
    }))) return;
    try {
      await api("DELETE", `/v1/orgs/${org.id}/consultant-grants/${g.id}`);
      setMsg(null);
    } catch (err) {
      setMsg(errorText(err));
    }
    retry();
  }

  return (
    <section className="card" aria-labelledby="grants-h">
      <h2 id="grants-h">{t("grants.title")}</h2>
      <p className="muted">{t("grants.intro")}</p>
      {canGrant && (
        <form className="form-grid" onSubmit={grant} aria-label={t("grants.form")}>
          <label className="field"><span>{t("grants.email")}</span>
            <input type="email" required maxLength={320} value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label className="field"><span>{t("admin.role")}</span>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as ConsultantGrant["role"] })}>
              <option value="auditor">{t("roles.auditor")}</option>
              <option value="appsec">{t("roles.appsec")}</option>
            </select></label>
          <label className="field"><span>{t("grants.days")}</span>
            <input type="number" required min={1} max={90} value={form.days}
              onChange={(e) => setForm({ ...form, days: Number(e.target.value) })} /></label>
          <label className="field field--full"><span>{t("grants.reason")}</span>
            <textarea required rows={2} minLength={10} maxLength={1000} value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })} /></label>
          <div className="field--full">
            <button type="submit" className="button button--primary">{t("grants.grant")}</button>
          </div>
        </form>
      )}
      {msg && <p role="alert" className="state state--error">{msg}</p>}
      {done && <p role="status" className="muted">{done}</p>}
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (load.data.length === 0 ? <p className="muted">{t("grants.empty")}</p> : (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("grants.title")}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">{t("admin.email")}</th>
                <th scope="col">{t("admin.role")}</th>
                <th scope="col">{t("admin.status")}</th>
                <th scope="col">{t("admin.expires")}</th>
                <th scope="col">{t("grants.reasonCol")}</th>
                {canGrant && <th scope="col"><span className="visually-hidden">{t("admin.actions")}</span></th>}
              </tr>
            </thead>
            <tbody>
              {load.data.map((g) => (
                <tr key={g.id}>
                  <th scope="row">{g.email}</th>
                  <td>{t(`roles.${g.role}`)}</td>
                  <td><span className={`badge ${GRANT_TONE[g.status]}`}>{t(`grants.status.${g.status}`)}</span></td>
                  <td>{new Date(g.expires_at).toLocaleString(i18n.language)}</td>
                  <td className="break">{g.reason}</td>
                  {canGrant && (
                    <td className="actions">
                      {g.status === "active" && (
                        <button type="button" className="button--danger" onClick={() => void revoke(g)}>{t("admin.revoke")}</button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </section>
  );
}
