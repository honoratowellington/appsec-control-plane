import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import {
  api, CAN, CRITICALITIES, DATA_CLASSES, type Asset, type Member, type OwnerEvent,
  type FindingPage, type SystemDetail as Detail,
} from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { CritBadge, errorText, Forbidden, SevBadge } from "./common";
import { EffectivePolicyCard } from "./Policies";
import { LoadState } from "./States";

export function SystemDetail() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { org } = useSession();
  const allowed = !!org && CAN.readInventory(org.role);
  const base = org ? `/v1/orgs/${org.id}/systems/${id}` : "";
  const [load, retry] = useApi<Detail>(allowed ? base : null);
  if (!org || !allowed) return <Forbidden title={t("modules.systems")} />;
  const manage = CAN.manageInventory(org.role);

  return (
    <>
      <nav aria-label={t("common.breadcrumb")} className="breadcrumb">
        <Link to="/systems">{t("modules.systems")}</Link>
      </nav>
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (
        <SystemView key={load.data.version} s={load.data} orgId={org.id} manage={manage && load.data.status === "active"} reload={retry} />
      )}
    </>
  );
}

function SystemView({ s, orgId, manage, reload }: { s: Detail; orgId: string; manage: boolean; reload: () => void }) {
  const { t, i18n } = useTranslation();
  const base = `/v1/orgs/${orgId}/systems/${s.id}`;
  const [history] = useApi<OwnerEvent[]>(`${base}/owners/history`);
  return (
    <>
      <header className="page-header">
        <h1>{s.name}</h1>
        <p className="page-header__intro">
          <CritBadge value={s.criticality} /> · {t(`dataClass.${s.data_classification}`)} ·{" "}
          {t(`systems.status.${s.status}`)}
        </p>
        {s.status === "decommissioned" && (
          <p className="callout callout--warn" role="note">
            {t("systems.decommissionedNote", {
              date: new Date(s.decommissioned_at ?? "").toLocaleDateString(i18n.language),
              reason: s.decommission_reason,
            })}
          </p>
        )}
      </header>
      <div className="grid grid--2">
        {manage ? <EditSystem s={s} orgId={orgId} reload={reload} /> : <ReadSystem s={s} />}
        <EffectivePolicyCard orgId={orgId} systemId={s.id} withLink />
        <SystemFindings systemId={s.id} orgId={orgId} />
        <LinkedAssets s={s} orgId={orgId} manage={manage} reload={reload} />
        <Assignees s={s} orgId={orgId} manage={manage} reload={reload} />
        <section className="card" aria-labelledby="hist-h">
          <h2 id="hist-h">{t("systems.ownerHistory")}</h2>
          {history.kind === "ready" && (history.data.length === 0 ? <p className="muted">{t("systems.noHistory")}</p> : (
            <ol className="timeline">
              {history.data.map((h, i) => (
                <li key={i}>
                  <time>{new Date(h.changed_at).toLocaleString(i18n.language)}</time>{" "}
                  {t(`systems.ownerKind.${h.owner_kind}`)}: <strong>{h.user_email ?? t("common.none")}</strong>
                  <span className="muted"> · {t("systems.changedBy", { who: h.changed_by_email ?? h.changed_by })}</span>
                </li>
              ))}
            </ol>
          ))}
        </section>
        {manage && <Decommission s={s} orgId={orgId} reload={reload} />}
      </div>
    </>
  );
}

function ReadSystem({ s }: { s: Detail }) {
  const { t } = useTranslation();
  return (
    <section className="card" aria-labelledby="info-h">
      <h2 id="info-h">{t("systems.details")}</h2>
      <dl className="dl">
        <dt>{t("systems.description")}</dt><dd>{s.description || t("common.none")}</dd>
        <dt>{t("systems.businessOwner")}</dt><dd>{s.business_owner_email ?? t("common.none")}</dd>
        <dt>{t("systems.technicalOwner")}</dt><dd>{s.technical_owner_email ?? t("common.none")}</dd>
      </dl>
    </section>
  );
}

function EditSystem({ s, orgId, reload }: { s: Detail; orgId: string; reload: () => void }) {
  const { t } = useTranslation();
  const [members] = useApi<Member[]>(`/v1/orgs/${orgId}/members`);
  const [form, setForm] = useState({
    name: s.name, description: s.description, criticality: s.criticality,
    data_classification: s.data_classification,
    business_owner_id: s.business_owner_id ?? "", technical_owner_id: s.technical_owner_id ?? "",
  });
  const [msg, setMsg] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      await api("PATCH", `/v1/orgs/${orgId}/systems/${s.id}`, {
        ...form, version: s.version,
        business_owner_id: form.business_owner_id || null,
        technical_owner_id: form.technical_owner_id || null,
      });
      setMsg(null);
      reload();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  const ownerOptions = members.kind === "ready" ? members.data : [];

  return (
    <form className="card form-grid" onSubmit={save} aria-labelledby="edit-h">
      <h2 id="edit-h">{t("systems.details")}</h2>
      <label className="field field--full"><span>{t("systems.name")}</span>
        <input required maxLength={200} value={form.name} onChange={set("name")} /></label>
      <label className="field"><span>{t("systems.criticality")}</span>
        <select value={form.criticality} onChange={set("criticality")}>
          {CRITICALITIES.map((c) => <option key={c} value={c}>{t(`criticality.${c}`)}</option>)}
        </select></label>
      <label className="field"><span>{t("systems.dataClass")}</span>
        <select value={form.data_classification} onChange={set("data_classification")}>
          {DATA_CLASSES.map((c) => <option key={c} value={c}>{t(`dataClass.${c}`)}</option>)}
        </select></label>
      {(["business_owner_id", "technical_owner_id"] as const).map((k) => (
        <label className="field" key={k}>
          <span>{t(k === "business_owner_id" ? "systems.businessOwner" : "systems.technicalOwner")}</span>
          <select value={form[k]} onChange={set(k)}>
            <option value="">{t("common.none")}</option>
            {ownerOptions.map((m) => <option key={m.user_id} value={m.user_id}>{m.email}</option>)}
          </select>
        </label>
      ))}
      <label className="field field--full"><span>{t("systems.description")}</span>
        <textarea maxLength={2000} rows={3} value={form.description} onChange={set("description")} /></label>
      {msg && <p role="alert" className="state state--error field--full">{msg}</p>}
      <div className="field--full"><button type="submit" className="button button--primary">{t("common.save")}</button></div>
    </form>
  );
}

function LinkedAssets({ s, orgId, manage, reload }: { s: Detail; orgId: string; manage: boolean; reload: () => void }) {
  const { t } = useTranslation();
  const [all] = useApi<Asset[]>(manage ? `/v1/orgs/${orgId}/assets` : null);
  const [pick, setPick] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const linked = new Set(s.assets.map((a) => a.id));
  const options = all.kind === "ready" ? all.data.filter((a) => !linked.has(a.id)) : [];

  async function call(method: "PUT" | "DELETE", assetId: string) {
    try {
      await api(method, `/v1/orgs/${orgId}/systems/${s.id}/assets/${assetId}`);
      setMsg(null);
      setPick("");
      reload();
    } catch (err) {
      setMsg(errorText(err));
    }
  }

  return (
    <section className="card" aria-labelledby="assets-h">
      <h2 id="assets-h">{t("systems.linkedAssets")}</h2>
      {s.assets.length === 0 ? <p className="muted">{t("systems.noAssets")}</p> : (
        <ul className="list">
          {s.assets.map((a) => (
            <li key={a.id}>
              <span><span className="badge badge--outline">{t(`assetKind.${a.kind}`)}</span> {a.name}</span>
              {manage && <button type="button" onClick={() => void call("DELETE", a.id)}>{t("systems.unlink")}</button>}
            </li>
          ))}
        </ul>
      )}
      {manage && (
        <div className="inline-form">
          <label className="field"><span>{t("systems.linkAsset")}</span>
            <select value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">{t("common.choose")}</option>
              {options.map((a) => <option key={a.id} value={a.id}>{`${a.name} (${t(`assetKind.${a.kind}`)})`}</option>)}
            </select></label>
          <button type="button" disabled={!pick} onClick={() => void call("PUT", pick)}>{t("systems.link")}</button>
        </div>
      )}
      {msg && <p role="alert" className="state state--error">{msg}</p>}
    </section>
  );
}

function Assignees({ s, orgId, manage, reload }: { s: Detail; orgId: string; manage: boolean; reload: () => void }) {
  const { t } = useTranslation();
  const [members] = useApi<Member[]>(manage ? `/v1/orgs/${orgId}/members` : null);
  const [pick, setPick] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const assigned = new Set(s.assignees.map((a) => a.user_id));
  const options = members.kind === "ready" ? members.data.filter((m) => m.role === "developer" && !assigned.has(m.user_id)) : [];

  async function call(method: "PUT" | "DELETE", userId: string) {
    try {
      await api(method, `/v1/orgs/${orgId}/systems/${s.id}/assignments/${userId}`);
      setMsg(null);
      setPick("");
      reload();
    } catch (err) {
      setMsg(errorText(err));
    }
  }

  return (
    <section className="card" aria-labelledby="assign-h">
      <h2 id="assign-h">{t("systems.developers")}</h2>
      <p className="muted small">{t("systems.developersHint")}</p>
      {s.assignees.length === 0 ? <p className="muted">{t("systems.noDevelopers")}</p> : (
        <ul className="list">
          {s.assignees.map((a) => (
            <li key={a.user_id}>
              <span>{a.email}</span>
              {manage && <button type="button" onClick={() => void call("DELETE", a.user_id)}>{t("systems.unassign")}</button>}
            </li>
          ))}
        </ul>
      )}
      {manage && (
        <div className="inline-form">
          <label className="field"><span>{t("systems.assignDeveloper")}</span>
            <select value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">{t("common.choose")}</option>
              {options.map((m) => <option key={m.user_id} value={m.user_id}>{m.email}</option>)}
            </select></label>
          <button type="button" disabled={!pick} onClick={() => void call("PUT", pick)}>{t("systems.assign")}</button>
        </div>
      )}
      {msg && <p role="alert" className="state state--error">{msg}</p>}
    </section>
  );
}

function Decommission({ s, orgId, reload }: { s: Detail; orgId: string; reload: () => void }) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await api("POST", `/v1/orgs/${orgId}/systems/${s.id}/decommission`, { reason, version: s.version });
      reload();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  return (
    <form className="card card--danger" onSubmit={submit} aria-labelledby="decom-h">
      <h2 id="decom-h">{t("systems.decommission")}</h2>
      <p className="muted small">{t("systems.decommissionHint")}</p>
      <label className="field"><span>{t("systems.reason")}</span>
        <textarea required minLength={10} maxLength={2000} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      {msg && <p role="alert" className="state state--error">{msg}</p>}
      <button type="submit" className="button--danger" disabled={reason.trim().length < 10}>{t("systems.decommission")}</button>
    </form>
  );
}

/** Open vulnerabilities of the repositories linked to this system (ADR-0021). */
function SystemFindings({ systemId, orgId }: { systemId: string; orgId: string }) {
  const { t } = useTranslation();
  const [load] = useApi<FindingPage>(`/v1/orgs/${orgId}/findings?system_id=${systemId}&limit=5`);
  if (load.kind !== "ready") return null;
  return (
    <section className="card" aria-labelledby="sf-h">
      <h2 id="sf-h">{t("code.systemCard")}</h2>
      {load.data.total === 0 ? <p className="muted">{t("code.systemCardEmpty")}</p> : (
        <>
          <p className="small muted">{t("code.systemCardBody")} {t("code.count", { count: load.data.total })}</p>
          <ul className="list">
            {load.data.items.map((f) => (
              <li key={f.id}><SevBadge value={f.severity} /> <Link to={`/findings/${f.id}`}>{f.title}</Link></li>
            ))}
          </ul>
          <p><Link to={`/findings?system=${systemId}`}>{t("code.seeAll")}</Link></p>
        </>
      )}
    </section>
  );
}
