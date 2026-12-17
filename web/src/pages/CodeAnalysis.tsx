import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  api, CAN, ingestUrl, uploadJson, type Asset, type CodeRepository, type CodeRepositoryWithToken,
  type CodeSummary, type GateCheck, type Scan,
} from "../api";
import { githubWorkflow } from "../code/ciTemplate";
import { useDialog } from "../components/Dialog";
import { EmptyState } from "../components/EmptyState";
import { useToast } from "../components/Toast";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, Forbidden, fmtDate, SevBadge } from "./common";
import { LoadState } from "./States";

/**
 * Connect a repository to code analysis (ADR-0021). The customer's CI runs Semgrep, Gitleaks
 * and Trivy and sends SARIF with a per-repository token; the platform never sees the code.
 */
export function CodeAnalysis() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const allowed = !!org && CAN.readFindings(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const [summary, reloadSummary] = useApi<CodeSummary>(allowed ? `${base}/code/summary` : null);
  const [repos, reloadRepos] = useApi<CodeRepository[]>(allowed ? `${base}/code/repositories` : null);
  const [scans, reloadScans] = useApi<Scan[]>(allowed ? `${base}/code/scans?limit=20` : null);
  const [checks, reloadChecks] = useApi<GateCheck[]>(allowed ? `${base}/code/gate-checks?limit=20` : null);
  const [issued, setIssued] = useState<CodeRepositoryWithToken | null>(null);
  if (!org || !allowed) return <Forbidden title={t("modules.scans")} />;
  const manage = CAN.manageCode(org.role);
  const reload = () => { reloadSummary(); reloadRepos(); reloadScans(); reloadChecks(); };
  const full = summary.kind === "ready" && summary.data.repositories_active >= summary.data.max_repositories;

  return (
    <>
      <header className="page-header">
        <h1>{t("modules.scans")}</h1>
        <p className="page-header__intro">{t("code.setupIntro")}</p>
      </header>
      <p className="callout" role="note">{t("code.privacyNote")}</p>

      {summary.kind === "ready" && (
        <section className="card" aria-labelledby="limit-h">
          <div className="card__header">
            <h2 id="limit-h">{t("code.planTitle")}</h2>
            <span className={`badge ${full ? "badge--warn" : "badge--info"}`}>
              {t("code.usage", { used: summary.data.repositories_active, max: summary.data.max_repositories })}
            </span>
          </div>
          <p className="small">{t("code.planBody", { count: summary.data.max_repositories })}</p>
        </section>
      )}

      {issued && <TokenOnce repo={issued} onClose={() => setIssued(null)} />}

      <section className="card" aria-labelledby="repos-h">
        <h2 id="repos-h">{t("code.reposTitle")}</h2>
        <LoadState load={repos} retry={reloadRepos} />
        {repos.kind === "ready" && repos.data.length === 0 && (
          <EmptyState title={t("code.noRepoTitle")} body={manage ? t("code.noRepoManage") : t("code.noRepoBody")} />
        )}
        {repos.kind === "ready" && repos.data.map((r) => (
          <RepoCard key={r.id} r={r} orgId={org.id} manage={manage} onToken={setIssued} reload={reload} />
        ))}
        {manage && repos.kind === "ready" && !full && (
          <EnableRepo orgId={org.id} enabled={repos.data.map((r) => r.asset_id)}
            onDone={(r) => { setIssued(r); reload(); }} />
        )}
        {manage && full && <p className="small muted">{t("code.limitReached")}</p>}
      </section>

      <section className="card" aria-labelledby="gate-h">
        <h2 id="gate-h">{t("code.gateTitle")}</h2>
        <p className="small muted">{t("code.gateIntro", { check: "scan" })}</p>
        <LoadState load={checks} retry={reloadChecks} />
        {checks.kind === "ready" && (checks.data.length === 0 ? <p className="muted">{t("code.gateNone")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("code.gateTitle")}>
            <table className="table table--compact">
              <thead>
                <tr>
                  <th scope="col">{t("code.receivedAt")}</th>
                  <th scope="col">{t("code.tool")}</th>
                  <th scope="col">{t("code.gateTarget")}</th>
                  <th scope="col">{t("code.gateResult")}</th>
                  <th scope="col" className="num">{t("code.gateBlocking")}</th>
                  <th scope="col" className="num">{t("code.gateMonitor")}</th>
                </tr>
              </thead>
              <tbody>
                {checks.data.map((g) => (
                  <tr key={g.id}>
                    <td><time dateTime={g.received_at}>{fmtDate(g.received_at, i18n.language)}</time></td>
                    <th scope="row">{g.tool}{g.commit_sha && <code className="muted small"> {g.commit_sha.slice(0, 7)}</code>}</th>
                    <td><code>{g.branch}</code></td>
                    <td>
                      <span className={`badge ${g.decision === "block" ? "badge--danger" : "badge--info"}`}>{t(`code.gateDecision.${g.decision}`)}</span>
                      {g.items.length > 0 && (
                        <details className="small"><summary>{t("code.gateItems")}</summary>
                          <ul className="gate-items">
                            {g.items.map((i, n) => (
                              <li key={n}><SevBadge value={i.severity} /> <code>{i.rule_id}</code>{" "}
                                <span className="muted">{i.path}{i.start_line ? `:${i.start_line}` : ""}</span>{" "}
                                {i.mode === "enforce" && <strong>{t("code.gateDecision.block")}</strong>}</li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </td>
                    <td className="num">{g.blocking_count}</td>
                    <td className="num">{g.monitor_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </section>

      <section className="card" aria-labelledby="scans-h">
        <h2 id="scans-h">{t("code.scansTitle")}</h2>
        <LoadState load={scans} retry={reloadScans} />
        {scans.kind === "ready" && (scans.data.length === 0 ? <p className="muted">{t("code.noScans")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("code.scansTitle")}>
            <table className="table table--compact">
              <thead>
                <tr>
                  <th scope="col">{t("code.receivedAt")}</th>
                  <th scope="col">{t("code.tool")}</th>
                  <th scope="col">{t("code.repository")}</th>
                  <th scope="col">{t("code.source")}</th>
                  <th scope="col" className="num">{t("code.results")}</th>
                  <th scope="col" className="num">{t("code.new")}</th>
                  <th scope="col" className="num">{t("code.fixed")}</th>
                </tr>
              </thead>
              <tbody>
                {scans.data.map((s) => (
                  <tr key={s.id}>
                    <td><time dateTime={s.received_at}>{fmtDate(s.received_at, i18n.language)}</time></td>
                    <th scope="row">{s.tool}{s.tool_version && <span className="muted small"> {s.tool_version}</span>}</th>
                    <td>{s.asset_name}{s.commit_sha && <code className="muted small"> {s.commit_sha.slice(0, 7)}</code>}</td>
                    <td>{t(`code.sourceKind.${s.source}`)}</td>
                    <td className="num">{s.results_total}</td>
                    <td className="num">{s.new_count + s.reopened_count}</td>
                    <td className="num">{s.fixed_count}</td>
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

function RepoCard({ r, orgId, manage, onToken, reload }: {
  r: CodeRepository; orgId: string; manage: boolean; onToken: (r: CodeRepositoryWithToken) => void; reload: () => void;
}) {
  const { t, i18n } = useTranslation();
  const dialog = useDialog();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const base = `/v1/orgs/${orgId}/code/repositories/${r.id}`;
  const total = Object.values(r.open).reduce((a, b) => a + b, 0);

  async function rotate() {
    const ok = await dialog.confirm({ title: t("code.rotateTitle"), body: t("code.rotateBody"), confirmLabel: t("code.rotate") });
    if (!ok) return;
    try {
      onToken(await api<CodeRepositoryWithToken>("POST", `${base}/token`));
    } catch (err) {
      await dialog.alert({ title: t("code.rotate"), body: errorText(err) });
    }
    reload();
  }
  async function disable() {
    const reason = await dialog.prompt({
      title: t("code.disableTitle", { name: r.asset_name }), body: t("code.disableBody"),
      label: t("code.reason"), minLength: 10, maxLength: 2000, confirmLabel: t("code.disable"), tone: "danger",
    });
    if (!reason) return;
    try {
      await api("POST", `${base}/disable`, { reason, version: r.version });
    } catch (err) {
      await dialog.alert({ title: t("code.disable"), body: errorText(err) });
    }
    reload();
  }
  async function upload(f: File) {
    setBusy(true);
    try {
      const res = await uploadJson<{ scans: Scan[] }>(`${base}/scans`, await f.text());
      const n = res.scans.reduce((a, s) => a + s.results_total, 0);
      toast(t("code.uploaded", { count: n, tools: res.scans.map((s) => s.tool).join(", ") }));
    } catch (err) {
      await dialog.alert({ title: t("code.upload"), body: errorText(err) });
    } finally {
      setBusy(false);
      if (file.current) file.current.value = "";
      reload();
    }
  }

  return (
    <article className="repo" aria-labelledby={`repo-${r.id}`}>
      <div className="card__header">
        <h3 id={`repo-${r.id}`}>{r.asset_name}</h3>
        <span className={`badge ${r.last_scan_at ? "badge--info" : "badge--outline"}`}>
          {r.last_scan_at ? t("coverage.monitored") : t("code.waiting")}
        </span>
      </div>
      <dl className="dl">
        <dt>{t("inventory.externalId")}</dt><dd><code className="break">{r.external_id}</code></dd>
        <dt>{t("code.branch")}</dt><dd><code>{r.default_branch}</code></dd>
        <dt>{t("code.lastScan")}</dt><dd>{r.last_scan_at ? fmtDate(r.last_scan_at, i18n.language) : t("code.never")}</dd>
        <dt>{t("code.token")}</dt>
        <dd>{r.token ? <>
          <code>{r.token.prefix}…</code>{" "}
          <span className="muted small">{r.token.last_used_at
            ? t("code.tokenUsed", { date: fmtDate(r.token.last_used_at, i18n.language) }) : t("code.tokenUnused")}</span>
        </> : t("common.none")}</dd>
        <dt>{t("code.openFindings")}</dt>
        <dd>{total === 0 ? t("code.none") : (
          <Link to="/findings" className="sev-row">
            {(["critical", "high", "medium", "low"] as const).filter((s) => r.open[s] > 0).map((s) => (
              <span key={s}><SevBadge value={s} /> {r.open[s]}</span>
            ))}
          </Link>
        )}</dd>
        {r.systems.length > 0 && (<>
          <dt>{t("modules.systems")}</dt>
          <dd>{r.systems.map((s, i) => <span key={s.id}>{i > 0 && ", "}<Link to={`/systems/${s.id}`}>{s.name}</Link></span>)}</dd>
        </>)}
      </dl>
      {manage && (
        <div className="empty__buttons">
          <label className="button">
            {busy ? t("state.loading") : t("code.upload")}
            <input ref={file} type="file" accept=".sarif,.json,application/json" className="visually-hidden"
              disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); }} />
          </label>
          <button type="button" onClick={() => void rotate()}>{t("code.rotate")}</button>
          <button type="button" className="button--danger" onClick={() => void disable()}>{t("code.disable")}</button>
        </div>
      )}
      {manage && <details className="small"><summary>{t("code.showWorkflow")}</summary>
        <Workflow branch={r.default_branch} /></details>}
    </article>
  );
}

function EnableRepo({ orgId, enabled, onDone }: {
  orgId: string; enabled: string[]; onDone: (r: CodeRepositoryWithToken) => void;
}) {
  const { t } = useTranslation();
  const [assets] = useApi<Asset[]>(`/v1/orgs/${orgId}/assets?kind=repository`);
  const [assetId, setAssetId] = useState("");
  const [branch, setBranch] = useState("main");
  const [msg, setMsg] = useState<string | null>(null);
  const options = assets.kind === "ready" ? assets.data.filter((a) => !enabled.includes(a.id)) : [];

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      onDone(await api<CodeRepositoryWithToken>("POST", `/v1/orgs/${orgId}/code/repositories`,
        { asset_id: assetId, default_branch: branch.trim() }));
      setMsg(null);
      setAssetId("");
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  if (assets.kind === "ready" && options.length === 0) {
    return (
      <p className="small">{t("code.noRepoAsset")} <Link to="/inventory?new=1">{t("inventory.new")}</Link></p>
    );
  }
  return (
    <form className="form-grid" onSubmit={submit} aria-labelledby="enable-h">
      <h3 id="enable-h" className="field--full">{t("code.enableTitle")}</h3>
      <label className="field"><span>{t("code.repository")}</span>
        <select required value={assetId} onChange={(e) => setAssetId(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {options.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select></label>
      <label className="field"><span>{t("code.branch")}</span>
        <input required maxLength={200} value={branch} onChange={(e) => setBranch(e.target.value)} />
        <small className="muted">{t("code.branchHint")}</small></label>
      {msg && <p role="alert" className="state state--error field--full">{msg}</p>}
      <div className="field--full">
        <button type="submit" className="button button--primary" disabled={!assetId || !branch.trim()}>{t("code.enable")}</button>
      </div>
    </form>
  );
}

function TokenOnce({ repo, onClose }: { repo: CodeRepositoryWithToken; onClose: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      toast(t("code.copied"));
    } catch {
      toast(t("code.copyFailed"));
    }
  }
  return (
    <section className="card card--danger" aria-labelledby="token-h">
      <h2 id="token-h">{t("code.tokenTitle", { name: repo.asset_name })}</h2>
      <ol className="token-steps">
        <li>{t("code.step1")}
          <div className="copy-row">
            <code className="break" aria-label={t("code.token")}>{repo.ingest_token}</code>
            <button type="button" onClick={() => void copy(repo.ingest_token)}>{t("code.copyToken")}</button>
          </div>
          <p className="small muted">{t("code.tokenOnce")}</p>
        </li>
        <li>{t("code.step2")}<Workflow branch={repo.default_branch} /></li>
        <li>{t("code.step3")}</li>
      </ol>
      <button type="button" className="button button--primary" onClick={onClose}>{t("code.tokenSaved")}</button>
    </section>
  );
}

function Workflow({ branch }: { branch: string }) {
  const { t } = useTranslation();
  const toast = useToast();
  const yaml = githubWorkflow(ingestUrl(), branch);
  return (
    <div className="stack">
      <p className="small muted">{t("code.workflowPath")} <code>.github/workflows/appsec-control-plane.yml</code></p>
      <pre className="code-block" tabIndex={0} aria-label={t("code.workflowLabel")}>{yaml}</pre>
      <p><button type="button" onClick={() => void navigator.clipboard.writeText(yaml).then(
        () => toast(t("code.copied")), () => toast(t("code.copyFailed")))}>{t("code.copyWorkflow")}</button></p>
    </div>
  );
}
