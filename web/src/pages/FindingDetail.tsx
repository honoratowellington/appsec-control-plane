import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { api, CAN, type FindingDetail as Detail, type FindingStatus } from "../api";
import { useDialog } from "../components/Dialog";
import { useToast } from "../components/Toast";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, FindingStatusBadge, Forbidden, fmtDate, SevBadge } from "./common";
import { LoadState } from "./States";

/** One finding: where, why it matters, how to fix, and its full history (ADR-0021). */
export function FindingDetail() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { org } = useSession();
  const allowed = !!org && CAN.readFindings(org.role);
  const [load, retry] = useApi<Detail>(allowed ? `/v1/orgs/${org.id}/findings/${id}` : null);
  if (!org || !allowed) return <Forbidden title={t("modules.findings")} />;
  return (
    <>
      <nav aria-label={t("common.breadcrumb")} className="breadcrumb">
        <Link to="/findings">{t("modules.findings")}</Link>
      </nav>
      <LoadState load={load} retry={retry} />
      {load.kind === "ready" && (
        <FindingView f={load.data} orgId={org.id} triage={CAN.triageFindings(org.role)} reload={retry} />
      )}
    </>
  );
}

const CWE_URL = (cwe: string) => `https://cwe.mitre.org/data/definitions/${cwe.replace(/^CWE-/, "")}.html`;

function FindingView({ f, orgId, triage, reload }: { f: Detail; orgId: string; triage: boolean; reload: () => void }) {
  const { t, i18n } = useTranslation();
  const location = `${f.path || f.asset_name}${f.start_line ? `:${f.start_line}` : ""}${
    f.end_line && f.end_line !== f.start_line ? `-${f.end_line}` : ""}`;
  return (
    <>
      <header className="page-header">
        <h1>{f.title}</h1>
        <p className="page-header__intro">
          <SevBadge value={f.severity} /> <FindingStatusBadge value={f.status} /> · {t(`code.category.${f.category}`)} · {f.tool}
        </p>
      </header>
      <div className="grid grid--2">
        <section className="card" aria-labelledby="where-h">
          <h2 id="where-h">{t("code.where")}</h2>
          <dl className="dl">
            <dt>{t("code.repository")}</dt><dd>{f.asset_name}{f.default_branch && <span className="muted"> · {f.default_branch}</span>}</dd>
            <dt>{t("code.location")}</dt><dd><code className="break">{location}</code></dd>
            <dt>{t("code.rule")}</dt><dd><code className="break">{f.rule_id}</code></dd>
            {f.package && (<>
              <dt>{t("code.package")}</dt>
              <dd><code>{f.package}{f.installed_version ? `@${f.installed_version}` : ""}</code></dd>
              <dt>{t("code.fixedVersion")}</dt><dd>{f.fixed_version ?? t("code.noFixYet")}</dd>
            </>)}
            {f.cve && (<><dt>{t("code.advisory")}</dt><dd><code>{f.cve}</code></dd></>)}
            {f.cwe.length > 0 && (<>
              <dt>CWE</dt>
              <dd>{f.cwe.map((c, i) => (
                <span key={c}>{i > 0 && ", "}<a href={CWE_URL(c)} target="_blank" rel="noreferrer noopener">{c}</a></span>
              ))}</dd>
            </>)}
            <dt>{t("modules.systems")}</dt>
            <dd>{f.systems.length === 0 ? <span className="badge badge--warn">{t("inventory.unlinked")}</span>
              : f.systems.map((s, i) => <span key={s.id}>{i > 0 && ", "}<Link to={`/systems/${s.id}`}>{s.name}</Link></span>)}</dd>
            <dt>{t("code.firstSeen")}</dt><dd>{fmtDate(f.first_seen_at, i18n.language)}</dd>
            <dt>{t("code.lastSeen")}</dt><dd>{fmtDate(f.last_seen_at, i18n.language)}</dd>
          </dl>
        </section>
        <section className="card" aria-labelledby="what-h">
          <h2 id="what-h">{t("code.whatToDo")}</h2>
          {f.message ? <p className="pre-wrap">{f.message}</p> : (
            <p className="muted">{f.category === "secrets" ? t("code.secretNoMessage") : t("code.noMessage")}</p>
          )}
          <p className="small">{t(`code.advice.${f.category}`)}</p>
          {f.help_uri && (
            <p><a href={f.help_uri} target="_blank" rel="noreferrer noopener">{t("code.ruleDocs")}</a></p>
          )}
        </section>
        <TriageCard f={f} orgId={orgId} triage={triage} reload={reload} />
        <section className="card" aria-labelledby="hist-h">
          <h2 id="hist-h">{t("code.history")}</h2>
          <ol className="timeline">
            {f.events.map((e, i) => (
              <li key={i}>
                <time dateTime={e.occurred_at}>{fmtDate(e.occurred_at, i18n.language)}</time>{" "}
                <strong>{t(`code.event.${e.kind}`, { status: t(`code.status.${e.to_status}`) })}</strong>
                <span className="muted"> · {e.actor_email ?? (e.actor.startsWith("ingest_token:") ? t("code.actorCi") : e.actor)}</span>
                {e.reason && <div className="small">“{e.reason}”</div>}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </>
  );
}

function TriageCard({ f, orgId, triage, reload }: { f: Detail; orgId: string; triage: boolean; reload: () => void }) {
  const { t, i18n } = useTranslation();
  const dialog = useDialog();
  const toast = useToast();
  async function change(status: Exclude<FindingStatus, "fixed">) {
    const reason = await dialog.prompt({
      title: t(`code.triage.${status}.title`), body: t(`code.triage.${status}.body`),
      label: t("code.triage.reason"), minLength: 10, maxLength: 2000, confirmLabel: t(`code.triage.${status}.action`),
    });
    if (!reason) return;
    try {
      await api("POST", `/v1/orgs/${orgId}/findings/${f.id}/triage`, { status, reason, version: f.version });
      toast(t("code.triage.saved"));
    } catch (err) {
      await dialog.alert({ title: t("code.triage.title"), body: errorText(err) });
    }
    reload();
  }
  return (
    <section className="card" aria-labelledby="triage-h">
      <h2 id="triage-h">{t("code.triage.title")}</h2>
      {f.status === "fixed" ? (
        <p>{t("code.triage.fixedNote", { date: fmtDate(f.fixed_at, i18n.language) })}</p>
      ) : f.triaged_at && f.status !== "open" ? (
        <p>{t("code.triage.current", { status: t(`code.status.${f.status}`), who: f.triaged_by_email ?? "",
          date: fmtDate(f.triaged_at, i18n.language) })}<br /><span className="muted">“{f.triage_reason}”</span></p>
      ) : (
        <p className="muted">{t("code.triage.openNote")}</p>
      )}
      {triage && f.status !== "fixed" ? (
        <div className="empty__buttons">
          {f.status !== "accepted_risk" && (
            <button type="button" onClick={() => void change("accepted_risk")}>{t("code.triage.accepted_risk.action")}</button>
          )}
          {f.status !== "false_positive" && (
            <button type="button" onClick={() => void change("false_positive")}>{t("code.triage.false_positive.action")}</button>
          )}
          {f.status !== "open" && (
            <button type="button" onClick={() => void change("open")}>{t("code.triage.open.action")}</button>
          )}
        </div>
      ) : !triage && <p className="small muted">{t("code.triage.readOnly")}</p>}
      <p className="small muted">{t("code.triage.autoFix")}</p>
    </section>
  );
}
