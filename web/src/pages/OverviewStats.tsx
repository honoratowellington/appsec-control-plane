import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { CAN, type CodeSummary, type InventorySummary } from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";

/** Key inventory numbers on the overview, each one a shortcut to where it is acted on. */
export function OverviewStats() {
  const { t } = useTranslation();
  const { org } = useSession();
  const allowed = !!org && CAN.readInventory(org.role);
  const [summary] = useApi<InventorySummary>(allowed ? `/v1/orgs/${org!.id}/inventory/summary` : null);
  const [code] = useApi<CodeSummary>(allowed ? `/v1/orgs/${org!.id}/code/summary` : null);
  if (!allowed || summary.kind !== "ready") return null;
  const d = summary.data;
  const tiles: { label: string; value: number; to: string; tone?: "attention" }[] = [
    { label: t("overview.kpi.systems"), value: d.systems_active, to: "/systems" },
    {
      label: t("overview.kpi.unclassified"), value: d.systems_unclassified,
      to: d.systems_unclassified > 0 ? "/systems?unclassified=1" : "/systems",
      tone: d.systems_unclassified > 0 ? "attention" : undefined,
    },
    { label: t("overview.kpi.assets"), value: d.assets_unique, to: "/inventory" },
    {
      label: t("overview.kpi.unlinked"), value: d.assets_unlinked,
      to: d.assets_unlinked > 0 ? "/inventory?unlinked=1" : "/inventory",
      tone: d.assets_unlinked > 0 ? "attention" : undefined,
    },
  ];
  if (code.kind === "ready" && code.data.repositories_active > 0) {
    const open = Object.values(code.data.open).reduce((a, b) => a + b, 0);
    tiles.unshift(
      {
        label: t("code.kpiCritical"), value: code.data.open.critical,
        to: code.data.open.critical > 0 ? "/findings?severity=critical" : "/findings",
        tone: code.data.open.critical > 0 ? "attention" : undefined,
      },
      { label: t("code.kpiOpen"), value: open, to: "/findings" },
    );
  }
  return (
    <section className="stats stats--links" aria-label={t("overview.kpi.label")}>
      {tiles.map((k) => (
        <Link key={k.label} to={k.to} className={`stat stat--link${k.tone ? " stat--attention" : ""}`}>
          <span className="stat__value">{k.value}</span>
          <span className="stat__label">{k.label}</span>
        </Link>
      ))}
    </section>
  );
}
