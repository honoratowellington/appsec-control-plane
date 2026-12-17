import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet, Route, Routes, useParams } from "react-router-dom";
import {
  api, CONTRACT_STATUSES, type ContractStatus, type PlatformAuditEvent, type PlatformCustomer,
  type PlatformOverview, type PlatformStaff, type PortfolioEntry,
} from "../api";
import { useDialog } from "../components/Dialog";
import { LOCALES, type Locale } from "../i18n";
import { errorText, Stat } from "../pages/common";
import { LoadState } from "../pages/States";
import { useSession } from "../session";
import { useApi } from "../useApi";

/**
 * Owner console (OWN-01): its own shell and routes, no tenant navigation, no organization
 * selector. The API has no Owner access to systems, assets, policies, members or audit logs.
 */
export function OwnerConsole() {
  const { state } = useSession();
  const { t } = useTranslation();
  const me = state.kind === "ready" ? state.me : null;
  if (!me?.platform_roles?.includes("platform_owner")) {
    return (
      <div className="centered">
        <div className="card card--narrow">
          <h1>{t("notFound.title")}</h1>
          <Link to="/">{t("notFound.back")}</Link>
        </div>
      </div>
    );
  }
  return (
    <Routes>
      <Route element={<OwnerShell />}>
        <Route index element={<OwnerOverview />} />
        <Route path="customers" element={<Customers />} />
        <Route path="customers/:id" element={<CustomerDetail />} />
        <Route path="staff" element={<Staff />} />
        <Route path="portfolio" element={<Portfolio />} />
        <Route path="audit" element={<OwnerAudit />} />
      </Route>
    </Routes>
  );
}

const NAV = [
  { to: "/owner", key: "overview", end: true }, { to: "/owner/customers", key: "customers" },
  { to: "/owner/portfolio", key: "portfolio" }, { to: "/owner/staff", key: "staff" },
  { to: "/owner/audit", key: "audit" },
];

function OwnerShell() {
  const { t, i18n } = useTranslation();
  const { state, logout } = useSession();
  const me = state.kind === "ready" ? state.me : null;
  return (
    <div className="owner">
      <a className="skip-link" href="#owner-main">{t("app.skip")}</a>
      <header className="owner__top">
        <span className="owner__brand">{t("owner.brand")}</span>
        <span className="badge badge--warn">{t("owner.segregated")}</span>
        <label className="owner__lang">
          <span className="visually-hidden">{t("lang.label")}</span>
          <select value={i18n.language} onChange={(e) => void i18n.changeLanguage(e.target.value as Locale)}>
            {LOCALES.map((l) => <option key={l} value={l}>{t(`lang.${l}`)}</option>)}
          </select>
        </label>
        {me && <span className="topbar__email" title={me.email}>{me.email}</span>}
        {(me?.organizations.length ?? 0) > 0 && <Link to="/" className="owner__portal">{t("owner.toPortal")}</Link>}
        <button type="button" onClick={() => void logout()}>{t("user.logout")}</button>
      </header>
      <nav className="owner__nav" aria-label={t("owner.brand")}>
        <ul>
          {NAV.map((n) => (
            <li key={n.key}><NavLink to={n.to} end={n.end}>{t(`owner.nav.${n.key}`)}</NavLink></li>
          ))}
        </ul>
      </nav>
      <main id="owner-main" className="content owner__main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

function OwnerOverview() {
  const { t } = useTranslation();
  const [load, retry] = useApi<PlatformOverview>("/v1/platform/overview");
  return (
    <>
      <header className="page-header">
        <h1>{t("owner.nav.overview")}</h1>
        <p className="page-header__intro">{t("owner.intro")}</p>
      </header>
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (
        <>
          <section className="stats" aria-label={t("owner.capacity")}>
            <Stat label={t("owner.stat.customers")} value={load.data.customers} />
            <Stat label={t("owner.stat.active7d")} value={load.data.active_customers_7d} hint={t("owner.stat.active7dHint")} />
            <Stat label={t("owner.stat.members")} value={load.data.members_active} />
            <Stat label={t("owner.stat.systems")} value={load.data.systems_active} />
            <Stat label={t("owner.stat.assets")} value={load.data.assets_active} />
            <Stat label={t("owner.stat.grants")} value={load.data.active_consultant_grants} />
          </section>
          <div className="grid grid--2">
            <section className="card" aria-labelledby="own-contracts">
              <h2 id="own-contracts">{t("owner.contracts")}</h2>
              <dl className="dl">
                {[...CONTRACT_STATUSES, "none"].map((s) => (
                  <div key={s} className="dl__row">
                    <dt>{t(`owner.contract.${s}`)}</dt><dd>{load.data.customers_by_contract[s] ?? 0}</dd>
                  </div>
                ))}
              </dl>
            </section>
            <section className="card" aria-labelledby="own-health">
              <h2 id="own-health">{t("owner.health")}</h2>
              <dl className="dl">
                <dt>{t("owner.database")}</dt><dd><span className="badge badge--info">{t("owner.ok")}</span></dd>
                <dt>{t("owner.apiVersion")}</dt><dd><code>{load.data.api_version}</code></dd>
                <dt>{t("owner.schemaVersion")}</dt><dd><code>{load.data.schema_version}</code></dd>
              </dl>
              <p className="muted small">{t("owner.healthNote")}</p>
            </section>
            <section className="card" aria-labelledby="own-fin">
              <h2 id="own-fin">{t("owner.finance")}</h2>
              <p><span className="badge badge--muted">{t("owner.unavailable")}</span></p>
              <p className="muted">{t("owner.financeNote")}</p>
            </section>
          </div>
        </>
      )}
    </>
  );
}

function ContractBadge({ status }: { status: ContractStatus | null }) {
  const { t } = useTranslation();
  const tone = status === "active" ? "badge--info" : status === "suspended" || status === "ended" ? "badge--warn" : "badge--outline";
  return <span className={`badge ${tone}`}>{t(`owner.contract.${status ?? "none"}`)}</span>;
}

function when(v: string | null, lang: string, none: string): string {
  return v ? new Date(v).toLocaleDateString(lang) : none;
}

function Customers() {
  const { t, i18n } = useTranslation();
  const [q, setQ] = useState("");
  const path = `/v1/platform/customers${q.trim() ? `?${new URLSearchParams({ q: q.trim() })}` : ""}`;
  const [load, retry] = useApi<PlatformCustomer[]>(path);
  return (
    <>
      <header className="page-header">
        <h1>{t("owner.nav.customers")}</h1>
        <p className="page-header__intro">{t("owner.customersIntro")}</p>
      </header>
      <section className="card">
        <div className="toolbar">
          <label className="field field--inline"><span>{t("common.search")}</span>
            <input type="search" value={q} maxLength={200} onChange={(e) => setQ(e.target.value)} /></label>
        </div>
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? <p className="muted">{t("owner.noCustomers")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("owner.nav.customers")}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t("owner.customer")}</th>
                  <th scope="col">{t("owner.contractCol")}</th>
                  <th scope="col" className="num">{t("owner.stat.members")}</th>
                  <th scope="col" className="num">{t("owner.stat.systems")}</th>
                  <th scope="col" className="num">{t("owner.stat.assets")}</th>
                  <th scope="col" className="num">{t("owner.stat.grants")}</th>
                  <th scope="col">{t("owner.lastActivity")}</th>
                </tr>
              </thead>
              <tbody>
                {load.data.map((c) => (
                  <tr key={c.org_id}>
                    <th scope="row"><Link to={`/owner/customers/${c.org_id}`}>{c.name}</Link></th>
                    <td><ContractBadge status={c.contract?.status ?? null} /></td>
                    <td className="num">{c.members_active}</td>
                    <td className="num">{c.systems_active}</td>
                    <td className="num">{c.assets_active}</td>
                    <td className="num">{c.active_consultant_grants}</td>
                    <td>{when(c.last_activity_at, i18n.language, "—")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>
    </>
  );
}

function CustomerDetail() {
  const { t, i18n } = useTranslation();
  const { id = "" } = useParams();
  const [load, retry] = useApi<PlatformCustomer>(`/v1/platform/customers/${id}`);
  return (
    <>
      <nav aria-label={t("common.breadcrumb")} className="breadcrumb"><Link to="/owner/customers">{t("owner.nav.customers")}</Link></nav>
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (
        <>
          <header className="page-header">
            <h1>{load.data.name}</h1>
            <p className="page-header__intro">
              <ContractBadge status={load.data.contract?.status ?? null} /> · {t("owner.since", { date: when(load.data.created_at, i18n.language, "—") })}
            </p>
          </header>
          <div className="grid grid--2">
            <ContractForm key={load.data.contract?.version ?? 0} c={load.data} onSaved={retry} />
            <LimitsForm key={`l${load.data.entitlement_version}`} c={load.data} onSaved={retry} />
            <section className="card" aria-labelledby="usage-h">
              <h2 id="usage-h">{t("owner.usage")}</h2>
              <dl className="dl">
                <dt>{t("owner.stat.members")}</dt><dd>{load.data.members_active}</dd>
                <dt>{t("owner.stat.systems")}</dt><dd>{load.data.systems_active}</dd>
                <dt>{t("owner.stat.assets")}</dt><dd>{load.data.assets_active}</dd>
                <dt>{t("owner.stat.grants")}</dt><dd>{load.data.active_consultant_grants}</dd>
                <dt>{t("owner.mfa")}</dt><dd>{t(load.data.mfa_required ? "admin.mfaOn" : "admin.mfaOff")}</dd>
                <dt>{t("owner.lastActivity")}</dt><dd>{when(load.data.last_activity_at, i18n.language, "—")}</dd>
              </dl>
              <p className="muted small">{t("owner.noTechnical")}</p>
            </section>
          </div>
        </>
      )}
    </>
  );
}

function LimitsForm({ c, onSaved }: { c: PlatformCustomer; onSaved: () => void }) {
  const { t } = useTranslation();
  const [max, setMax] = useState(String(c.max_code_repositories));
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await api("PUT", `/v1/platform/customers/${c.org_id}/entitlements`, {
        base_version: c.entitlement_version, max_code_repositories: Number(max),
      });
      setMsg({ ok: true, text: t("owner.limitSaved") });
      onSaved();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err) });
    }
  }
  return (
    <form className="card form-grid" onSubmit={save} aria-labelledby="limits-h">
      <h2 id="limits-h" className="field--full">{t("owner.limitsTitle")}</h2>
      <p className="field--full small">{t("owner.codeUsage", {
        used: c.code_repositories_active, max: c.max_code_repositories, open: c.findings_open,
      })}</p>
      <label className="field"><span>{t("owner.codeRepos")}</span>
        <input type="number" min={0} max={1000} required value={max} onChange={(e) => setMax(e.target.value)} />
        <small className="muted">{t("owner.limitHint")}</small></label>
      {msg && <p role={msg.ok ? "status" : "alert"} className={`field--full ${msg.ok ? "small" : "state state--error"}`}>{msg.text}</p>}
      <div className="field--full"><button type="submit" className="button button--primary">{t("common.save")}</button></div>
    </form>
  );
}

function ContractForm({ c, onSaved }: { c: PlatformCustomer; onSaved: () => void }) {
  const { t } = useTranslation();
  const k = c.contract;
  const [form, setForm] = useState({
    status: (k?.status ?? "trial") as ContractStatus, plan: k?.plan ?? "", starts_on: k?.starts_on ?? "",
    ends_on: k?.ends_on ?? "", notes: k?.notes ?? "",
  });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await api("PUT", `/v1/platform/customers/${c.org_id}/contract`, {
        base_version: k?.version ?? 0, ...form, starts_on: form.starts_on || null, ends_on: form.ends_on || null,
      });
      setMsg({ ok: true, text: t("owner.contractSaved") });
      onSaved();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err) });
    }
  }
  return (
    <form className="card form-grid" onSubmit={save} aria-labelledby="contract-h">
      <h2 id="contract-h">{t("owner.contractTitle")}</h2>
      <label className="field"><span>{t("owner.status")}</span>
        <select value={form.status} onChange={set("status")}>
          {CONTRACT_STATUSES.map((s) => <option key={s} value={s}>{t(`owner.contract.${s}`)}</option>)}
        </select></label>
      <label className="field"><span>{t("owner.plan")}</span>
        <input maxLength={100} value={form.plan} onChange={set("plan")} /></label>
      <label className="field"><span>{t("owner.startsOn")}</span>
        <input type="date" value={form.starts_on} onChange={set("starts_on")} /></label>
      <label className="field"><span>{t("owner.endsOn")}</span>
        <input type="date" value={form.ends_on} min={form.starts_on || undefined} onChange={set("ends_on")} /></label>
      <label className="field field--full"><span>{t("owner.notes")}</span>
        <textarea rows={3} maxLength={2000} value={form.notes} onChange={set("notes")} /></label>
      <p className="callout field--full" role="note">{t("owner.independent")}</p>
      {msg && <p role={msg.ok ? "status" : "alert"} className={`field--full ${msg.ok ? "muted" : "state state--error"}`}>{msg.text}</p>}
      <div className="field--full"><button type="submit" className="button button--primary">{t("common.save")}</button></div>
    </form>
  );
}

function Staff() {
  const { t, i18n } = useTranslation();
  const dialog = useDialog();
  const [load, retry] = useApi<PlatformStaff[]>("/v1/platform/staff");
  const [email, setEmail] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  async function add(e: FormEvent) {
    e.preventDefault();
    try {
      await api("POST", "/v1/platform/staff", { email, role: "consultant" });
      setEmail(""); setMsg(null); retry();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  async function remove(s: PlatformStaff) {
    const ok = await dialog.confirm({
      title: t("owner.removeConsultantTitle"), body: t("owner.removeConsultantBody", { email: s.email }),
      confirmLabel: t("admin.remove"), tone: "danger",
    });
    if (!ok) return;
    try {
      await api("DELETE", `/v1/platform/staff/${s.user_id}/${s.role}`);
      retry();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  return (
    <>
      <header className="page-header">
        <h1>{t("owner.nav.staff")}</h1>
        <p className="page-header__intro">{t("owner.staffIntro")}</p>
      </header>
      <section className="card" aria-labelledby="staff-add">
        <h2 id="staff-add">{t("owner.addConsultant")}</h2>
        <form className="inline-form" onSubmit={add}>
          <label className="field"><span>{t("admin.email")}</span>
            <input type="email" required maxLength={320} value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <button type="submit" className="button button--primary">{t("owner.addConsultant")}</button>
        </form>
        <p className="muted small">{t("owner.addConsultantHint")}</p>
        {msg && <p role="alert" className="state state--error">{msg}</p>}
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (
          <ul className="list">
            {load.data.map((s) => (
              <li key={`${s.user_id}:${s.role}`}>
                <span>
                  <strong>{s.email}</strong> <span className="badge badge--outline">{t(`owner.role.${s.role}`)}</span>
                  <span className="muted small"> · {when(s.granted_at, i18n.language, "")}</span>
                </span>
                {s.role === "consultant"
                  ? <button type="button" onClick={() => void remove(s)}>{t("admin.remove")}</button>
                  : <span className="muted small">{t("owner.ownerViaCli")}</span>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function Portfolio() {
  const { t, i18n } = useTranslation();
  const [load, retry] = useApi<PortfolioEntry[]>("/v1/platform/portfolio");
  return (
    <>
      <header className="page-header">
        <h1>{t("owner.nav.portfolio")}</h1>
        <p className="page-header__intro">{t("owner.portfolioIntro")}</p>
      </header>
      <section className="card">
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? <p className="muted">{t("owner.noPortfolio")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("owner.nav.portfolio")}>
            <table className="table">
              <thead><tr>
                <th scope="col">{t("owner.consultant")}</th><th scope="col">{t("owner.customer")}</th>
                <th scope="col">{t("admin.role")}</th><th scope="col">{t("owner.expires")}</th>
              </tr></thead>
              <tbody>
                {load.data.map((p) => (
                  <tr key={p.grant_id}>
                    <th scope="row">{p.consultant_email}</th>
                    <td><Link to={`/owner/customers/${p.org_id}`}>{p.customer}</Link></td>
                    <td>{t(`roles.${p.role}`)}</td>
                    <td>{when(p.expires_at, i18n.language, "—")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>
    </>
  );
}

function OwnerAudit() {
  const { t, i18n } = useTranslation();
  const [load, retry] = useApi<PlatformAuditEvent[]>("/v1/platform/audit");
  return (
    <>
      <header className="page-header">
        <h1>{t("owner.nav.audit")}</h1>
        <p className="page-header__intro">{t("owner.auditIntro")}</p>
      </header>
      <section className="card">
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? <p className="muted">{t("audit.empty")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("owner.nav.audit")}>
            <table className="table">
              <thead><tr>
                <th scope="col">{t("audit.when")}</th><th scope="col">{t("audit.action")}</th>
                <th scope="col">{t("audit.actor")}</th><th scope="col">{t("audit.detail")}</th>
              </tr></thead>
              <tbody>
                {load.data.map((e) => (
                  <tr key={e.id}>
                    <td>{new Date(e.occurred_at).toLocaleString(i18n.language)}</td>
                    <th scope="row"><code>{e.action}</code></th>
                    <td className="break">{e.actor}</td>
                    <td><code className="break">{JSON.stringify(e.detail)}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>
    </>
  );
}
