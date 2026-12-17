import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import {
  api, CAN, FINDING_SEVERITIES, type FindingMetrics, type FindingPage, type FindingSeverity,
  type FindingSla, type SlaDays, type TrendPoint,
} from "../api";
import { downloadCsv, toCsv, today } from "../components/csv";
import { useToast } from "../components/Toast";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, Forbidden, SevBadge } from "./common";
import { LoadState } from "./States";

const SLA_SEVERITIES: FindingSeverity[] = ["critical", "high", "medium", "low"];
const WEEK_CHOICES = [4, 12, 26] as const;

/**
 * Findings dashboard: remediation deadlines (SLA), weekly trend and time to fix, plus a report
 * for the customer (print to PDF or CSV). Everything respects the reader's scope.
 */
export function Metrics() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const allowed = !!org && CAN.readFindings(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const [weeks, setWeeks] = useState<number>(12);
  const [load, retry] = useApi<FindingMetrics>(allowed ? `${base}/findings/metrics?weeks=${weeks}` : null);
  const [sla, retrySla] = useApi<FindingSla>(allowed ? `${base}/findings/sla` : null);
  const [due, retryDue] = useApi<FindingPage>(allowed ? `${base}/findings?status=open&sort=due&limit=200` : null);
  if (!org || !allowed) return <Forbidden title={t("modules.metrics")} />;
  const m = load.kind === "ready" ? load.data : null;
  const nf = new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 });

  function exportCsv() {
    if (due.kind !== "ready") return;
    const rows = due.data.items.map((f) => [
      t(`code.severity.${f.severity}`), f.title, f.rule_id, f.asset_name,
      f.path + (f.start_line ? `:${f.start_line}` : ""), t(`code.category.${f.category}`),
      f.first_seen_at.slice(0, 10), f.due_at ? f.due_at.slice(0, 10) : "",
      f.due_at && new Date(f.due_at) < new Date() ? t("metrics.yes") : t("metrics.no"),
    ]);
    downloadCsv(`vulnerabilidades-abertas-${today()}.csv`, toCsv([
      t("code.severityLabel"), t("code.finding"), t("code.rule"), t("code.repository"), t("code.location"),
      t("code.categoryLabel"), t("code.firstSeen"), t("metrics.due"), t("metrics.overdueCol"),
    ], rows));
  }

  return (
    <div className="report stack">
      <header className="page-header page-header--actions">
        <div>
          <h1>{t("modules.metrics")}</h1>
          <p className="page-header__intro">{t("metrics.intro")}</p>
          <p className="print-only small">{org.name} · {new Date().toLocaleDateString(i18n.language)}</p>
        </div>
        <div className="actions no-print">
          <label className="field field--inline"><span>{t("metrics.period")}</span>
            <select value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>
              {WEEK_CHOICES.map((w) => <option key={w} value={w}>{t("metrics.weeks", { count: w })}</option>)}
            </select></label>
          <button type="button" onClick={() => window.print()}>{t("metrics.print")}</button>
          <button type="button" onClick={exportCsv} disabled={due.kind !== "ready"}>{t("metrics.csv")}</button>
        </div>
      </header>

      <LoadState load={load} retry={retry} />
      {m && (
        <>
          <section className="stats" aria-label={t("metrics.headline")}>
            <Stat value={m.open} label={t("metrics.open")} />
            <Stat value={m.overdue} label={t("metrics.overdue")} attention={m.overdue > 0}
              to={m.overdue > 0 ? "/findings?overdue=1" : undefined} />
            <Stat value={m.due_soon} label={t("metrics.dueSoon")} />
            <Stat value={m.within_sla_pct === null ? "—" : `${nf.format(m.within_sla_pct)}%`} label={t("metrics.withinSla")} />
            <Stat value={m.fixed_in_period} label={t("metrics.fixedPeriod", { count: m.weeks })} />
          </section>

          <section className="card" aria-labelledby="trend-h">
            <h2 id="trend-h">{t("metrics.trendTitle")}</h2>
            <p className="small muted">{t("metrics.trendHint", { count: m.weeks, new: m.new_in_period, fixed: m.fixed_in_period })}</p>
            <TrendChart points={m.trend} />
            <details className="small">
              <summary>{t("metrics.table")}</summary>
              <TrendTable points={m.trend} />
            </details>
          </section>

          <section className="card" aria-labelledby="sev-h">
            <h2 id="sev-h">{t("metrics.bySeverity")}</h2>
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("metrics.bySeverity")}>
              <table className="table table--compact">
                <thead>
                  <tr>
                    <th scope="col">{t("code.severityLabel")}</th>
                    <th scope="col" className="num">{t("metrics.open")}</th>
                    <th scope="col" className="num">{t("metrics.overdue")}</th>
                    <th scope="col" className="num">{t("metrics.dueSoon")}</th>
                    <th scope="col" className="num">{t("metrics.slaCol")}</th>
                    <th scope="col" className="num">{t("metrics.mttr")}</th>
                  </tr>
                </thead>
                <tbody>
                  {m.by_severity.map((s) => (
                    <tr key={s.severity}>
                      <th scope="row"><SevBadge value={s.severity} /></th>
                      <td className="num">{s.open}</td>
                      <td className="num">{s.overdue > 0 ? <strong>{s.overdue}</strong> : 0}</td>
                      <td className="num">{s.due_soon}</td>
                      <td className="num">{s.sla_days === null ? t("metrics.noDeadline") : t("metrics.days", { count: s.sla_days })}</td>
                      <td className="num">{s.mean_days_to_fix === null ? "—" : `${nf.format(s.mean_days_to_fix)} ${t("metrics.daysUnit")}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="small muted">{t("metrics.mttrHint", { count: m.weeks })}
              {m.oldest_open_days !== null && <> {t("metrics.oldest", { count: m.oldest_open_days })}</>}</p>
          </section>
        </>
      )}

      <section className="card" aria-labelledby="due-h">
        <h2 id="due-h">{t("metrics.nextDue")}</h2>
        <LoadState load={due} retry={retryDue} />
        {due.kind === "ready" && (due.data.items.length === 0 ? <p className="muted">{t("metrics.nothingOpen")}</p> : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("metrics.nextDue")}>
            <table className="table table--compact">
              <thead>
                <tr>
                  <th scope="col">{t("metrics.due")}</th>
                  <th scope="col">{t("code.severityLabel")}</th>
                  <th scope="col">{t("code.finding")}</th>
                  <th scope="col">{t("code.repository")}</th>
                </tr>
              </thead>
              <tbody>
                {due.data.items.slice(0, 25).map((f) => (
                  <tr key={f.id}>
                    <td><DueBadge due={f.due_at} /></td>
                    <td><SevBadge value={f.severity} /></td>
                    <th scope="row"><Link to={`/findings/${f.id}`}>{f.title}</Link>
                      <span className="muted small"> · <code className="break">{f.path}{f.start_line ? `:${f.start_line}` : ""}</code></span></th>
                    <td>{f.asset_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
        {due.kind === "ready" && due.data.total > 25 && (
          <p className="small"><Link to="/findings">{t("metrics.seeAll", { count: due.data.total })}</Link></p>
        )}
      </section>

      <LoadState load={sla} retry={retrySla} />
      {sla.kind === "ready" && (
        <SlaCard key={sla.data.version} orgId={org.id} sla={sla.data} manage={CAN.triageFindings(org.role)}
          onSaved={() => { retrySla(); retry(); }} />
      )}
      <p className="small muted">{t("metrics.footnote")}</p>
    </div>
  );
}

function Stat({ value, label, attention = false, to }: { value: number | string; label: string; attention?: boolean; to?: string }) {
  const body = <><span className="stat__value">{value}</span><span className="stat__label">{label}</span></>;
  const cls = `stat${attention ? " stat--attention" : ""}`;
  return to ? <Link className={`${cls} stat--link`} to={to}>{body}</Link> : <div className={cls}>{body}</div>;
}

/** Deadline as a date, flagged when it has passed. Text, never color alone. */
export function DueBadge({ due }: { due: string | null }) {
  const { t, i18n } = useTranslation();
  if (!due) return <span className="muted">{t("metrics.noDeadline")}</span>;
  const d = new Date(due);
  const late = d < new Date();
  const label = d.toLocaleDateString(i18n.language);
  return late
    ? <span className="badge badge--danger">{t("metrics.lateSince", { date: label })}</span>
    : <time dateTime={due}>{label}</time>;
}

/** One series (open findings at the end of each week): line, markers with tooltips, no legend. */
export function TrendChart({ points }: { points: TrendPoint[] }) {
  const { t, i18n } = useTranslation();
  const [hover, setHover] = useState<number | null>(null);
  // Draw in real pixels (viewBox = rendered width) so axis text stays legible on a phone.
  const box = useRef<HTMLElement>(null);
  const [W, setW] = useState(640);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const H = 200, L = 36, R = 12, T = 12, B = 28;
  const max = Math.max(4, ...points.map((p) => p.open));
  const step = Math.ceil(max / 4);
  const top = step * 4;
  const x = (i: number) => L + (points.length <= 1 ? 0 : (i * (W - L - R)) / (points.length - 1));
  const y = (v: number) => T + (H - T - B) * (1 - v / top);
  const label = (p: TrendPoint) => new Date(`${p.week_start}T00:00:00`).toLocaleDateString(i18n.language, { day: "2-digit", month: "2-digit" });
  const fit = Math.max(1, Math.floor((W - L - R) / 56));
  const every = Math.max(1, Math.ceil(points.length / fit));
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.open).toFixed(1)}`).join(" ");
  const h = hover === null ? null : points[hover];
  return (
    <figure className="trend" ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("metrics.chartLabel", {
        first: points[0]?.open ?? 0, last: points[points.length - 1]?.open ?? 0, count: points.length,
      })} onMouseLeave={() => setHover(null)}>
        {[0, 1, 2, 3, 4].map((k) => (
          <g key={k}>
            <line className="trend__grid" x1={L} x2={W - R} y1={y(k * step)} y2={y(k * step)} />
            <text className="trend__axis" x={L - 6} y={y(k * step) + 4} textAnchor="end">{k * step}</text>
          </g>
        ))}
        {points.map((p, i) => i % every === 0 && (
          <text key={p.week_start} className="trend__axis" x={x(i)} y={H - 8} textAnchor="middle">{label(p)}</text>
        ))}
        <path className="trend__line" d={path} />
        {points.map((p, i) => (
          <g key={p.week_start} onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} tabIndex={-1}>
            <rect x={x(i) - 14} y={T} width={28} height={H - T - B} fill="transparent" />
            <circle className="trend__dot" cx={x(i)} cy={y(p.open)} r={hover === i ? 5 : 4} />
          </g>
        ))}
        {h && hover !== null && (
          <line className="trend__cross" x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} />
        )}
      </svg>
      {h && (
        <figcaption className="trend__tip" role="status">
          {t("metrics.tip", { week: label(h), open: h.open, new: h.new, fixed: h.fixed })}
        </figcaption>
      )}
    </figure>
  );
}

function TrendTable({ points }: { points: TrendPoint[] }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("metrics.table")}>
      <table className="table table--compact">
        <thead>
          <tr>
            <th scope="col">{t("metrics.week")}</th>
            <th scope="col" className="num">{t("metrics.new")}</th>
            <th scope="col" className="num">{t("metrics.fixed")}</th>
            <th scope="col" className="num">{t("metrics.openEnd")}</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.week_start}>
              <th scope="row">{new Date(`${p.week_start}T00:00:00`).toLocaleDateString(i18n.language)}</th>
              <td className="num">{p.new}</td>
              <td className="num">{p.fixed}</td>
              <td className="num">{p.open}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SlaCard({ orgId, sla, manage, onSaved }: { orgId: string; sla: FindingSla; manage: boolean; onSaved: () => void }) {
  const { t } = useTranslation();
  const toast = useToast();
  const [form, setForm] = useState<Record<FindingSeverity, string>>(() =>
    Object.fromEntries(FINDING_SEVERITIES.map((s) => [s, sla.days[s] === null ? "" : String(sla.days[s])])) as Record<FindingSeverity, string>);
  const [msg, setMsg] = useState<string | null>(null);
  const invalid = SLA_SEVERITIES.some((s) => form[s] !== "" && (!/^\d{1,4}$/.test(form[s]) || Number(form[s]) < 1 || Number(form[s]) > 3650));

  async function save(e: FormEvent) {
    e.preventDefault();
    const days = Object.fromEntries(FINDING_SEVERITIES.map((s) => [s, form[s] === "" ? null : Number(form[s])])) as SlaDays;
    try {
      await api("PUT", `/v1/orgs/${orgId}/findings/sla`, { version: sla.version, days });
      toast(t("metrics.slaSaved"));
      setMsg(null);
      onSaved();
    } catch (err) {
      setMsg(errorText(err));
    }
  }
  return (
    <section className="card no-print" aria-labelledby="sla-h">
      <h2 id="sla-h">{t("metrics.slaTitle")}</h2>
      <p className="small">{t(sla.default ? "metrics.slaDefault" : "metrics.slaCustom")}</p>
      {manage ? (
        <form className="form-grid" onSubmit={save} noValidate>
          {SLA_SEVERITIES.map((s) => (
            <label key={s} className="field"><span>{t(`code.severity.${s}`)}</span>
              <input inputMode="numeric" value={form[s]} maxLength={4} placeholder={t("metrics.noDeadline")}
                aria-describedby="sla-hint" onChange={(e) => setForm((f) => ({ ...f, [s]: e.target.value.trim() }))} /></label>
          ))}
          <small id="sla-hint" className={`field--full ${invalid ? "field__error" : "muted"}`}>{t("metrics.slaHint")}</small>
          {msg && <p role="alert" className="state state--error field--full">{msg}</p>}
          <div className="field--full"><button type="submit" className="button button--primary" disabled={invalid}>{t("metrics.slaSave")}</button></div>
        </form>
      ) : (
        <p className="small">{SLA_SEVERITIES.map((s) => `${t(`code.severity.${s}`)}: ${sla.days[s] === null ? t("metrics.noDeadline") : t("metrics.days", { count: sla.days[s]! })}`).join(" · ")}</p>
      )}
    </section>
  );
}
