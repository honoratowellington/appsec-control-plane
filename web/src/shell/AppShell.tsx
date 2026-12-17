import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, NavLink, Outlet, useLocation } from "react-router-dom";
import { GlobalSearch } from "../components/GlobalSearch";
import { LOCALES, type Locale } from "../i18n";
import { MODULES, type ModuleDef } from "../modules";
import { Onboarding } from "../pages/Onboarding";
import { useSession } from "../session";

const GROUPS: ModuleDef["group"][] = ["operate", "govern", "measure", "configure"];

export function AppShell() {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [navOpen, setNavOpen] = useState(false);
  const searchId = useId();
  const location = useLocation();
  const { state, org, selectOrg, logout } = useSession();
  const me = state.kind === "ready" ? state.me : null;
  const roles = me?.platform_roles ?? [];
  const needsOnboarding = !org && location.pathname !== "/invite" && location.pathname !== "/consultant";

  const visible = useMemo(() => {
    const q = query.trim().toLocaleLowerCase(i18n.language);
    if (!q) return MODULES;
    return MODULES.filter((m) => t(`modules.${m.id}`).toLocaleLowerCase(i18n.language).includes(q));
  }, [query, t, i18n.language]);

  // Staff without a customer membership start in their own workspace, not in onboarding.
  if (!org && location.pathname === "/") {
    if (roles.includes("platform_owner")) return <Navigate to="/owner" replace />;
    if (roles.includes("consultant")) return <Navigate to="/consultant" replace />;
  }

  return (
    <div className={`shell${navOpen ? " shell--nav-open" : ""}`}>
      <a className="skip-link" href="#main">{t("app.skip")}</a>
      <header className="topbar">
        <button
          type="button"
          className="topbar__menu"
          aria-expanded={navOpen}
          aria-controls="primary-nav"
          onClick={() => setNavOpen((v) => !v)}
        >
          {navOpen ? t("app.closeMenu") : t("app.menu")}
        </button>
        <span className="topbar__brand">
          <svg className="topbar__logo" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false">
            <path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3Z" fill="currentColor" />
            <path d="m8.5 12 2.5 2.5 4.5-5" fill="none" stroke="var(--accent-ink)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {t("app.name")}
        </span>
        {me && me.organizations.length > 0 && (
          <label className="topbar__org">
            <span className="visually-hidden">{t("user.org")}</span>
            <select value={org?.id ?? ""} onChange={(e) => selectOrg(e.target.value)}>
              {me.organizations.map((o) => (
                <option key={o.id} value={o.id}>{o.name}</option>
              ))}
            </select>
          </label>
        )}
        <GlobalSearch />
        <label className="topbar__lang">
          <span className="visually-hidden">{t("lang.label")}</span>
          <select
            value={i18n.language}
            onChange={(e) => void i18n.changeLanguage(e.target.value as Locale)}
          >
            {LOCALES.map((l) => (
              <option key={l} value={l}>{t(`lang.${l}`)}</option>
            ))}
          </select>
        </label>
        {me && (
          <div className="topbar__user">
            <span className="topbar__email" title={me.email}>{me.email}</span>
            {org && <span className="badge badge--muted">{t(`roles.${org.role}`)}</span>}
            {roles.includes("platform_owner") && <Link to="/owner" className="topbar__link">{t("owner.open")}</Link>}
            <button type="button" onClick={() => void logout()}>{t("user.logout")}</button>
          </div>
        )}
      </header>

      <nav id="primary-nav" className="sidenav" aria-label={t("app.name")}>
        <div className="sidenav__search">
          <label htmlFor={searchId} className="visually-hidden">{t("search.label")}</label>
          <input
            id={searchId}
            type="search"
            placeholder={t("search.placeholder")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <label className="sidenav__lang">
          <span>{t("lang.label")}</span>
          <select value={i18n.language} onChange={(e) => void i18n.changeLanguage(e.target.value as Locale)}>
            {LOCALES.map((l) => (
              <option key={l} value={l}>{t(`lang.${l}`)}</option>
            ))}
          </select>
        </label>
        {roles.length > 0 && (
          <ul className="sidenav__extra">
            {roles.includes("consultant") && (
              <li><NavLink to="/consultant" onClick={() => setNavOpen(false)}>{t("consultant.title")}</NavLink></li>
            )}
            {roles.includes("platform_owner") && <li className="sidenav__owner"><Link to="/owner">{t("owner.open")}</Link></li>}
          </ul>
        )}
        {visible.length === 0 && <p className="sidenav__empty" role="status">{t("search.empty")}</p>}
        {GROUPS.map((g) => {
          const items = visible.filter((m) => m.group === g);
          if (items.length === 0) return null;
          return (
            <section key={g} className="sidenav__group" aria-labelledby={`nav-${g}`}>
              <h2 id={`nav-${g}`} className="sidenav__heading">{t(`groups.${g}`)}</h2>
              <ul>
                {items.map((m) => (
                  <li key={m.id}>
                    <NavLink to={m.path} end={m.path === "/"} onClick={() => setNavOpen(false)}>
                      {t(`modules.${m.id}`)}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </nav>

      <main id="main" className="content" tabIndex={-1} key={location.pathname}>
        {org?.access === "consultant" && !needsOnboarding && (
          <p className="callout callout--warn consultant-banner" role="note">
            {t("consultant.banner", {
              org: org.name, role: t(`roles.${org.role}`),
              date: org.access_expires_at ? new Date(org.access_expires_at).toLocaleString(i18n.language) : "—",
            })}
          </p>
        )}
        {org?.demo && !needsOnboarding && (
          <p className="callout callout--warn demo-banner" role="note">{t("demo.banner")}</p>
        )}
        {needsOnboarding ? <Onboarding /> : <Outlet />}
      </main>
    </div>
  );
}
