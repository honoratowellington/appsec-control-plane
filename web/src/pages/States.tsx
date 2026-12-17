import { useTranslation } from "react-i18next";
import type { Load } from "../useApi";

/** Renders loading / error states; returns null when data is ready. */
export function LoadState({ load, retry }: { load: Load<unknown>; retry: () => void }) {
  const { t } = useTranslation();
  if (load.kind === "loading") return <p role="status" className="state">{t("state.loading")}</p>;
  if (load.kind === "error") {
    const key = ["mfa_required", "sso_required", "forbidden", "not_found"].includes(load.code) ? load.code : "generic";
    return (
      <div role="alert" className="state state--error">
        <p>{t(`errors.${key}`)}</p>
        {key === "generic" && <button type="button" onClick={retry}>{t("state.retry")}</button>}
      </div>
    );
  }
  return null;
}
