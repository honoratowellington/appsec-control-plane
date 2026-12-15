import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { LOCALES, type Locale } from "../i18n";
import { MODULES, type ModuleDef } from "../modules";

const GROUPS: ModuleDef["group"][] = ["operate", "govern", "measure", "configure"];

export function AppShell() {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [navOpen, setNavOpen] = useState(false);
  const searchId = useId();
  const location = useLocation();

  const visible = useMemo(() => {
    const q = query.trim().toLocaleLowerCase(i18n.language);
    if (!q) return MODULES;
    return MODULES.filter((m) => t(`modules.${m.id}`).toLocaleLowerCase(i18n.language).includes(q));
  }, [query, t, i18n.language]);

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
        <span className="topbar__brand">{t("app.name")}</span>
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
        <Outlet />
      </main>
    </div>
  );
}
