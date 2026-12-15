import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api, ApiError, type Org } from "../api";
import { useSession } from "../session";

const KEY = "acp.invite";

/** Moves an invitation token from the URL fragment to sessionStorage (survives the login redirect). */
export function stashInviteToken(): void {
  if (window.location.pathname === "/invite" && window.location.hash.length > 1) {
    sessionStorage.setItem(KEY, window.location.hash.slice(1));
    history.replaceState(null, "", window.location.pathname);
  }
}

function takeInviteToken(): string {
  stashInviteToken();
  const token = sessionStorage.getItem(KEY) ?? "";
  sessionStorage.removeItem(KEY);
  return token;
}

/** Accepts an invitation whose token travels in the URL fragment (never sent to servers). */
export function Invite() {
  const { t } = useTranslation();
  const { reload, selectOrg } = useSession();
  const [result, setResult] = useState<"working" | "ok" | "invalid" | "error">("working");
  const [org, setOrg] = useState<Org | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const token = takeInviteToken();
    if (token.length < 20) {
      setResult("invalid");
      return;
    }
    api<Org>("POST", "/v1/invitations/accept", { token })
      .then(async (o) => {
        setOrg(o);
        selectOrg(o.id);
        await reload();
        setResult("ok");
      })
      .catch((e: unknown) => setResult(e instanceof ApiError && e.status === 404 ? "invalid" : "error"));
  }, [reload, selectOrg]);

  return (
    <section className="empty-state" aria-live="polite">
      <h1>{t("invite.title")}</h1>
      {result === "working" && <p role="status">{t("state.loading")}</p>}
      {result === "ok" && org && (
        <>
          <p>{t("invite.ok", { org: org.name, role: t(`roles.${org.role}`) })}</p>
          <Link to="/">{t("notFound.back")}</Link>
        </>
      )}
      {result === "invalid" && <p role="alert">{t("invite.invalid")}</p>}
      {result === "error" && <p role="alert">{t("errors.generic")}</p>}
    </section>
  );
}
