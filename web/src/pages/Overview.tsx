import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

interface Capability { id: string; state: string; note: string }
interface Meta { version: string; merge_authorization: string; capabilities: Capability[] }

/** i18n keys cannot contain dots: "scm.github" -> "scm_github". */
const capKey = (id: string) => id.replace(/\./g, "_");

type Load = { kind: "loading" } | { kind: "error" } | { kind: "ready"; meta: Meta };

export function Overview({ fetcher = fetch, extra }: { fetcher?: typeof fetch; extra?: ReactNode }) {
  const { t } = useTranslation();
  const [load, setLoad] = useState<Load>({ kind: "loading" });

  const run = useCallback(() => {
    setLoad({ kind: "loading" });
    const ctrl = new AbortController();
    fetcher("/api/v1/meta", { signal: ctrl.signal, headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? (r.json() as Promise<Meta>) : Promise.reject(new Error(String(r.status)))))
      .then((meta) => setLoad({ kind: "ready", meta }))
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === "AbortError")) setLoad({ kind: "error" });
      });
    return () => ctrl.abort();
  }, [fetcher]);

  useEffect(() => run(), [run]);

  return (
    <>
      <header className="page-header">
        <h1>{t("overview.title")}</h1>
        <p className="page-header__intro">{t("overview.intro")}</p>
      </header>
      {extra}
      {load.kind === "loading" && <p role="status" className="state">{t("state.loading")}</p>}
      {load.kind === "error" && (
        <div role="alert" className="state state--error">
          <p>{t("state.error")}</p>
          <button type="button" onClick={run}>{t("state.retry")}</button>
        </div>
      )}
      {load.kind === "ready" && (
        <div className="grid">
          <section className="card" aria-labelledby="merge-h">
            <h2 id="merge-h">{t("overview.merge")}</h2>
            <p><span className="badge badge--warn">{t("overview.mergeDisabled")}</span></p>
            <p className="muted">{t("overview.version")}: {load.meta.version}</p>
          </section>
          <section className="card card--wide" aria-labelledby="cap-h">
            <h2 id="cap-h">{t("overview.capabilities")}</h2>
            <table className="table">
              <tbody>
                {load.meta.capabilities.map((c) => (
                  <tr key={c.id}>
                    <th scope="row">
                      <span className="cap__name">{t(`overview.capName.${capKey(c.id)}`, c.id)}</span>
                      <code className="cap__id">{c.id}</code>
                    </th>
                    <td><span className="badge badge--muted">{t(`overview.cap.${c.state}`, c.state)}</span></td>
                    <td className="muted">{t(`overview.capNote.${capKey(c.id)}`, c.note)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </>
  );
}
