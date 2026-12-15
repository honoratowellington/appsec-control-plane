import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError, type Org } from "../api";
import { useSession } from "../session";

export function Onboarding() {
  const { t, i18n } = useTranslation();
  const { reload, selectOrg } = useSession();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const org = await api<Org>("POST", "/v1/orgs", { name, locale: i18n.language });
      selectOrg(org.id);
      await reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.code : "generic");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header className="page-header">
        <h1>{t("onboarding.title")}</h1>
        <p className="page-header__intro">{t("onboarding.intro")}</p>
      </header>
      <ol className="steps" aria-label={t("onboarding.stepsLabel")}>
        <li aria-current="step">{t("onboarding.step.org")}</li>
        <li>{t("onboarding.step.members")}</li>
        <li>{t("onboarding.step.systems")}</li>
        <li>{t("onboarding.step.policy")}</li>
        <li>{t("onboarding.step.scm")}</li>
      </ol>
      <div className="grid">
        <form className="card" onSubmit={submit} aria-labelledby="org-h">
          <h2 id="org-h">{t("onboarding.createTitle")}</h2>
          <label className="field">
            <span>{t("onboarding.orgName")}</span>
            <input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          {error && <p role="alert" className="state state--error">{t(`errors.${error}`, { defaultValue: t("errors.generic") })}</p>}
          <button className="button button--primary" type="submit" disabled={busy || !name.trim()}>
            {t("onboarding.create")}
          </button>
        </form>
        <section className="card" aria-labelledby="inv-h">
          <h2 id="inv-h">{t("onboarding.invitedTitle")}</h2>
          <p className="muted">{t("onboarding.invitedBody")}</p>
        </section>
      </div>
    </>
  );
}
