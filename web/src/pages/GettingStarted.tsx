import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { CAN, type CodeSummary, type InventorySummary, type Member, type Policy } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";

/** done: true/false from data, "loading" while fetching, null when it could not be read. */
interface Step { id: string; done: boolean | null | "loading"; to: string }
function state<T>(load: { kind: string; data?: T }, f: (d: T) => boolean): boolean | null | "loading" {
  if (load.kind === "loading") return "loading";
  return load.kind === "ready" ? f(load.data as T) : null;
}

/** Guided onboarding from real state only. Steps whose data cannot be read are not shown as done. */
export function GettingStarted() {
  const { t } = useTranslation();
  const { org } = useSession();
  const show = !!org && CAN.manageInventory(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const [members] = useApi<Member[]>(show ? `${base}/members` : null);
  const [summary] = useApi<InventorySummary>(show ? `${base}/inventory/summary` : null);
  const [policies] = useApi<Policy[]>(show ? `${base}/policies` : null);
  const [code] = useApi<CodeSummary>(show ? `${base}/code/summary` : null);
  if (!show) return null;
  const steps: Step[] = [
    { id: "org", done: true, to: "/admin" },
    { id: "members", done: state<Member[]>(members, (d) => d.filter((m) => m.status === "active").length > 1), to: "/admin" },
    { id: "systems", done: state<InventorySummary>(summary, (d) => d.systems_active > 0), to: "/systems" },
    { id: "classify", done: state<InventorySummary>(summary, (d) => d.systems_active > 0 && d.systems_unclassified === 0), to: "/systems" },
    { id: "assets", done: state<InventorySummary>(summary, (d) => d.assets_unique > 0 && d.assets_unlinked === 0), to: "/inventory" },
    { id: "policy", done: state<Policy[]>(policies, (d) => d.some((p) => p.scope_type === "org")), to: "/policies" },
    { id: "code", done: state<CodeSummary>(code, (d) => d.repositories_active > 0 && d.last_scan_at !== null), to: "/scans" },
  ];
  const done = steps.filter((x) => x.done === true).length;
  if (done === steps.length) return null;
  if (steps.some((x) => x.done === "loading")) {
    return <p role="status" className="state">{t("state.loading")}</p>;
  }
  const next = steps.find((x) => x.done === false);
  return (
    <section className="card getting-started" aria-labelledby="gs-h">
      <div className="card__header">
        <h2 id="gs-h">{t("gettingStarted.title")}</h2>
        <span className="muted small">{t("gettingStarted.progress", { done, total: steps.length })}</span>
      </div>
      <progress max={steps.length} value={done} aria-labelledby="gs-h" />
      {next && (
        <div className="gs-next">
          <span className="muted small">{t("gettingStarted.nextLabel")}</span>
          <Link className="button button--primary" to={next.to}>{t(`gettingStarted.step.${next.id}`)}</Link>
        </div>
      )}
      <ol className="gs-steps">
        {steps.map((x) => (
          <li key={x.id} className={`gs-step${x.done === true ? " gs-step--done" : ""}${x === next ? " gs-step--next" : ""}`}>
            <span className={`badge ${x.done === true ? "badge--info" : "badge--outline"}`}>
              {t(x.done === true ? "gettingStarted.done" : x.done === null ? "gettingStarted.unknown" : "gettingStarted.todo")}
            </span>
            <span className="gs-step__text">
              <Link to={x.to}>{t(`gettingStarted.step.${x.id}`)}</Link>
              <span className="muted small">{t(`gettingStarted.hint.${x.id}`)}</span>
            </span>
          </li>
        ))}
        <li className="gs-step">
          <span className="badge badge--muted">{t("gettingStarted.planned")}</span>
          <span className="gs-step__text">
            <span>{t("gettingStarted.step.scm")}</span>
            <span className="muted small">{t("gettingStarted.hint.scm")}</span>
          </span>
        </li>
      </ol>
      <p className="small"><Link to="/help/quickstart">{t("gettingStarted.guide")}</Link></p>
    </section>
  );
}
