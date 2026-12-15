import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { articles, type Article, type Block } from "../help/content";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { NotFound } from "./NotFound";

interface Meta { version: string }

function text(a: Article): string {
  const parts: string[] = [a.title, a.summary];
  for (const b of a.blocks) {
    if ("p" in b) parts.push(b.p);
    else if ("note" in b) parts.push(b.note);
    else if ("ul" in b) parts.push(...b.ul);
    else if ("ol" in b) parts.push(...b.ol);
    else if ("table" in b) parts.push(...b.table.head, ...b.table.rows.flat());
  }
  return parts.join(" ");
}

export function Help() {
  const { i18n } = useTranslation();
  const { id } = useParams();
  const list = articles(i18n.language);
  if (id) {
    const a = list.find((x) => x.id === id);
    return a ? <ArticleView a={a} /> : <NotFound />;
  }
  return <HelpHome list={list} />;
}

function HelpHome({ list }: { list: Article[] }) {
  const { t, i18n } = useTranslation();
  const { org } = useSession();
  const [q, setQ] = useState("");
  const inputId = useId();
  const term = q.trim().toLocaleLowerCase(i18n.language);
  const found = useMemo(
    () => (term ? list.filter((a) => text(a).toLocaleLowerCase(i18n.language).includes(term)) : list),
    [term, list, i18n.language],
  );
  const mine = org ? list.filter((a) => a.roles.includes(org.role) && a.roles.length < 5) : [];
  return (
    <>
      <header className="page-header">
        <h1>{t("modules.help")}</h1>
        <p className="page-header__intro">{t("help.intro")}</p>
      </header>
      <div className="field field--search">
        <label htmlFor={inputId}>{t("help.search")}</label>
        <input id={inputId} type="search" value={q} maxLength={100} onChange={(e) => setQ(e.target.value)}
          aria-describedby={`${inputId}-n`} />
        <small id={`${inputId}-n`} className="muted" role="status">{t("help.found", { count: found.length })}</small>
      </div>
      {!term && org && mine.length > 0 && (
        <section aria-labelledby="help-mine" className="help-section">
          <h2 id="help-mine">{t("help.forRole", { role: t(`roles.${org.role}`) })}</h2>
          <ArticleCards list={mine} />
        </section>
      )}
      <section aria-labelledby="help-all" className="help-section">
        <h2 id="help-all">{term ? t("help.results") : t(mine.length ? "help.others" : "help.all")}</h2>
        {found.length === 0 ? <p className="muted">{t("help.none")}</p>
          : <ArticleCards list={term ? found : found.filter((a) => !mine.includes(a))} />}
      </section>
      <VersionFooter />
    </>
  );
}

function ArticleCards({ list }: { list: Article[] }) {
  return (
    <ul className="help-cards">
      {list.map((a) => (
        <li key={a.id} className="card">
          <h3><Link to={`/help/${a.id}`}>{a.title}</Link></h3>
          <p className="muted small">{a.summary}</p>
        </li>
      ))}
    </ul>
  );
}

function ArticleView({ a }: { a: Article }) {
  const { t } = useTranslation();
  return (
    <>
      <nav aria-label={t("common.breadcrumb")} className="breadcrumb">
        <Link to="/help">{t("modules.help")}</Link>
      </nav>
      <article className="card help-article" aria-labelledby="art-h">
        <h1 id="art-h">{a.title}</h1>
        <p className="page-header__intro">{a.summary}</p>
        {a.blocks.map((b, i) => <BlockView key={i} b={b} />)}
        {a.id === "limits" && <VersionFooter />}
      </article>
    </>
  );
}

function BlockView({ b }: { b: Block }) {
  const { t } = useTranslation();
  if ("p" in b) return <p>{b.p}</p>;
  if ("note" in b) return <p className="callout callout--warn" role="note">{b.note}</p>;
  if ("ul" in b) return <ul>{b.ul.map((x) => <li key={x}>{x}</li>)}</ul>;
  if ("ol" in b) return <ol>{b.ol.map((x) => <li key={x}>{x}</li>)}</ol>;
  if ("links" in b) {
    return <p className="actions">{b.links.map((l) => <Link key={l.to} className="button" to={l.to}>{l.label}</Link>)}</p>;
  }
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={t("help.table")}>
      <table className="table">
        <thead><tr>{b.table.head.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>
          {b.table.rows.map((r) => (
            <tr key={r[0]}>{r.map((c, i) => (i === 0 ? <th key={i} scope="row">{c}</th> : <td key={i}>{c}</td>))}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function VersionFooter() {
  const { t } = useTranslation();
  const [meta] = useApi<Meta>("/v1/meta");
  return (
    <p className="muted small help-version">
      {t("help.version", { version: meta.kind === "ready" ? meta.data.version : "—" })}
      {" · "}<Link to="/help/limits">{t("help.limitsLink")}</Link>
    </p>
  );
}
