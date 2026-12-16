import { useTranslation } from "react-i18next";
import { CAN, type AuditEvent } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { LoadState } from "./States";
import { EmptyState } from "../components/EmptyState";

export function Audit() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const allowed = !!org && CAN.readAudit(org.role);
  const [load, retry] = useApi<AuditEvent[]>(allowed ? `/v1/orgs/${org.id}/audit?limit=100` : null);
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
            load.data.length === 0 ? <EmptyState title={t("audit.empty")} body={t("audit.emptyBody")} /> : (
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
                    {load.data.map((e) => (
                      <tr key={e.id}>
                        <td>{new Date(e.occurred_at).toLocaleString(i18n.language)}</td>
                        <th scope="row"><code>{e.action}</code></th>
                        <td><code className="break">{e.actor}</code></td>
                        <td><code className="break">{JSON.stringify(e.detail)}</code></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          )}
        </section>
      )}
    </>
  );
}
