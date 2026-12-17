import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  api, CAN, CRITICALITIES, DATA_CLASSES, type Criticality, type DataClass, type InventorySummary,
  type SystemDetail, type SystemSummary,
} from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { CritBadge, errorText, Forbidden, Stat } from "./common";
import { LoadState } from "./States";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../components/Toast";
import { downloadCsv, toCsv, today } from "../components/csv";

/** CSV of the systems shown, with the same filters as the table. */
export function systemsCsv(rows: SystemSummary[]): string {
  return toCsv(
    ["name", "criticality", "data_classification", "business_owner", "technical_owner", "assets", "status", "description"],
    rows.map((x) => [x.name, x.criticality, x.data_classification, x.business_owner_email ?? "",
      x.technical_owner_email ?? "", String(x.asset_count), x.status, x.description]),
  );
}

export function Systems() {
  const { t } = useTranslation();
  const { org } = useSession();
  const [status, setStatus] = useState<"active" | "decommissioned" | "all">("active");
  const [q, setQ] = useState("");
  const [params0] = useSearchParams();
  const [unclassified, setUnclassified] = useState(() => params0.get("unclassified") === "1");
  const allowed = !!org && CAN.readInventory(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const params = new URLSearchParams({
    status, ...(q.trim() ? { q: q.trim() } : {}), ...(unclassified ? { unclassified: "true" } : {}),
  });
  const [load, retry] = useApi<SystemSummary[]>(allowed ? `${base}/systems?${params}` : null);
  const [summary, retrySummary] = useApi<InventorySummary>(allowed ? `${base}/inventory/summary` : null);
  const [creating, setCreating] = useState(() => params0.get("new") === "1");

  if (!org || !allowed) return <Forbidden title={t("modules.systems")} />;
  const manage = CAN.manageInventory(org.role);

  return (
    <>
      <header className="page-header page-header--actions">
        <div>
          <h1>{t("modules.systems")}</h1>
          <p className="page-header__intro">{t("systems.intro")}</p>
        </div>
        {manage && (
          <button type="button" className="button button--primary" onClick={() => setCreating((v) => !v)}
            aria-expanded={creating}>
            {t("systems.new")}
          </button>
        )}
      </header>

      {summary.kind === "ready" && (
        <section className="stats" aria-label={t("systems.summary")}>
          <Stat label={t("systems.statActive")} value={summary.data.systems_active} />
          <Stat label={t("systems.statUnclassified")} value={summary.data.systems_unclassified} />
          <Stat label={t("systems.statAssets")} value={summary.data.assets_unique} hint={t("systems.statAssetsHint")} />
          <Stat label={t("systems.statShared")} value={summary.data.assets_shared} />
          <Stat label={t("systems.statUnlinked")} value={summary.data.assets_unlinked} />
        </section>
      )}

      {org.role === "developer" && <p className="callout" role="note">{t("systems.devScope")}</p>}

      {creating && <CreateSystem orgId={org.id} onDone={() => { setCreating(false); retry(); }} />}

      <section className="card">
        <div className="toolbar">
          <label className="field field--inline">
            <span>{t("common.search")}</span>
            <input type="search" value={q} maxLength={200} onChange={(e) => setQ(e.target.value)} />
          </label>
          <label className="field field--inline">
            <span>{t("common.status")}</span>
            <select value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
              <option value="active">{t("systems.status.active")}</option>
              <option value="decommissioned">{t("systems.status.decommissioned")}</option>
              <option value="all">{t("common.all")}</option>
            </select>
          </label>
          <label className="checkbox"><input type="checkbox" checked={unclassified}
            onChange={(e) => setUnclassified(e.target.checked)} /> {t("systems.onlyUnclassified")}</label>
          {load.kind === "ready" && load.data.length > 0 && (
            <button type="button" className="button"
              onClick={() => downloadCsv(`sistemas-${today()}.csv`, systemsCsv(load.data))}>
              {t("systems.export")}</button>
          )}
        </div>
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? (
          q.trim() || status !== "active" || unclassified ? (
            <EmptyState title={t("common.noResults")} body={t("common.noResultsBody")}
              action={<button type="button" className="button" onClick={() => { setQ(""); setStatus("active"); setUnclassified(false); }}>
                {t("common.clearFilters")}</button>} />
          ) : org.role === "developer" ? (
            <EmptyState title={t("systems.emptyDev")} />
          ) : (
            <EmptyState title={t("systems.empty")} body={t("systems.emptyBody")}
              action={manage && !creating ? (
                <div className="empty__buttons">
                  <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
                    {t("systems.emptyAction")}</button>
                  {org.role === "org_admin" && summary.kind === "ready" && summary.data.assets_unique === 0 && (
                    <LoadExamples orgId={org.id} onDone={() => { retry(); retrySummary(); }} />
                  )}
                </div>
              ) : undefined} />
          )
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("modules.systems")}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t("systems.name")}</th>
                  <th scope="col">{t("systems.criticality")}</th>
                  <th scope="col">{t("systems.dataClass")}</th>
                  <th scope="col">{t("systems.technicalOwner")}</th>
                  <th scope="col" className="num">{t("systems.assets")}</th>
                  <th scope="col">{t("common.status")}</th>
                </tr>
              </thead>
              <tbody>
                {load.data.map((s) => (
                  <tr key={s.id}>
                    <th scope="row"><Link to={`/systems/${s.id}`}>{s.name}</Link></th>
                    <td><CritBadge value={s.criticality} /></td>
                    <td>{t(`dataClass.${s.data_classification}`)}</td>
                    <td>{s.technical_owner_email ?? <span className="muted">{t("common.none")}</span>}</td>
                    <td className="num">{s.asset_count}</td>
                    <td>{t(`systems.status.${s.status}`)}</td>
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

function CreateSystem({ orgId, onDone }: { orgId: string; onDone: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const toast = useToast();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [criticality, setCrit] = useState<Criticality>("unclassified");
  const [dataClass, setData] = useState<DataClass>("unclassified");
  const [msg, setMsg] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      const s = await api<SystemDetail>("POST", `/v1/orgs/${orgId}/systems`, {
        name, description, criticality, data_classification: dataClass,
      });
      onDone();
      toast(t("systems.created", { name: s.name }));
      navigate(`/systems/${s.id}`);
    } catch (err) {
      setMsg(errorText(err));
    }
  }

  return (
    <form className="card form-grid" onSubmit={submit} aria-labelledby="new-sys-h">
      <h2 id="new-sys-h">{t("systems.new")}</h2>
      <label className="field">
        <span>{t("systems.name")}</span>
        <input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="field">
        <span>{t("systems.criticality")}</span>
        <select value={criticality} onChange={(e) => setCrit(e.target.value as Criticality)}>
          {CRITICALITIES.map((c) => <option key={c} value={c}>{t(`criticality.${c}`)}</option>)}
        </select>
      </label>
      <label className="field">
        <span>{t("systems.dataClass")}</span>
        <select value={dataClass} onChange={(e) => setData(e.target.value as DataClass)}>
          {DATA_CLASSES.map((c) => <option key={c} value={c}>{t(`dataClass.${c}`)}</option>)}
        </select>
      </label>
      <label className="field field--full">
        <span>{t("systems.description")}</span>
        <textarea maxLength={2000} rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      {msg && <p role="alert" className="state state--error field--full">{msg}</p>}
      <div className="field--full">
        <button type="submit" className="button button--primary" disabled={!name.trim()}>{t("common.create")}</button>
      </div>
    </form>
  );
}

/** Fictitious, labelled example inventory for a first look (POC). Admin only, empty org only. */
function LoadExamples({ orgId, onDone }: { orgId: string; onDone: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  async function load() {
    setBusy(true);
    try {
      await api("POST", `/v1/orgs/${orgId}/demo-data`, {});
      toast(t("systems.examplesLoaded"));
      onDone();
    } catch (err) {
      setMsg(errorText(err));
      setBusy(false);
    }
  }
  return (
    <>
      <button type="button" className="button" disabled={busy} onClick={() => void load()}>
        {t("systems.loadExamples")}</button>
      {msg && <p role="alert" className="muted">{msg}</p>}
    </>
  );
}
