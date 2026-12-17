import { useTranslation } from "react-i18next";
import { ApiError } from "../api";
import i18n from "../i18n";

export function errorText(e: unknown): string {
  const code = e instanceof ApiError ? e.code : "generic";
  return i18n.t(`errors.${code}`, { defaultValue: i18n.t("errors.generic") });
}

export function Forbidden({ title }: { title: string }) {
  const { t } = useTranslation();
  return (
    <>
      <header className="page-header"><h1>{title}</h1></header>
      <p role="alert" className="state state--error">{t("errors.forbidden")}</p>
    </>
  );
}

const CRIT_TONE: Record<string, string> = {
  critical: "badge--danger", high: "badge--warn", medium: "badge--info", low: "badge--muted",
  unclassified: "badge--outline",
};

export function CritBadge({ value }: { value: string }) {
  const { t } = useTranslation();
  return <span className={`badge ${CRIT_TONE[value] ?? "badge--muted"}`}>{t(`criticality.${value}`)}</span>;
}

export function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="stat">
      <span className="stat__value">{value}</span>
      <span className="stat__label">{label}</span>
      {hint && <span className="stat__hint">{hint}</span>}
    </div>
  );
}

const SEV_TONE: Record<string, string> = {
  critical: "badge--danger", high: "badge--warn", medium: "badge--info", low: "badge--muted", info: "badge--outline",
};

export function SevBadge({ value }: { value: string }) {
  const { t } = useTranslation();
  return <span className={`badge ${SEV_TONE[value] ?? "badge--muted"}`}>{t(`code.severity.${value}`)}</span>;
}

export function FindingStatusBadge({ value }: { value: string }) {
  const { t } = useTranslation();
  const tone = value === "open" ? "badge--warn" : value === "fixed" ? "badge--info" : "badge--muted";
  return <span className={`badge ${tone}`}>{t(`code.status.${value}`)}</span>;
}

export function fmtDate(value: string | null | undefined, lang: string): string {
  return value ? new Date(value).toLocaleString(lang) : "";
}
