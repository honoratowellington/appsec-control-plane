import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, CAN, type AuditEvent, type Member } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { LoadState } from "./States";
import { EmptyState } from "../components/EmptyState";
import { downloadCsv, toCsv, today } from "../components/csv";

const PAGE = 50;
/** Action families the API filters by (`?action=system` matches every `system.*`). */
export const AUDIT_FAMILIES = ["auth", "member", "invitation", "system", "asset", "policy", "code", "finding", "org", "consultant"] as const;

/** Readable name for an audit action; unknown actions fall back to their code. */
export function useActionLabel() {
  const { t, i18n } = useTranslation();
  return (action: string) => {
    const key = `audit.actions.${action.replace(/\./g, "_")}`;
    return i18n.exists(key) ? t(key) : action;
  };
}

function Detail({ detail }: { detail: Record<string, unknown> }) {
  const entries = Object.entries(detail);
  if (entries.length === 0) return <span className="muted">—</span>;
  return (
    <ul className="kv">
      {entries.map(([k, v]) => (
        <li key={k}>
          <span className="muted">{k}</span>{" "}
          <code className="break">{typeof v === "string" ? v : JSON.stringify(v)}</code>
        </li>
      ))}
    </ul>
  );
}

/** CSV of what is on screen. */
export function auditCsv(rows: AuditEvent[], actorName: (id: string) => string): string {
  return toCsv(
    ["occurred_at", "action", "actor", "target", "detail"],
    rows.map((e) => [e.occurred_at, e.action, actorName(e.actor), e.target ?? "", JSON.stringify(e.detail)]),
  );
}

export function Audit() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const label = useActionLabel();
  const allowed = !!org && CAN.readAudit(org.role);
  const base = allowed ? `/v1/orgs/${org.id}/audit` : null;
  const [family, setFamily] = useState("");
  const filter = family ? `&action=${family}` : "";
  const [load, retry] = useApi<AuditEvent[]>(base ? `${base}?limit=${PAGE}${filter}` : null);
  // Members name the actors; consultants, support staff and the CLI are not members and keep their id.
  const [members] = useApi<Member[]>(allowed ? `/v1/orgs/${org.id}/members` : null);
  const names = new Map(
    members.kind === "ready" ? members.data.map((m) => [m.user_id, m.display_name || m.email] as const) : [],
  );
  const [older, setOlder] = useState<AuditEvent[]>([]);
  const [more, setMore] = useState<"idle" | "loading" | "done" | "error">("idle");
  useEffect(() => {
    setOlder([]);
    setMore("idle");
  }, [load]);

  const rows = load.kind === "ready" ? [...load.data, ...older] : [];
  const hasMore = load.kind === "ready" && load.data.length === PAGE && more !== "done";

  async function loadMore() {
    const last = rows[rows.length - 1];
    if (!base || !last) return;
    setMore("loading");
    try {
      const page = await api<AuditEvent[]>("GET", `${base}?limit=${PAGE}&before=${last.id}${filter}`);
      setOlder((o) => [...o, ...page]);
      setMore(page.length < PAGE ? "done" : "idle");
    } catch {
      setMore("error");
    }
  }

  return (
    <>
      <header className="page-header">
        <h1>{t("modules.audit")}</h1>
        <p className="page-header__intro">{t("audit.intro")}</p>
      </header>
      {!allowed ? (
        <p role="alert" className="state state--error">{t("errors.forbidden")}</p>
      ) : (
        <section className="card">
          <div className="toolbar">
            <label className="field field--inline"><span>{t("audit.family")}</span>
              <select value={family} onChange={(e) => setFamily(e.target.value)}>
                <option value="">{t("common.all")}</option>
                {AUDIT_FAMILIES.map((f) => <option key={f} value={f}>{t(`audit.families.${f}`)}</option>)}
              </select></label>
          </div>
          <LoadState load={load} retry={retry} />
          {load.kind === "ready" && (
            rows.length === 0 ? (family
              ? <EmptyState title={t("common.noResults")} body={t("common.noResultsBody")}
                  action={<button type="button" className="button" onClick={() => setFamily("")}>{t("common.clearFilters")}</button>} />
              : <EmptyState title={t("audit.empty")} body={t("audit.emptyBody")} />) : (
              <>
                <div className="table-wrap" tabIndex={0} role="region" aria-label={t("modules.audit")}>
                  <table className="table">
                    <thead>
                      <tr>
                        <th scope="col">{t("audit.when")}</th>
                        <th scope="col">{t("audit.action")}</th>
                        <th scope="col">{t("audit.actor")}</th>
                        <th scope="col">{t("audit.detail")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((e) => (
                        <tr key={e.id}>
                          <td>
                            <time dateTime={e.occurred_at}>{new Date(e.occurred_at).toLocaleString(i18n.language)}</time>
                          </td>
                          <th scope="row">
                            {label(e.action)}
                            <br /><code className="muted">{e.action}</code>
                          </th>
                          <td>
                            {names.has(e.actor)
                              ? <span title={e.actor}>{names.get(e.actor)}</span>
                              : <code className="break">{e.actor}</code>}
                          </td>
                          <td>
                            {e.target && <div><span className="muted">{t("audit.target")}</span> <code className="break">{e.target}</code></div>}
                            <Detail detail={e.detail} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="toolbar">
                  <p className="muted" aria-live="polite">{t("audit.count", { count: rows.length })}</p>
                  <button type="button" className="button"
                    onClick={() => downloadCsv(`auditoria-${today()}.csv`,
                      auditCsv(rows, (id) => names.get(id) ?? id))}>
                    {t("audit.export")}
                  </button>
                </div>
                {more === "error" && <p role="alert" className="state state--error">{t("errors.generic")}</p>}
                {hasMore && (
                  <button type="button" className="button" disabled={more === "loading"} onClick={() => void loadMore()}>
                    {more === "loading" ? t("audit.loadingMore") : t("audit.loadMore")}
                  </button>
                )}
              </>
            )
          )}
        </section>
      )}
    </>
  );
}
