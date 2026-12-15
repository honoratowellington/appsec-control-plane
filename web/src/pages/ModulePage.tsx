import { useTranslation } from "react-i18next";
import type { ModuleDef } from "../modules";

export function ModulePage({ module }: { module: ModuleDef }) {
  const { t } = useTranslation();
  const current = module.release === "0.3";
  return (
    <>
      <header className="page-header">
        <h1>{t(`modules.${module.id}`)}</h1>
      </header>
      <section className="empty-state" aria-live="polite">
        <span className={`badge ${current ? "badge--info" : "badge--muted"}`}>
          {t(current ? "state.building" : "state.planned", { release: module.release })}
        </span>
        <p>{t("state.plannedBody")}</p>
      </section>
    </>
  );
}
