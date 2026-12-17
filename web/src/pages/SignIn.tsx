import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { loginUrl, ssoLoginUrl } from "../api";

export function SignIn() {
  const { t } = useTranslation();
  const error = new URLSearchParams(window.location.search).get("login_error");
  const [sso, setSso] = useState(false);
  const [email, setEmail] = useState("");
  const message = error === "sso_unknown" ? "auth.ssoUnknown" : error === "sso_domain" ? "auth.ssoDomain" : "auth.failed";
  function submit(e: FormEvent) {
    e.preventDefault();
    window.location.assign(ssoLoginUrl(email, "/"));
  }
  return (
    <main id="main" className="centered">
      <section className="card card--narrow" aria-labelledby="signin-h">
        <h1 id="signin-h">{t("app.name")}</h1>
        <p className="muted">{t("auth.intro")}</p>
        {error !== null && <p role="alert" className="state state--error">{t(message)}</p>}
        <a className="button button--primary" href={loginUrl()}>{t("auth.signIn")}</a>
        {sso ? (
          <form onSubmit={submit} className="stack" aria-label={t("auth.ssoTitle")}>
            <label htmlFor="sso-email">{t("auth.ssoEmail")}</label>
            <input id="sso-email" type="email" required autoComplete="email" value={email}
              onChange={(e) => setEmail(e.target.value)} />
            <button type="submit">{t("auth.ssoContinue")}</button>
          </form>
        ) : (
          <button type="button" className="button--link" onClick={() => setSso(true)}>{t("auth.ssoTitle")}</button>
        )}
        <p className="muted small">{t("auth.mfaNote")}</p>
      </section>
    </main>
  );
}
