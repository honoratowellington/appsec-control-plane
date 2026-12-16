import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { api, CAN, type SearchResult } from "../api";
import { MODULES } from "../modules";
import { useSession } from "../session";

interface Item { key: string; group: "actions" | "pages" | "systems" | "assets"; label: string; detail?: string; to: string }

const DEBOUNCE_MS = 250;

/** Global search (UX-04). Pages are matched locally; systems and assets come from the API, already scoped. */
export function GlobalSearch() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    function onKey(e: globalThis.KeyboardEvent) {
      const typing = e.target instanceof HTMLElement && e.target.closest("input, textarea, select, [contenteditable]");
      if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <>
      <button type="button" className="topbar__search" onClick={() => setOpen(true)} aria-haspopup="dialog"
        aria-keyshortcuts="Control+K /">
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8">
          <circle cx="7" cy="7" r="5" /><path d="m11 11 3.5 3.5" strokeLinecap="round" />
        </svg>
        <span className="topbar__search-label">{t("globalSearch.open")}</span>
        <kbd aria-hidden="true">Ctrl K</kbd>
      </button>
      {open && <SearchDialog onClose={() => setOpen(false)} />}
    </>
  );
}

function SearchDialog({ onClose }: { onClose: () => void }) {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const navigate = useNavigate();
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);
  const id = useId();
  const [q, setQ] = useState("");
  const [remote, setRemote] = useState<{ q: string; data: SearchResult | null; error: boolean } | null>(null);
  const [active, setActive] = useState(0);
  const canSearchData = !!org && CAN.readInventory(org.role);
  const term = q.trim();

  useEffect(() => {
    opener.current = document.activeElement;
    const d = ref.current;
    if (d && typeof d.showModal === "function") d.showModal();
    else d?.setAttribute("open", "");
    d?.querySelector("input")?.focus();
    return () => {
      if (opener.current instanceof HTMLElement && opener.current.isConnected) opener.current.focus();
    };
  }, []);

  useEffect(() => {
    if (!canSearchData || term.length < 2 || !org) return;
    let live = true;
    const timer = window.setTimeout(() => {
      api<SearchResult>("GET", `/v1/orgs/${org.id}/search?${new URLSearchParams({ q: term })}`)
        .then((data) => live && setRemote({ q: term, data, error: false }))
        .catch(() => live && setRemote({ q: term, data: null, error: true }));
    }, DEBOUNCE_MS);
    return () => { live = false; window.clearTimeout(timer); };
  }, [term, canSearchData, org]);

  const items = useMemo<Item[]>(() => {
    const lc = term.toLocaleLowerCase(i18n.language);
    const manage = !!org && CAN.manageInventory(org.role);
    const actions: Item[] = (manage ? [
      { key: "x:system", group: "actions" as const, label: t("globalSearch.action.newSystem"), to: "/systems?new=1" },
      { key: "x:asset", group: "actions" as const, label: t("globalSearch.action.newAsset"), to: "/inventory?new=1" },
    ] : []).filter((a) => !lc || a.label.toLocaleLowerCase(i18n.language).includes(lc));
    const pages: Item[] = MODULES.filter((m) => !lc || t(`modules.${m.id}`).toLocaleLowerCase(i18n.language).includes(lc))
      .slice(0, lc ? 6 : 15)
      .map((m) => ({ key: `p:${m.id}`, group: "pages", label: t(`modules.${m.id}`), to: m.path }));
    const data = remote && remote.q === term && term.length >= 2 ? remote.data : null;
    const systems: Item[] = (data?.systems ?? []).map((s) => ({
      key: `s:${s.id}`, group: "systems", label: s.name, to: `/systems/${s.id}`,
      detail: `${t(`criticality.${s.detail}`)}${s.status !== "active" ? ` · ${t(`systems.status.${s.status}`)}` : ""}`,
    }));
    const assets: Item[] = (data?.assets ?? []).map((a) => ({
      key: `a:${a.id}`, group: "assets", label: a.name,
      detail: `${a.kind ? t(`assetKind.${a.kind}`) : ""} · ${a.detail}${a.status !== "active" ? ` · ${t(`inventory.status.${a.status}`)}` : ""}`,
      to: `/inventory?${new URLSearchParams({ q: a.name, ...(a.status !== "active" ? { status: "all" } : {}) })}`,
    }));
    return [...actions, ...pages, ...systems, ...assets];
  }, [term, remote, t, i18n.language, org]);

  const current = Math.min(active, Math.max(items.length - 1, 0));
  const pending = canSearchData && term.length >= 2 && (!remote || remote.q !== term);
  const go = (item: Item | undefined) => {
    if (!item) return;
    onClose();
    navigate(item.to);
  };
  function onKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((current + 1) % Math.max(items.length, 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((current - 1 + items.length) % Math.max(items.length, 1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(0); }
    else if (e.key === "End") { e.preventDefault(); setActive(items.length - 1); }
    else if (e.key === "Enter") { e.preventDefault(); go(items[current]); }
    else if (e.key === "Escape") { e.preventDefault(); onClose(); } // a search input would only clear itself
  }

  const groups: Item["group"][] = ["actions", "pages", "systems", "assets"];
  let status = "";
  if (pending) status = t("globalSearch.searching");
  else if (term.length === 1 && canSearchData) status = t("globalSearch.minChars");
  else if (remote?.error && remote.q === term) status = t("globalSearch.error");
  else if (items.length === 0) status = t("globalSearch.none");
  else status = t("globalSearch.count", { count: items.length });

  return (
    <dialog ref={ref} className="dialog dialog--search" aria-label={t("globalSearch.title")}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}>
      <div className="search">
        <label htmlFor={`${id}-in`} className="visually-hidden">{t("globalSearch.title")}</label>
        <input
          id={`${id}-in`} type="search" role="combobox" autoComplete="off" spellCheck={false}
          aria-expanded={items.length > 0} aria-controls={`${id}-list`} aria-autocomplete="list"
          aria-activedescendant={items[current] ? `${id}-${items[current].key}` : undefined}
          placeholder={t(canSearchData ? "globalSearch.placeholder" : "globalSearch.placeholderPages")}
          value={q} maxLength={100}
          onChange={(e) => { setQ(e.target.value); setActive(0); }} onKeyDown={onKey}
        />
        <p className="muted small search__status" role="status" aria-live="polite">{status}</p>
        <div id={`${id}-list`} role="listbox" aria-label={t("globalSearch.results")} className="search__list">
          {groups.map((g) => {
            const list = items.filter((i) => i.group === g);
            if (list.length === 0) return null;
            return (
              <div key={g} role="group" aria-labelledby={`${id}-g-${g}`}>
                <p id={`${id}-g-${g}`} className="search__group" role="presentation">{t(`globalSearch.group.${g}`)}</p>
                {list.map((item) => {
                  const idx = items.indexOf(item);
                  return (
                    <div key={item.key} id={`${id}-${item.key}`} role="option" aria-selected={idx === current}
                      className={`search__item${idx === current ? " search__item--active" : ""}`}
                      onMouseMove={() => setActive(idx)} onClick={() => go(item)}>
                      <span>{item.label}</span>
                      {item.detail && <span className="muted small">{item.detail}</span>}
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
        <p className="muted small search__hint">{t("globalSearch.hint")}</p>
      </div>
    </dialog>
  );
}
