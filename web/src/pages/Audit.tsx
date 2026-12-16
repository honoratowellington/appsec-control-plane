import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api, CAN, type AuditEvent, type Member } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { LoadState } from "./States";
import { EmptyState } from "../components/EmptyState";

const PAGE = 50;

/** Readable name for an audit action; unknown actions fall back to their code. */
function useActionLabel() {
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

/** CSV of what is on screen; cells are quoted, and formula-leading values are neutralised (CSV injection). */
export function auditCsv(rows: AuditEvent[], actorName: (id: string) => string): string {
  const cell = (v: string) => {
    const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v;
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const head = ["occurred_at", "action", "actor", "target", "detail"];
  const body = rows.map((e) =>
    [e.occurred_at, e.action, actorName(e.actor), e.target ?? "", JSON.stringify(e.detail)].map(cell).join(","));
  return [head.join(","), ...body].join("\r\n") + "\r\n";
}

function download(name: string, content: string) {
  const url = URL.createObjectURL(new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function Audit() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const label = useActionLabel();
  const allowed = !!org && CAN.readAudit(org.role);
  const base = allowed ? `/v1/orgs/${org.id}/audit` : null;
  const [load, retry] = useApi<AuditEvent[]>(base ? `${base}?limit=${PAGE}` : null);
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
      const page = await api<AuditEvent[]>("GET", `${base}?limit=${PAGE}&before=${last.id}`);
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
          <LoadState load={load} retry={retry} />
          {load.kind === "ready" && (
            rows.length === 0 ? <EmptyState title={t("audit.empty")} body={t("audit.emptyBody")} /> : (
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
                    onClick={() => download(`auditoria-${new Date().toISOString().slice(0, 10)}.csv`,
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
