import { useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import {
  api, CAN, GATED_MODULES, POLICY_MODULES, validBranch, type PolicyMode, type Baseline, type EffectivePolicy, type Policy,
  type PolicyModule, type PolicyRule, type PolicyTemplate, type PolicyVersion, type Severity,
  type SystemSummary,
} from "../api";
import { useSession } from "../session";
import { useApi } from "../useApi";
import { errorText, Forbidden } from "./common";
import { LoadState } from "./States";

/** The three exact choices. "high" means High ONLY: it does not include Critical. */
type SevChoice = "both" | "critical" | "high";
const SEV_CHOICES: SevChoice[] = ["both", "critical", "high"];
const SEV_VALUES: Record<SevChoice, Severity[]> = { both: ["CRITICAL", "HIGH"], critical: ["CRITICAL"], high: ["HIGH"] };

export function sevChoice(sev: Severity[]): SevChoice {
  if (sev.includes("CRITICAL") && sev.includes("HIGH")) return "both";
  return sev.includes("CRITICAL") ? "critical" : "high";
}

interface ModuleForm { enabled: boolean; sev: SevChoice; branches: string; baseline: Baseline; mode: PolicyMode }
type Form = Record<PolicyModule, ModuleForm>;

function toForm(rules: PolicyRule[]): Form {
  const form = {} as Form;
  for (const m of POLICY_MODULES) {
    const r = rules.find((x) => x.module === m);
    form[m] = r
      ? { enabled: true, sev: sevChoice(r.severities), branches: r.branches.join(", "), baseline: r.baseline, mode: r.mode }
      : { enabled: false, sev: "both", branches: "main", baseline: "differential", mode: "monitor" };
  }
  return form;
}

function splitBranches(raw: string): string[] {
  return raw.split(/[,\n]/).map((b) => b.trim()).filter(Boolean);
}

function toRules(form: Form): PolicyRule[] {
  return POLICY_MODULES.filter((m) => form[m].enabled).map((m) => ({
    module: m, severities: SEV_VALUES[form[m].sev], branches: splitBranches(form[m].branches),
    baseline: form[m].baseline, mode: GATED_MODULES.includes(m) ? form[m].mode : "monitor",
  }));
}

function branchError(raw: string): "required" | "invalid" | "tooMany" | "duplicate" | null {
  const list = splitBranches(raw);
  if (list.length === 0) return "required";
  if (list.length > 20) return "tooMany";
  if (new Set(list).size !== list.length) return "duplicate";
  return list.every(validBranch) ? null : "invalid";
}

/** Scope from the URL so a system page can link here: ?system=<id>, otherwise the organization. */
function useScope(): [{ type: "org" | "system"; key: string }, (key: string) => void] {
  const [params, setParams] = useSearchParams();
  const system = params.get("system");
  const scope = system ? { type: "system" as const, key: system } : { type: "org" as const, key: "org" };
  return [scope, (key) => setParams(key === "org" ? {} : { system: key })];
}

export function Policies() {
  const { t } = useTranslation();
  const { org } = useSession();
  const allowed = !!org && CAN.readPolicy(org.role);
  const base = org ? `/v1/orgs/${org.id}` : "";
  const [scope, setScope] = useScope();
  const scopePath = `${base}/policies/${scope.type}/${scope.key}`;
  const [policy, retry] = useApi<Policy>(allowed ? scopePath : null);
  const [systems] = useApi<SystemSummary[]>(allowed ? `${base}/systems?status=active` : null);
  const [defined, retryDefined] = useApi<Policy[]>(allowed ? `${base}/policies` : null);
  const [versions, retryVersions] = useApi<PolicyVersion[]>(allowed ? `${scopePath}/versions` : null);

  if (!org || !allowed) return <Forbidden title={t("modules.policies")} />;
  const manage = CAN.managePolicy(org.role);
  const systemList = systems.kind === "ready" ? systems.data : [];
  const reloadAll = () => { retry(); retryDefined(); retryVersions(); };

  return (
    <>
      <header className="page-header">
        <h1>{t("modules.policies")}</h1>
        <p className="page-header__intro">{t("policies.intro")}</p>
        <p className="callout callout--warn" role="note">
          <strong>{t("policies.desiredTitle")}</strong> {t("policies.desiredBody")}
        </p>
      </header>

      <section className="card toolbar">
        <div className="field field--inline">
          <label htmlFor="pol-scope">{t("policies.scope")}</label>
          <select id="pol-scope" value={scope.type === "org" ? "org" : scope.key} onChange={(e) => setScope(e.target.value)}>
            <option value="org">{t("policies.scopeOrg", { name: org.name })}</option>
            {systemList.map((s) => <option key={s.id} value={s.id}>{t("policies.scopeSystem", { name: s.name })}</option>)}
            {scope.type === "system" && !systemList.some((s) => s.id === scope.key) && (
              <option value={scope.key}>{policy.kind === "ready" ? policy.data.scope_name : scope.key}</option>
            )}
          </select>
        </div>
        <p className="muted small">{t(scope.type === "org" ? "policies.scopeOrgHint" : "policies.scopeSystemHint")}</p>
      </section>

      <LoadState load={policy} retry={retry} />
      {policy.kind === "ready" && (
        <div className="policy-layout">
          <div className="policy-main">
            {manage
              ? <PolicyEditor key={`${scopePath}:${policy.data.version}`} orgId={org.id} policy={policy.data}
                  path={scopePath} onSaved={reloadAll} />
              : <PolicyReadOnly policy={policy.data} />}
          </div>
          <aside className="policy-side">
            {scope.type === "system" && (
              <EffectivePolicyCard orgId={org.id} systemId={scope.key} key={`eff:${policy.data.version}`} />
            )}
            <section className="card" aria-labelledby="ver-h">
              <h2 id="ver-h">{t("policies.history")}</h2>
              {versions.kind === "ready" && (versions.data.length === 0
                ? <p className="muted">{t("policies.noHistory")}</p>
                : <VersionList versions={versions.data} />)}
            </section>
            <section className="card" aria-labelledby="def-h">
              <h2 id="def-h">{t("policies.defined")}</h2>
              {defined.kind === "ready" && (defined.data.length === 0 ? <p className="muted">{t("policies.noneDefined")}</p> : (
                <ul className="list">
                  {defined.data.map((p) => (
                    <li key={`${p.scope_type}:${p.scope_id ?? "org"}`}>
                      <span>
                        <span className="badge badge--outline">{t(`policies.source.${p.scope_type}`)}</span>{" "}
                        {p.scope_type === "asset" ? p.scope_name : (
                          <button type="button" className="linklike" onClick={() => setScope(p.scope_id ?? "org")}>
                            {p.scope_name}
                          </button>
                        )}
                      </span>
                      <span className="muted small">v{p.version}</span>
                    </li>
                  ))}
                </ul>
              ))}
            </section>
          </aside>
        </div>
      )}
    </>
  );
}

function PolicyEditor({ orgId, policy, path, onSaved }: {
  orgId: string; policy: Policy; path: string; onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [templates] = useApi<PolicyTemplate[]>(`/v1/orgs/${orgId}/policy-templates`);
  const [form, setForm] = useState<Form>(() => toForm(policy.rules));
  const [comment, setComment] = useState("");
  const [confirmHigh, setConfirmHigh] = useState(false);
  const [msg, setMsg] = useState<{ tone: "error" | "ok"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const highOnly = POLICY_MODULES.filter((m) => form[m].enabled && form[m].sev === "high");
  const wasEnforced = new Set(policy.rules.filter((r) => r.mode === "enforce").map((r) => r.module));
  // Turning blocking on is the step that can stop the team's merges: ask once, explicitly.
  const newlyEnforced = POLICY_MODULES.filter((m) => form[m].enabled && form[m].mode === "enforce" && !wasEnforced.has(m));
  const [confirmEnforce, setConfirmEnforce] = useState(false);
  const enforceBlocked = newlyEnforced.length > 0 && !confirmEnforce;
  const invalid = POLICY_MODULES.filter((m) => form[m].enabled && branchError(form[m].branches));
  const template = templates.kind === "ready" ? templates.data.find((x) => x.id === "recommended") : undefined;
  const patch = (m: PolicyModule, p: Partial<ModuleForm>) => setForm((f) => ({ ...f, [m]: { ...f[m], ...p } }));

  async function save(e: FormEvent) {
    e.preventDefault();
    if (invalid.length || (highOnly.length && !confirmHigh) || enforceBlocked) return;
    setBusy(true);
    try {
      await api("PUT", path, {
        base_version: policy.version, rules: toRules(form), comment: comment.trim(),
        confirm_high_only: highOnly.length > 0 && confirmHigh,
      });
      setMsg({ tone: "ok", text: t("policies.saved") });
      onSaved();
    } catch (err) {
      setMsg({ tone: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card" onSubmit={save} aria-labelledby="pol-h" noValidate>
      <div className="card__header">
        <div>
          <h2 id="pol-h">{t("policies.editTitle", { name: policy.scope_name })}</h2>
          <p className="muted small">
            {policy.version === 0 ? t("policies.noPolicyYet") : t("policies.versionMeta", {
              version: policy.version, who: policy.updated_by_email ?? "—",
            })}
          </p>
        </div>
        {template && (
          <button type="button" onClick={() => { setForm(toForm(template.rules)); setMsg({ tone: "ok", text: t("policies.templateApplied") }); }}>
            {t("policies.applyTemplate")}
          </button>
        )}
      </div>

      {POLICY_MODULES.map((m) => {
        const f = form[m];
        const err = f.enabled ? branchError(f.branches) : null;
        const id = `pol-${m}`;
        return (
          <fieldset key={m} className={`policy-module${f.enabled ? "" : " policy-module--off"}`}>
            <legend>
              <label className="checkbox">
                <input type="checkbox" checked={f.enabled} onChange={(e) => patch(m, { enabled: e.target.checked })} />
                <span>{t(`policies.module.${m}`)}</span>
              </label>
            </legend>
            {f.enabled ? (
              <div className="policy-module__body">
                <fieldset className="radio-group">
                  <legend>{t("policies.severities")}</legend>
                  {SEV_CHOICES.map((c) => (
                    <label key={c} className="radio">
                      <input type="radio" name={`${id}-sev`} value={c} checked={f.sev === c}
                        onChange={() => patch(m, { sev: c })} />
                      <span>{t(`policies.sev.${c}`)}</span>
                    </label>
                  ))}
                </fieldset>
                <div className="field">
                  <label htmlFor={`${id}-br`}>{t("policies.branches")}</label>
                  <input id={`${id}-br`} value={f.branches} maxLength={2000} onChange={(e) => patch(m, { branches: e.target.value })}
                    aria-invalid={!!err} aria-describedby={`${id}-bhint`} />
                  <small id={`${id}-bhint`} className={err ? "field__error" : "muted"}>
                    {err ? t(`policies.branchError.${err}`) : t("policies.branchesHint")}
                  </small>
                </div>
                <label className="field">
                  <span>{t("policies.baseline")}</span>
                  <select value={f.baseline} onChange={(e) => patch(m, { baseline: e.target.value as Baseline })}>
                    <option value="differential">{t("policies.baselineOpt.differential")}</option>
                    <option value="all_findings">{t("policies.baselineOpt.all_findings")}</option>
                  </select>
                </label>
                {GATED_MODULES.includes(m) ? (
                  <fieldset className="radio-group">
                    <legend>{t("policies.mode")}</legend>
                    {(["monitor", "enforce"] as const).map((mode) => (
                      <label key={mode} className="radio">
                        <input type="radio" name={`${id}-mode`} value={mode} checked={f.mode === mode}
                          onChange={() => patch(m, { mode })} />
                        <span>{t(`policies.modeOpt.${mode}`)}</span>
                      </label>
                    ))}
                  </fieldset>
                ) : (
                  <p className="field">
                    <span className="field__label">{t("policies.mode")}</span>
                    <span><span className="badge badge--info">{t("policies.monitor")}</span>{" "}
                      <span className="muted small">{t("policies.noScannerYet")}</span></span>
                  </p>
                )}
              </div>
            ) : <p className="muted small">{t("policies.moduleOff")}</p>}
          </fieldset>
        );
      })}

      {highOnly.length > 0 && (
        <div className="callout callout--warn" role="note" aria-live="polite">
          <p>{t("policies.highOnlyWarn", { modules: highOnly.map((m) => t(`policies.module.${m}`)).join(", ") })}</p>
          <label className="checkbox">
            <input type="checkbox" checked={confirmHigh} onChange={(e) => setConfirmHigh(e.target.checked)} />
            <span>{t("policies.highOnlyConfirm")}</span>
          </label>
        </div>
      )}

      {newlyEnforced.length > 0 && (
        <div className="callout callout--warn" role="note" aria-live="polite">
          <p>{t("policies.enforceWarn", { modules: newlyEnforced.map((m) => t(`policies.module.${m}`)).join(", ") })}</p>
          <label className="checkbox">
            <input type="checkbox" checked={confirmEnforce} onChange={(e) => setConfirmEnforce(e.target.checked)} />
            <span>{t("policies.enforceConfirm")}</span>
          </label>
        </div>
      )}

      <label className="field">
        <span>{t("policies.comment")}</span>
        <textarea rows={2} maxLength={2000} value={comment} onChange={(e) => setComment(e.target.value)}
          placeholder={t("policies.commentHint")} />
      </label>
      {msg && <p role={msg.tone === "error" ? "alert" : "status"} className={msg.tone === "error" ? "state state--error" : "muted"}>{msg.text}</p>}
      <div className="actions">
        <button type="submit" className="button button--primary"
          disabled={busy || invalid.length > 0 || (highOnly.length > 0 && !confirmHigh) || enforceBlocked}>
          {t("policies.save")}
        </button>
        <span className="muted small">{t("policies.saveHint")}</span>
      </div>
    </form>
  );
}

/** Effective policy in a narrow column: module, rule summary, source. */
function CompactRules({ rules, caption }: { rules: { module: PolicyModule; rule: PolicyRule | null; source: string | null }[]; caption: string }) {
  const { t } = useTranslation();
  return (
    <table className="table table--compact">
      <caption className="visually-hidden">{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{t("policies.moduleCol")}</th>
          <th scope="col">{t("policies.ruleCol")}</th>
          <th scope="col">{t("policies.sourceCol")}</th>
        </tr>
      </thead>
      <tbody>
        {rules.map(({ module, rule, source }) => (
          <tr key={module}>
            <th scope="row">{t(`policies.module.${module}`)}</th>
            {rule ? (
              <td>
                <SevBadge sev={rule.severities} />{" "}
                <span className="rule-meta"><code>{rule.branches.join(", ")}</code> · {t(`policies.baselineShort.${rule.baseline}`)}</span>{" "}
                <ModeBadge mode={rule.mode} />
              </td>
            ) : <td className="muted">{t("policies.noRule")}</td>}
            <td>{source ? t(`policies.source.${source}`) : "—"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ModeBadge({ mode }: { mode: PolicyMode }) {
  const { t } = useTranslation();
  return <span className={`badge ${mode === "enforce" ? "badge--danger" : "badge--outline"}`}>{t(`policies.modeShort.${mode}`)}</span>;
}

function SevBadge({ sev }: { sev: Severity[] }) {
  const { t } = useTranslation();
  const c = sevChoice(sev);
  return <span className={`badge ${c === "high" ? "badge--warn" : "badge--danger"}`}>{t(`policies.sev.${c}`)}</span>;
}

function PolicyReadOnly({ policy }: { policy: Policy }) {
  const { t } = useTranslation();
  const rows = POLICY_MODULES.map((m) => {
    const rule = policy.rules.find((r) => r.module === m) ?? null;
    return { module: m, rule, source: rule ? policy.scope_type : null };
  });
  return (
    <section className="card" aria-labelledby="pol-h">
      <h2 id="pol-h">{t("policies.editTitle", { name: policy.scope_name })}</h2>
      <p className="muted small">
        {policy.version === 0 ? t("policies.noPolicyYet") : t("policies.versionMeta", {
          version: policy.version, who: policy.updated_by_email ?? "—",
        })}
      </p>
      <CompactRules rules={rows} caption={t("policies.editTitle", { name: policy.scope_name })} />
      <p className="muted small">{t("policies.readOnly")}</p>
    </section>
  );
}

function VersionList({ versions }: { versions: PolicyVersion[] }) {
  const { t, i18n } = useTranslation();
  return (
    <ol className="versions">
      {versions.map((v) => (
        <li key={v.version}>
          <details>
            <summary>
              <strong>v{v.version}</strong> · <time dateTime={v.created_at}>{new Date(v.created_at).toLocaleString(i18n.language)}</time>
              <span className="muted"> · {v.created_by_email ?? "—"}</span>
            </summary>
            {v.comment && <p className="small">{v.comment}</p>}
            {v.rules.length === 0 ? <p className="muted small">{t("policies.emptyVersion")}</p> : (
              <ul className="small versions__rules">
                {v.rules.map((r) => (
                  <li key={r.module}>
                    {t(`policies.module.${r.module}`)}: {t(`policies.sev.${sevChoice(r.severities)}`)} · <code>{r.branches.join(", ")}</code> · {t(`policies.modeOpt.${r.mode}`)}
                  </li>
                ))}
              </ul>
            )}
          </details>
        </li>
      ))}
    </ol>
  );
}

/** Effective desired policy for a system: per module, the most specific scope wins. */
export function EffectivePolicyCard({ orgId, systemId, withLink = false }: { orgId: string; systemId: string; withLink?: boolean }) {
  const { t } = useTranslation();
  const [load, retry] = useApi<EffectivePolicy>(`/v1/orgs/${orgId}/policies/effective?system_id=${encodeURIComponent(systemId)}`);
  const ctx = load.kind === "ready" ? load.data.contexts[0] : undefined;
  const none = useMemo(() => !!ctx && ctx.modules.every((m) => m.rule === null), [ctx]);
  return (
    <section className="card" aria-labelledby="eff-h">
      <h2 id="eff-h">{t("policies.effective")}</h2>
      <p className="muted small">{t("policies.effectiveHint")}</p>
      <LoadState load={load} retry={retry} />
      {ctx && (none ? <p className="muted">{t("policies.effectiveNone")}</p>
        : <CompactRules rules={ctx.modules} caption={t("policies.effective")} />)}
      {withLink && <p className="small"><Link to={`/policies?system=${encodeURIComponent(systemId)}`}>{t("policies.open")}</Link></p>}
    </section>
  );
}
