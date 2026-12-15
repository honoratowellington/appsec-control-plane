import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import i18n from "../i18n";
import { api, ApiError, CAN, ROLES, type Invitation, type Member, type Org, type RoleName } from "../api";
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
      </div>
    </>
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
