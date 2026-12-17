import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { api, ASSET_KINDS, CAN, type Asset, type AssetKind } from "../api";
import { useDialog } from "../components/Dialog";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, Forbidden } from "./common";
import { LoadState } from "./States";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../components/Toast";
import { downloadCsv, toCsv, today } from "../components/csv";

/** CSV of the assets shown, with the same filters as the table. */
export function inventoryCsv(rows: Asset[]): string {
  return toCsv(
    ["name", "kind", "provider", "external_id", "path", "systems", "coverage", "status"],
    rows.map((a) => [a.name, a.kind, a.provider, a.external_id, a.path ?? "",
      a.systems.map((s) => s.name).join("; "), a.coverage, a.status]),
  );
}

export function Inventory() {
  const { t } = useTranslation();
  const { org } = useSession();
  const [kind, setKind] = useState<AssetKind | "">("");
  const [params0] = useSearchParams();
  const [status, setStatus] = useState<"active" | "retired" | "all">(() => {
    const st = params0.get("status");
    return st === "retired" || st === "all" ? st : "active";
  });
  const [unlinked, setUnlinked] = useState(() => params0.get("unlinked") === "1");
  const [q, setQ] = useState(() => params0.get("q") ?? "");
  // Global search links here with ?q=; follow later links while the page stays mounted.
  const urlQ = params0.get("q");
  const [seenQ, setSeenQ] = useState(urlQ);
  if (urlQ !== seenQ) {
    setSeenQ(urlQ);
    setQ(urlQ ?? "");
    if (params0.get("status") === "all") setStatus("all");
  }
  const [creating, setCreating] = useState(() => params0.get("new") === "1");
  const allowed = !!org && CAN.readInventory(org.role);
  const params = new URLSearchParams({ status });
  if (kind) params.set("kind", kind);
  if (unlinked) params.set("unlinked", "true");
  if (q.trim()) params.set("q", q.trim());
  const [load, retry] = useApi<Asset[]>(allowed ? `/v1/orgs/${org.id}/assets?${params}` : null);
  if (!org || !allowed) return <Forbidden title={t("modules.inventory")} />;
  const manage = CAN.manageInventory(org.role);

  return (
    <>
      <header className="page-header page-header--actions">
        <div>
          <h1>{t("modules.inventory")}</h1>
          <p className="page-header__intro">{t("inventory.intro")}</p>
        </div>
        {manage && (
          <button type="button" className="button button--primary" aria-expanded={creating}
            onClick={() => setCreating((v) => !v)}>{t("inventory.new")}</button>
        )}
      </header>
      <p className="callout" role="note">{t("inventory.coverageNote")}</p>
      {creating && <CreateAsset orgId={org.id} onDone={() => { setCreating(false); retry(); }} />}
      <section className="card">
        <div className="toolbar">
          <label className="field field--inline"><span>{t("common.search")}</span>
            <input type="search" value={q} maxLength={200} onChange={(e) => setQ(e.target.value)} /></label>
          <label className="field field--inline"><span>{t("inventory.kind")}</span>
            <select value={kind} onChange={(e) => setKind(e.target.value as AssetKind | "")}>
              <option value="">{t("common.all")}</option>
              {ASSET_KINDS.map((k) => <option key={k} value={k}>{t(`assetKind.${k}`)}</option>)}
            </select></label>
          <label className="field field--inline"><span>{t("common.status")}</span>
            <select value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
              <option value="active">{t("inventory.status.active")}</option>
              <option value="retired">{t("inventory.status.retired")}</option>
              <option value="all">{t("common.all")}</option>
            </select></label>
          <label className="checkbox"><input type="checkbox" checked={unlinked}
            onChange={(e) => setUnlinked(e.target.checked)} /> {t("inventory.onlyUnlinked")}</label>
          {load.kind === "ready" && load.data.length > 0 && (
            <button type="button" className="button"
              onClick={() => downloadCsv(`inventario-${today()}.csv`, inventoryCsv(load.data))}>
              {t("inventory.export")}</button>
          )}
        </div>
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.length === 0 ? (
          q.trim() || kind || status !== "active" || unlinked ? (
            <EmptyState title={t("common.noResults")} body={t("common.noResultsBody")}
              action={<button type="button" className="button"
                onClick={() => { setQ(""); setKind(""); setStatus("active"); setUnlinked(false); }}>
                {t("common.clearFilters")}</button>} />
          ) : (
            <EmptyState title={t("inventory.empty")} body={t("inventory.emptyBody")}
              action={manage && !creating ? (
                <button type="button" className="button button--primary" onClick={() => setCreating(true)}>
                  {t("inventory.emptyAction")}</button>
              ) : undefined} />
          )
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("modules.inventory")}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">{t("inventory.name")}</th>
                  <th scope="col">{t("inventory.kind")}</th>
                  <th scope="col">{t("inventory.externalId")}</th>
                  <th scope="col">{t("modules.systems")}</th>
                  <th scope="col">{t("inventory.coverage")}</th>
                  <th scope="col">{t("common.status")}</th>
                  {manage && <th scope="col"><span className="visually-hidden">{t("admin.actions")}</span></th>}
                </tr>
              </thead>
              <tbody>
                {load.data.map((a) => (
                  <tr key={a.id}>
                    <th scope="row">{a.name}{a.path && <span className="muted"> · {a.path}</span>}</th>
                    <td>{t(`assetKind.${a.kind}`)}</td>
                    <td><code className="break">{a.external_id}</code></td>
                    <td>
                      {a.systems.length === 0
                        ? <span className="badge badge--warn">{t("inventory.unlinked")}</span>
                        : a.systems.map((s, i) => (
                          <span key={s.id}>{i > 0 && ", "}<Link to={`/systems/${s.id}`}>{s.name}</Link></span>
                        ))}
                    </td>
                    <td><span className="badge badge--muted">{t(`coverage.${a.coverage}`)}</span></td>
                    <td title={a.retire_reason ?? undefined}>{t(`inventory.status.${a.status}`)}</td>
                    {manage && (
                      <td className="actions">
                        {a.status === "active" && <RetireButton orgId={org.id} asset={a} onDone={retry} />}
                      </td>
                    )}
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

function RetireButton({ orgId, asset, onDone }: { orgId: string; asset: Asset; onDone: () => void }) {
  const { t } = useTranslation();
  const dialog = useDialog();
  async function retire() {
    const reason = await dialog.prompt({
      title: t("inventory.retireTitle", { name: asset.name }), body: t("inventory.retireBody"),
      label: t("inventory.retireReason"), minLength: 10, maxLength: 1000,
      confirmLabel: t("inventory.retire"), tone: "danger",
    });
    if (!reason) return;
    try {
      await api("POST", `/v1/orgs/${orgId}/assets/${asset.id}/retire`, { reason, version: asset.version });
    } catch (err) {
      await dialog.alert({ title: t("inventory.retire"), body: errorText(err) });
    }
    onDone();
  }
  return <button type="button" onClick={() => void retire()}>{t("inventory.retire")}</button>;
}

function CreateAsset({ orgId, onDone }: { orgId: string; onDone: () => void }) {
  const toast = useToast();
  const { t } = useTranslation();
  const [kind, setKind] = useState<AssetKind>("repository");
  const [name, setName] = useState("");
  const [externalId, setExternalId] = useState("");
  const [parentId, setParentId] = useState("");
  const [path, setPath] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [repos] = useApi<Asset[]>(kind === "component" ? `/v1/orgs/${orgId}/assets?kind=repository` : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, string> = { kind, name };
    if (externalId.trim()) body.external_id = externalId.trim();
    if (kind === "component") Object.assign(body, { parent_id: parentId, path });
    try {
      await api("POST", `/v1/orgs/${orgId}/assets`, body);
      onDone();
      toast(t("inventory.created", { name }));
    } catch (err) {
      setMsg(errorText(err));
    }
  }

  return (
    <form className="card form-grid" onSubmit={submit} aria-labelledby="new-asset-h">
      <h2 id="new-asset-h">{t("inventory.new")}</h2>
      <label className="field"><span>{t("inventory.kind")}</span>
        <select value={kind} onChange={(e) => setKind(e.target.value as AssetKind)}>
          {ASSET_KINDS.map((k) => <option key={k} value={k}>{t(`assetKind.${k}`)}</option>)}
        </select></label>
      <label className="field"><span>{t("inventory.name")}</span>
        <input required maxLength={300} value={name} onChange={(e) => setName(e.target.value)} /></label>
      {kind === "component" ? (
        <>
          <label className="field"><span>{t("inventory.parent")}</span>
            <select required value={parentId} onChange={(e) => setParentId(e.target.value)}>
              <option value="">{t("common.choose")}</option>
              {repos.kind === "ready" && repos.data.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select></label>
          <label className="field"><span>{t("inventory.path")}</span>
            <input required maxLength={500} value={path} placeholder="apps/web" onChange={(e) => setPath(e.target.value)} /></label>
        </>
      ) : (
        <label className="field field--full"><span>{t("inventory.externalId")}</span>
          <input maxLength={500} value={externalId} placeholder="github:org/repo"
            onChange={(e) => setExternalId(e.target.value)} />
          <small className="muted">{t("inventory.externalIdHint")}</small></label>
      )}
      {msg && <p role="alert" className="state state--error field--full">{msg}</p>}
      <div className="field--full"><button type="submit" className="button button--primary" disabled={!name.trim()}>{t("common.create")}</button></div>
    </form>
  );
}
