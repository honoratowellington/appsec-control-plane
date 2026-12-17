import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import {
  api, CAN, FINDING_CATEGORIES, FINDING_SEVERITIES, type CodeSummary, type Finding, type FindingCategory,
  type FindingPage, type FindingSeverity,
} from "../api";
import { EmptyState } from "../components/EmptyState";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, Forbidden, SevBadge, FindingStatusBadge, fmtDate } from "./common";
import { DueBadge } from "./Metrics";
import { LoadState } from "./States";

type StatusFilter = "open" | "triaged" | "fixed" | "all";
const PAGE = 50;

/** Vulnerabilities found by the customer's scanners (ADR-0021), sorted by severity. */
export function Findings() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const [params0] = useSearchParams();
  const [status, setStatus] = useState<StatusFilter>(() => {
    const st = params0.get("status");
    return st === "triaged" || st === "fixed" || st === "all" ? st : "open";
  });
  const [severity, setSeverity] = useState<FindingSeverity | "">(() => {
    const s = params0.get("severity") as FindingSeverity | null;
    return s && FINDING_SEVERITIES.includes(s) ? s : "";
  });
  const [category, setCategory] = useState<FindingCategory | "">(() => {
    const c = params0.get("category") as FindingCategory | null;
    return c && FINDING_CATEGORIES.includes(c) ? c : "";
  });
  const [q, setQ] = useState(() => params0.get("q") ?? "");
  const [overdue, setOverdue] = useState(() => params0.get("overdue") === "1");
  const systemId = params0.get("system");
  const allowed = !!org && CAN.readFindings(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const query = new URLSearchParams({ status, limit: String(PAGE) });
  if (severity) query.set("severity", severity);
  if (category) query.set("category", category);
  if (q.trim()) query.set("q", q.trim());
  if (systemId) query.set("system_id", systemId);
  if (overdue) { query.set("overdue", "true"); query.set("sort", "due"); }
  const [load, retry] = useApi<FindingPage>(allowed ? `${base}/findings?${query}` : null);
  const [summary] = useApi<CodeSummary>(allowed ? `${base}/code/summary` : null);
  const [more, setMore] = useState<{ key: string; items: Finding[]; error?: string }>({ key: "", items: [] });
  if (!org || !allowed) return <Forbidden title={t("modules.findings")} />;
  const key = query.toString();
  const extra = more.key === key ? more.items : [];
  const filtered = status !== "open" || !!severity || !!category || !!q.trim() || !!systemId || overdue;

  async function loadMore(shown: number) {
    try {
      const page = await api<FindingPage>("GET", `${base}/findings?${query}&offset=${shown}`);
      setMore({ key, items: [...extra, ...page.items] });
    } catch (err) {
      setMore({ key, items: extra, error: errorText(err) });
    }
  }
  const clear = () => { setStatus("open"); setSeverity(""); setCategory(""); setQ(""); setOverdue(false); };

  return (
    <>
      <header className="page-header page-header--actions">
        <div>
          <h1>{t("modules.findings")}</h1>
          <p className="page-header__intro">{t("code.findingsIntro")}</p>
        </div>
        <div className="actions">
          <Link className="button" to="/metrics">{t("modules.metrics")}</Link>
          {CAN.manageCode(org.role) && <Link className="button" to="/scans">{t("code.manageRepos")}</Link>}
        </div>
      </header>
      <p className="callout" role="note">{t("code.mergeNote")}</p>

      {summary.kind === "ready" && (
        <section className="stats stats--links" aria-label={t("code.openBySeverity")}>
          {FINDING_SEVERITIES.filter((s) => s !== "info").map((s) => (
            <button key={s} type="button" aria-pressed={severity === s && status === "open"}
              className={`stat stat--link${s === "critical" && summary.data.open.critical > 0 ? " stat--attention" : ""}`}
              onClick={() => { setStatus("open"); setSeverity(severity === s ? "" : s); }}>
              <span className="stat__value">{summary.data.open[s] ?? 0}</span>
              <span className="stat__label">{t(`code.openStat.${s}`)}</span>
            </button>
          ))}
        </section>
      )}

      <section className="card">
        {systemId && (
          <p className="small">{t("code.filteredBySystem")}{" "}
            <Link to={`/systems/${systemId}`}>{t("code.backToSystem")}</Link></p>
        )}
        <div className="toolbar">
          <label className="field field--inline"><span>{t("common.search")}</span>
            <input type="search" value={q} maxLength={200} placeholder={t("code.searchHint")}
              onChange={(e) => setQ(e.target.value)} /></label>
          <label className="field field--inline"><span>{t("common.status")}</span>
            <select value={status} onChange={(e) => setStatus(e.target.value as StatusFilter)}>
              {(["open", "triaged", "fixed", "all"] as const).map((s) => (
                <option key={s} value={s}>{t(`code.statusFilter.${s}`)}</option>
              ))}
            </select></label>
          <label className="field field--inline"><span>{t("code.severityLabel")}</span>
            <select value={severity} onChange={(e) => setSeverity(e.target.value as FindingSeverity | "")}>
              <option value="">{t("common.all")}</option>
              {FINDING_SEVERITIES.map((s) => <option key={s} value={s}>{t(`code.severity.${s}`)}</option>)}
            </select></label>
          <label className="field field--inline"><span>{t("code.categoryLabel")}</span>
            <select value={category} onChange={(e) => setCategory(e.target.value as FindingCategory | "")}>
              <option value="">{t("common.all")}</option>
              {FINDING_CATEGORIES.map((c) => <option key={c} value={c}>{t(`code.category.${c}`)}</option>)}
            </select></label>
          <label className="checkbox">
            <input type="checkbox" checked={overdue} onChange={(e) => { setOverdue(e.target.checked); if (e.target.checked) setStatus("open"); }} />
            <span>{t("metrics.overdueFilter")}</span>
          </label>
        </div>
        <LoadState load={load} retry={retry} />
        {load.kind === "ready" && (load.data.total === 0 ? (
          filtered ? (
            <EmptyState title={t("common.noResults")} body={t("common.noResultsBody")}
              action={<button type="button" className="button" onClick={clear}>{t("common.clearFilters")}</button>} />
          ) : summary.kind === "ready" && summary.data.repositories_active === 0 ? (
            <EmptyState title={t("code.noRepoTitle")} body={t("code.noRepoBody")}
              action={CAN.manageCode(org.role)
                ? <Link className="button button--primary" to="/scans">{t("code.connectRepo")}</Link>
                : undefined} />
          ) : (
            <EmptyState title={t("code.noOpenTitle")}
              body={summary.kind === "ready" && summary.data.last_scan_at
                ? t("code.noOpenBody", { date: fmtDate(summary.data.last_scan_at, i18n.language) })
                : t("code.waitingFirstScan")} />
          )
        ) : (
          <>
            <p className="small muted" role="status">{t("code.count", { count: load.data.total })}</p>
            <FindingTable items={[...load.data.items, ...extra]} />
            {load.data.items.length + extra.length < load.data.total && (
              <p><button type="button" className="button"
                onClick={() => void loadMore(load.data.items.length + extra.length)}>{t("code.showMore")}</button></p>
            )}
            {more.key === key && more.error && <p role="alert" className="state state--error">{more.error}</p>}
          </>
        ))}
      </section>
    </>
  );
}

export function FindingTable({ items }: { items: Finding[] }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("modules.findings")}>
      <table className="table">
        <thead>
          <tr>
            <th scope="col">{t("code.severityLabel")}</th>
            <th scope="col">{t("code.finding")}</th>
            <th scope="col">{t("code.categoryLabel")}</th>
            <th scope="col">{t("common.status")}</th>
            <th scope="col">{t("metrics.due")}</th>
            <th scope="col">{t("code.lastSeen")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((f) => (
            <tr key={f.id}>
              <td><SevBadge value={f.severity} /></td>
              <th scope="row" className="finding-cell">
                <Link to={`/findings/${f.id}`}>{f.title}</Link>
                <span className="finding-cell__where small">
                  <code className="break">{f.path || f.asset_name}{f.start_line ? `:${f.start_line}` : ""}</code>
                  <span className="muted"> · {f.asset_name} · {f.tool}</span>
                </span>
              </th>
              <td>{t(`code.category.${f.category}`)}</td>
              <td><FindingStatusBadge value={f.status} /></td>
              <td>{f.status === "open" ? <DueBadge due={f.due_at ?? null} /> : <span className="muted">—</span>}</td>
              <td><time dateTime={f.last_seen_at}>{fmtDate(f.last_seen_at, i18n.language)}</time></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
