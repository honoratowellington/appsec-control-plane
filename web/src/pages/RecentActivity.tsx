import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { CAN, type AuditEvent } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { useActionLabel } from "./Audit";

/** Last few audit events on the Overview, for roles that can read the audit trail. */
export function RecentActivity() {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const label = useActionLabel();
  const allowed = !!org && CAN.readAudit(org.role);
  const [load] = useApi<AuditEvent[]>(allowed ? `/v1/orgs/${org.id}/audit?limit=5` : null);
  if (!allowed || load.kind !== "ready" || load.data.length === 0) return null;
  const fmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: "short", timeStyle: "short" });
  return (
    <section className="card" aria-labelledby="recent-h">
      <h2 id="recent-h">{t("overview.recent")}</h2>
      <ul className="kv">
        {load.data.map((e) => (
          <li key={e.id}>
            <time className="muted" dateTime={e.occurred_at}>{fmt.format(new Date(e.occurred_at))}</time>{" "}
            {label(e.action)}
          </li>
        ))}
      </ul>
      <p><Link to="/audit">{t("overview.recentAll")}</Link></p>
    </section>
  );
}
