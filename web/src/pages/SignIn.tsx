import { useTranslation } from "react-i18next";
import { loginUrl } from "../api";

export function SignIn() {
  const { t } = useTranslation();
  const failed = new URLSearchParams(window.location.search).has("login_error");
  return (
    <main id="main" className="centered">
      <section className="card card--narrow" aria-labelledby="signin-h">
        <h1 id="signin-h">{t("app.name")}</h1>
        <p className="muted">{t("auth.intro")}</p>
        {failed && <p role="alert" className="state state--error">{t("auth.failed")}</p>}
        <a className="button button--primary" href={loginUrl()}>{t("auth.signIn")}</a>
        <p className="muted small">{t("auth.mfaNote")}</p>
      </section>
    </main>
  );
}
