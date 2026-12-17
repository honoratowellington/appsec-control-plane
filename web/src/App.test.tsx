import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Me, Org, RoleName } from "./api";
import { App } from "./App";
import i18n from "./i18n";
import { Overview } from "./pages/Overview";
import { StaticSession } from "./session";

type SessionState = Parameters<typeof StaticSession>[0]["value"]["state"];

function me(role: RoleName | null): Me {
  const organizations: Org[] = role
    ? [{ id: "00000000-0000-4000-8000-000000000001", name: "Synthetic Org", locale: "pt-BR", mfa_required: true, role }]
    : [];
  return { id: "u1", email: "dev@example.com", email_verified: true, display_name: "", mfa: true, organizations };
}

beforeEach(async () => {
  await i18n.changeLanguage("pt-BR");
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function at(path: string, role: RoleName | null = "org_admin", state?: SessionState) {
  const st: SessionState = state ?? { kind: "ready", me: me(role) };
  const org = st.kind === "ready" ? st.me.organizations[0] ?? null : null;
  const value = { state: st, org, selectOrg: () => {}, reload: async () => {}, logout: async () => {} };
  return render(
    <StaticSession value={value}>
      <MemoryRouter initialEntries={[path]}><App /></MemoryRouter>
    </StaticSession>,
  );
}

function mockFetch(routes: Record<string, unknown>) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(routes).find((k) => url.startsWith(k));
    return key ? new Response(JSON.stringify(routes[key]), { status: 200 }) : new Response("{}", { status: 404 });
  }));
}

const okMeta = (async () =>
  new Response(JSON.stringify({
    version: "0.3.0.dev0", merge_authorization: "disabled",
    capabilities: [{ id: "scm.github", state: "not_available", note: "planned" }],
  }), { status: 200 })) as typeof fetch;

describe("routing", () => {
  it("opens a module directly by URL (UX-03)", () => {
    at("/approvals");
    expect(screen.getByRole("heading", { level: 1, name: "Aprovações" })).toBeTruthy();
    expect(screen.getByText("Planejado para a versão 0.5")).toBeTruthy();
  });

  it("labels not-yet-available modules as planned, without fake data", () => {
    at("/maturity");
    expect(screen.getByText("Planejado para a versão 0.7")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("shows not found for unknown routes", () => {
    at("/nope");
    expect(screen.getByRole("heading", { name: "Página não encontrada" })).toBeTruthy();
  });
});

describe("i18n", () => {
  it("switches navigation to en-US (DOC-02)", async () => {
    at("/systems");
    fireEvent.change(screen.getAllByLabelText("Idioma")[0], { target: { value: "en-US" } });
    await waitFor(() => expect(screen.getByRole("heading", { level: 1, name: "Systems" })).toBeTruthy());
    expect(document.documentElement.lang).toBe("en-US");
  });
});

describe("module search", () => {
  it("filters navigation and reports empty result", () => {
    at("/systems");
    const search = screen.getByLabelText("Buscar módulo");
    fireEvent.change(search, { target: { value: "audit" } });
    expect(screen.getByRole("link", { name: "Evidências e auditoria" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Sistemas" })).toBeNull();
    fireEvent.change(search, { target: { value: "zzzz" } });
    expect(screen.getByText("Nenhum módulo encontrado").getAttribute("role")).toBe("status");
  });
});

describe("overview states (UX-05)", () => {
  it("renders capability state and disabled merge authorization", async () => {
    render(<Overview fetcher={okMeta} />);
    expect(screen.getByRole("status").textContent).toBe("Carregando…");
    await waitFor(() => expect(screen.getByText("Desabilitada: nenhuma evidência confiável disponível")).toBeTruthy());
    expect(screen.getByText("Indisponível")).toBeTruthy();
    // Friendly, translated capability name and note; the technical id stays visible.
    expect(screen.getByText("Integração com GitHub")).toBeTruthy();
    expect(screen.getByText("GitHub App previsto para a v0.4.")).toBeTruthy();
    expect(screen.getByText("scm.github")).toBeTruthy();
  });

  it("renders an error state with retry", async () => {
    const failing = (async () => new Response("", { status: 503 })) as typeof fetch;
    render(<Overview fetcher={failing} />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    expect(screen.getByRole("button", { name: "Tentar novamente" })).toBeTruthy();
  });
});

describe("session gate (IAM-01, UX-01)", () => {
  it("shows sign-in for anonymous visitors, with a login link carrying the path", () => {
    at("/policies", null, { kind: "anonymous" });
    const link = screen.getByRole("link", { name: "Entrar" });
    expect(link.getAttribute("href")).toMatch(/^\/api\/auth\/login\?next=/);
  });

  it("offers the company login (SSO) by e-mail", () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, search: "?login_error=sso_domain", pathname: "/", assign });
    at("/", null, { kind: "anonymous" });
    expect(screen.getByRole("alert").textContent).toMatch(/login da empresa não pode ser usado/);
    fireEvent.click(screen.getByRole("button", { name: "Entrar com o login da empresa (SSO)" }));
    fireEvent.change(screen.getByLabelText("E-mail corporativo"), { target: { value: "ana@acme.com.br" } });
    fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
    expect(assign).toHaveBeenCalledWith("/api/auth/login?sso=ana%40acme.com.br&next=%2F");
  });

  it("labels a demonstration organization on every page", () => {
    const m = me("org_admin");
    m.organizations[0].demo = true;
    at("/systems", "org_admin", { kind: "ready", me: m });
    expect(screen.getByRole("note").textContent).toMatch(/Ambiente de demonstração/);
  });

  it("sends users without an organization to onboarding", () => {
    at("/findings", null);
    expect(screen.getByRole("heading", { level: 1, name: "Vamos configurar sua organização" })).toBeTruthy();
    expect(screen.getByLabelText("Nome da organização")).toBeTruthy();
  });

  it("shows active organization and role in the top bar", () => {
    at("/", "appsec");
    expect(screen.getByRole("combobox", { name: "Organização ativa" })).toBeTruthy();
    expect(screen.getAllByText("AppSec").length).toBeGreaterThan(0);
  });
});

describe("administration (IAM-02)", () => {
  it("tells a developer the role does not allow member management", () => {
    at("/admin", "developer");
    expect(screen.getByRole("alert").textContent).toBe("Seu papel não permite esta ação.");
  });

  it("lists members with role controls for an admin", async () => {
    mockFetch({
      "/api/v1/orgs/00000000-0000-4000-8000-000000000001/members": [
        { user_id: "u1", email: "dev@example.com", display_name: "", role: "org_admin", status: "active", version: 1 },
      ],
      "/api/v1/orgs/00000000-0000-4000-8000-000000000001/invitations": [],
    });
    at("/admin", "org_admin");
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Papel de dev@example.com" })).toBeTruthy());
    expect(screen.getByRole("button", { name: "Convidar" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Baixar dados (JSON)" })).toBeTruthy();
  });

  it("shows read-only roles to an auditor, without invitations", async () => {
    mockFetch({
      "/api/v1/orgs/00000000-0000-4000-8000-000000000001/members": [
        { user_id: "u2", email: "a@example.com", display_name: "", role: "org_admin", status: "active", version: 1 },
      ],
    });
    at("/admin", "auditor");
    await waitFor(() => expect(screen.getByText("a@example.com")).toBeTruthy());
    expect(screen.queryByRole("combobox", { name: /Papel de/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Convidar" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Baixar dados (JSON)" })).toBeNull();
  });
});

describe("api client", () => {
  it("sends the CSRF token on mutations and maps error codes", async () => {
    document.cookie = "acp_csrf=tok123";
    const f = vi.fn(async () => new Response(JSON.stringify({ detail: { code: "last_admin" } }), { status: 409 }));
    vi.stubGlobal("fetch", f);
    const { api, ApiError } = await import("./api");
    await expect(api("DELETE", "/v1/x")).rejects.toEqual(new ApiError(409, "last_admin"));
    const init = (f.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("tok123");
    expect(init.credentials).toBe("same-origin");
  });
});

describe("systems and inventory (AST, IAM-03)", () => {
  const O = "/api/v1/orgs/00000000-0000-4000-8000-000000000001";
  const summary = { systems_active: 0, systems_decommissioned: 0, systems_unclassified: 0, assets_unique: 0, assets_unlinked: 0, assets_shared: 0 };

  it("explains an empty scope to developers and hides management", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: summary });
    at("/systems", "developer");
    await waitFor(() => expect(screen.getByText(/Nenhum sistema atribuído a você/)).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Novo sistema" })).toBeNull();
    expect(screen.getByRole("note").textContent).toBe("Você vê apenas os sistemas atribuídos a você e os ativos vinculados a eles.");
  });

  it("opens systems filtered to unclassified when linked from the overview", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: summary });
    at("/systems?unclassified=1", "appsec");
    await waitFor(() => expect(screen.getByText("Nenhum resultado para estes filtros")).toBeTruthy());
    expect((screen.getByLabelText("Somente sem classificação") as HTMLInputElement).checked).toBe(true);
    const calls = (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0]);
    expect(calls.some((u) => u.includes("/systems?") && u.includes("unclassified=true"))).toBe(true);
  });

  it("offers labelled example data only to admins of an empty organization", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: summary });
    at("/systems", "org_admin");
    expect(await screen.findByRole("button", { name: "Carregar dados de exemplo" })).toBeTruthy();
    cleanup();
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: summary });
    at("/systems", "appsec");
    await waitFor(() => expect(screen.getByText("Nenhum sistema cadastrado.")).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Carregar dados de exemplo" })).toBeNull();
  });

  it("opens the create form directly from a search quick action", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: summary });
    at("/systems?new=1", "appsec");
    expect(screen.getByLabelText("Criticidade de negócio")).toBeTruthy();
  });

  it("lets AppSec create systems and shows unique asset counts", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: { ...summary, assets_unique: 3, assets_shared: 1 } });
    at("/systems", "appsec");
    await waitFor(() => expect(screen.getByText("Ativos únicos")).toBeTruthy());
    // Empty list explains what a system is and offers the first step.
    await waitFor(() => expect(screen.getByText("Nenhum sistema cadastrado.")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Cadastrar o primeiro sistema" }));
    expect(screen.getByLabelText("Criticidade de negócio")).toBeTruthy();
    // With a filter, the empty state offers to clear it instead.
    fireEvent.change(screen.getByLabelText("Buscar", { selector: "input" }), { target: { value: "zzz" } });
    await waitFor(() => expect(screen.getByText("Nenhum resultado para estes filtros")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Limpar filtros" }));
    expect((screen.getByLabelText("Buscar", { selector: "input" }) as HTMLInputElement).value).toBe("");
  });

  it("denies inventory to billing", () => {
    at("/inventory", "billing");
    expect(screen.getByRole("alert").textContent).toBe("Seu papel não permite esta ação.");
  });

  it("marks every asset as not monitored and flags unlinked ones", async () => {
    mockFetch({
      [`${O}/assets`]: [{
        id: "a1", kind: "repository", provider: "manual", external_id: "github:acme/api", name: "api",
        parent_id: null, path: null, coverage: "not_monitored", status: "active", retired_at: null,
        retire_reason: null, version: 1, systems: [],
      }],
    });
    at("/inventory", "auditor");
    await waitFor(() => expect(screen.getByText("github:acme/api")).toBeTruthy());
    expect(screen.getByText("Não monitorado")).toBeTruthy();
    expect(screen.getByText("Sem sistema")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retirar" })).toBeNull();
  });

  it("opens with the unlinked filter when linked from the overview", async () => {
    mockFetch({ [`${O}/assets`]: [] });
    at("/inventory?unlinked=1", "auditor");
    await waitFor(() => expect(screen.getByText("Nenhum resultado para estes filtros")).toBeTruthy());
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(true);
  });
});

describe("policy center (POL, ADR-0013)", () => {
  const O = "/api/v1/orgs/00000000-0000-4000-8000-000000000001";
  const rule = (module: string, severities: string[], source?: string) => ({
    module, rule: { module, severities, branches: ["main"], baseline: "differential", mode: "monitor" }, source,
  });
  const orgPolicy = {
    scope_type: "org", scope_id: null, scope_name: "Synthetic Org", version: 2,
    rules: [{ module: "sast", severities: ["CRITICAL", "HIGH"], branches: ["main", "develop"], baseline: "differential", mode: "monitor" }],
    comment: "", updated_at: "2026-12-01T10:00:00Z", updated_by_email: "admin@example.com", state: "desired_only",
  };
  const template = [{ id: "recommended", rules: ["sast", "sca", "secrets", "iac"].map((m) => rule(m, ["CRITICAL", "HIGH"]).rule) }];

  /** Exact path + method routing; records request bodies. */
  function routes(table: Record<string, unknown>) {
    const calls: { method: string; path: string; body: unknown }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, path: url, body: init?.body ? JSON.parse(init.body as string) : undefined });
      const hit = table[`${method} ${url}`];
      if (hit instanceof Response) return hit;
      return hit === undefined ? new Response("{}", { status: 404 }) : new Response(JSON.stringify(hit), { status: 200 });
    }));
    return calls;
  }
  const base = {
    [`GET ${O}/policies/org/org`]: orgPolicy,
    [`GET ${O}/policies/org/org/versions`]: [{ version: 2, rules: orgPolicy.rules, comment: "primeira", created_by_email: "admin@example.com", created_at: "2026-12-01T10:00:00Z" }],
    [`GET ${O}/policies`]: [orgPolicy],
    [`GET ${O}/systems?status=active`]: [],
    [`GET ${O}/policy-templates`]: template,
  };

  it("keeps monitor as the default and offers blocking only where a scanner reports", async () => {
    routes(base);
    at("/policies", "appsec");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Política de Synthetic Org" })).toBeTruthy());
    expect(screen.getByText(/Monitor é o padrão/)).toBeTruthy();
    const sast = screen.getByRole("group", { name: "SAST (código)" });
    expect((within(sast).getByRole("radio", { name: "Monitor: só aponta" }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByLabelText("Contêineres"));
    const container = screen.getByRole("group", { name: "Contêineres" });
    expect(within(container).queryByRole("radio", { name: "Bloquear o merge" })).toBeNull();
  });

  it("asks for confirmation before turning blocking on and sends the mode", async () => {
    const calls = routes({ ...base, [`PUT ${O}/policies/org/org`]: { ...orgPolicy, version: 3 } });
    at("/policies", "org_admin");
    const sast = await screen.findByRole("group", { name: "SAST (código)" });
    fireEvent.click(within(sast).getByRole("radio", { name: "Bloquear o merge" }));
    expect(screen.getByText(/vão falhar no check da CI/)).toBeTruthy();
    const save = screen.getByRole("button", { name: "Salvar nova versão" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Entendi. O check da CI vai falhar nesses casos."));
    fireEvent.click(save);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.method === "PUT")! as { body: { rules: { mode: string }[] } };
    expect(put.body.rules[0].mode).toBe("enforce");
  });

  it("requires explicit confirmation for High only and sends it", async () => {
    const calls = routes({ ...base, [`PUT ${O}/policies/org/org`]: { ...orgPolicy, version: 3 } });
    at("/policies", "org_admin");
    const sast = await screen.findByRole("group", { name: "SAST (código)" });
    expect((within(sast).getByRole("radio", { name: "Critical e High" }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(within(sast).getByRole("radio", { name: "Somente High" }));
    expect(screen.getByText(/não inclui Critical/)).toBeTruthy();
    const save = screen.getByRole("button", { name: "Salvar nova versão" }) as HTMLButtonElement;
    expect(save.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Entendo que Critical fica de fora e quero salvar assim."));
    expect(save.disabled).toBe(false);
    fireEvent.click(save);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.body).toEqual({
      base_version: 2, comment: "", confirm_high_only: true,
      rules: [{ module: "sast", severities: ["HIGH"], branches: ["main", "develop"], baseline: "differential", mode: "monitor" }],
    });
  });

  it("validates branch patterns before saving", async () => {
    routes(base);
    at("/policies", "org_admin");
    const sast = await screen.findByRole("group", { name: "SAST (código)" });
    fireEvent.change(within(sast).getByLabelText("Branches"), { target: { value: "../etc, main" } });
    expect(within(sast).getByText(/sem barra no início/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Salvar nova versão" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("loads the recommended template without saving it", async () => {
    const calls = routes(base);
    at("/policies", "appsec");
    fireEvent.click(await screen.findByRole("button", { name: "Aplicar template recomendado" }));
    const iac = screen.getByRole("group", { name: "IaC" });
    expect((within(iac).getByRole("checkbox", { name: "IaC" }) as HTMLInputElement).checked).toBe(true);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("shows a read-only policy to developers", async () => {
    routes(base);
    at("/policies", "developer");
    await waitFor(() => expect(screen.getByText(/Somente leitura/)).toBeTruthy());
    expect(screen.getByRole("row", { name: /SAST \(código\) Critical e High/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Salvar nova versão" })).toBeNull();
  });

  it("denies the policy center to billing", () => {
    at("/policies", "billing");
    expect(screen.getByRole("alert").textContent).toBe("Seu papel não permite esta ação.");
  });

  it("shows effective policy with its source on the system page", async () => {
    routes({
      [`GET ${O}/systems/s1`]: {
        id: "s1", name: "billing-api", description: "", criticality: "high", data_classification: "internal",
        business_owner_id: null, technical_owner_id: null, business_owner_email: null, technical_owner_email: null,
        status: "active", decommissioned_at: null, decommission_reason: null, version: 1, asset_count: 0,
        assets: [], assignees: [],
      },
      [`GET ${O}/systems/s1/owners/history`]: [],
      [`GET ${O}/policies/effective?system_id=s1`]: {
        target_type: "system", target_id: "s1", state: "desired_only",
        contexts: [{ system_id: "s1", system_name: "billing-api", modules: [
          rule("sast", ["CRITICAL", "HIGH"], "org"), rule("sca", ["CRITICAL"], "system"),
          { module: "secrets", rule: null, source: null }, { module: "iac", rule: null, source: null },
          { module: "container", rule: null, source: null },
        ] }],
      },
    });
    at("/systems/s1", "auditor");
    const card = (await screen.findByRole("heading", { name: "Política efetiva (desejada)" })).closest("section")!;
    await waitFor(() => expect(within(card).getByRole("row", { name: /SCA \(dependências\) Somente Critical main .* Sistema/ })).toBeTruthy());
    expect(within(card).getAllByText("Sem política desejada")).toHaveLength(3);
    expect(within(card).getByRole("link", { name: "Abrir na Central de políticas" }).getAttribute("href")).toBe("/policies?system=s1");
  });
});

describe("M4: dialogs, global search, help, getting started", () => {
  const O = "/api/v1/orgs/00000000-0000-4000-8000-000000000001";
  function routes(table: Record<string, unknown>) {
    const calls: { method: string; path: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, path: url });
      const hit = table[`${method} ${url}`];
      if (hit === undefined) return new Response("{}", { status: 404 });
      return hit === null ? new Response(null, { status: 204 }) : new Response(JSON.stringify(hit), { status: 200 });
    }));
    return calls;
  }
  const members = [
    { user_id: "u1", email: "dev@example.com", display_name: "", role: "org_admin", status: "active", version: 1 },
    { user_id: "u9", email: "ana@example.com", display_name: "", role: "developer", status: "active", version: 1 },
  ];

  it("asks for confirmation in an accessible dialog before removing a member", async () => {
    const calls = routes({ [`GET ${O}/members`]: members, [`GET ${O}/invitations`]: [], [`DELETE ${O}/members/u9`]: null });
    at("/admin", "org_admin");
    const row = (await screen.findByText("ana@example.com")).closest("tr")!;
    fireEvent.click(within(row).getByRole("button", { name: "Remover" }));
    const dlg = screen.getByRole("dialog", { name: "Remover membro?" });
    expect(within(dlg).getByText(/ana@example.com/)).toBeTruthy();
    expect(document.activeElement?.textContent).toBe("Cancelar"); // safe default for a destructive action
    fireEvent.click(within(dlg).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    fireEvent.click(within(row).getByRole("button", { name: "Remover" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remover" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path.endsWith("/members/u9"))).toBe(true));
  });

  it("requires a 10-character reason to retire an asset", async () => {
    routes({ [`GET ${O}/assets?status=active`]: [{
      id: "a1", kind: "repository", provider: "manual", external_id: "github:acme/api", name: "api",
      parent_id: null, path: null, coverage: "not_monitored", status: "active", retired_at: null,
      retire_reason: null, version: 1, systems: [],
    }] });
    at("/inventory", "appsec");
    fireEvent.click(await screen.findByRole("button", { name: "Retirar" }));
    const dlg = screen.getByRole("dialog", { name: "Retirar api?" });
    const confirm = within(dlg).getByRole("button", { name: "Retirar" }) as HTMLButtonElement;
    expect(confirm.disabled).toBe(true);
    fireEvent.change(within(dlg).getByLabelText("Motivo da retirada"), { target: { value: "curto" } });
    expect(confirm.disabled).toBe(true);
    fireEvent.change(within(dlg).getByLabelText("Motivo da retirada"), { target: { value: "Repositório arquivado em dezembro" } });
    expect(confirm.disabled).toBe(false);
  });

  it("opens global search with Ctrl+K and shows scoped systems from the API", async () => {
    const calls = routes({
      [`GET ${O}/systems?status=active`]: [], [`GET ${O}/inventory/summary`]: {
        systems_active: 0, systems_decommissioned: 0, systems_unclassified: 0, assets_unique: 0, assets_unlinked: 0, assets_shared: 0,
      },
      [`GET ${O}/search?q=chec`]: {
        query: "chec", assets: [],
        systems: [{ type: "system", id: "s1", name: "Checkout", detail: "high", status: "active" }],
      },
    });
    at("/systems", "developer");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = screen.getByRole("combobox", { name: "Busca global" });
    expect(document.activeElement).toBe(box);
    fireEvent.change(box, { target: { value: "chec" } });
    const option = await screen.findByRole("option", { name: /Checkout/ });
    expect(option.textContent).toContain("Alta");
    expect(calls.filter((c) => c.path.includes("/search")).length).toBe(1); // debounced
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("offers quick actions only to roles that can manage inventory", () => {
    routes({});
    at("/help", "appsec");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.change(screen.getByRole("combobox", { name: "Busca global" }), { target: { value: "novo" } });
    expect(screen.getByRole("option", { name: "Novo sistema" })).toBeTruthy();
    cleanup();
    routes({});
    at("/help", "auditor");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    fireEvent.change(screen.getByRole("combobox", { name: "Busca global" }), { target: { value: "novo" } });
    expect(screen.queryByRole("option", { name: "Novo sistema" })).toBeNull();
  });

  it("searches only pages for billing, without calling the API", async () => {
    const calls = routes({});
    at("/help", "billing");
    fireEvent.click(screen.getByRole("button", { name: /Buscar/ }));
    fireEvent.change(screen.getByRole("combobox", { name: "Busca global" }), { target: { value: "ajuda" } });
    expect(screen.getByRole("option", { name: "Central de ajuda" })).toBeTruthy();
    await new Promise((r) => setTimeout(r, 300));
    expect(calls.some((c) => c.path.includes("/search"))).toBe(false);
  });

  it("offers role guides, searchable articles and an article view (DOC-01..04)", async () => {
    routes({ "GET /api/v1/meta": { version: "0.3.0.dev0" } });
    at("/help", "developer");
    expect(screen.getByRole("heading", { name: "Para o seu papel (Desenvolvedor)" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Guia do desenvolvedor" }).length).toBeGreaterThan(0);
    fireEvent.change(screen.getByLabelText("Buscar na ajuda"), { target: { value: "segundo fator" } });
    expect(screen.getByRole("link", { name: "Segurança da conta e da organização" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Guia do auditor" })).toBeNull();
    fireEvent.change(screen.getByLabelText("Buscar na ajuda"), { target: { value: "zzzz" } });
    expect(screen.getByText(/Nenhum artigo encontrado/)).toBeTruthy();
    cleanup();
    at("/help/limits", "developer");
    expect(screen.getByRole("heading", { level: 1, name: "Versão, limites e o que ainda não existe" })).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Versão da API: 0.3.0.dev0", { exact: false })).toBeTruthy());
  });

  it("shows unknown help articles as not found", () => {
    at("/help/nope", "developer");
    expect(screen.getByRole("heading", { name: "Página não encontrada" })).toBeTruthy();
  });

  it("guides onboarding from real data only", async () => {
    routes({
      "GET /api/v1/meta": { version: "0.3.0.dev0", merge_authorization: "disabled", capabilities: [] },
      [`GET ${O}/members`]: members,
      [`GET ${O}/inventory/summary`]: { systems_active: 2, systems_decommissioned: 0, systems_unclassified: 1, assets_unique: 3, assets_unlinked: 0, assets_shared: 0 },
      [`GET ${O}/policies`]: [],
    });
    at("/", "appsec");
    await waitFor(() => expect(screen.getByText("4 de 7 concluídos")).toBeTruthy());
    const card = screen.getByRole("heading", { name: "Primeiros passos" }).closest("section")!;
    const policy = within(card).getByRole("link", { name: "Definir a política da organização" }).closest("li")!;
    expect(within(policy).getByText("Pendente")).toBeTruthy();
    expect(within(card).getByText("v0.4")).toBeTruthy();
    // The first pending step is offered as the main action.
    const next = within(card).getByText("Próximo passo").parentElement!;
    expect(within(next).getByRole("link").getAttribute("href")).toBe(
      within(card).getAllByRole("link").find((a) => a.closest("li.gs-step--next"))!.getAttribute("href"));
    const kpis = screen.getByRole("region", { name: "Resumo do inventário" });
    expect(within(kpis).getByRole("link", { name: /Sistemas sem classificação/ }).getAttribute("href")).toBe("/systems?unclassified=1");
    expect(within(kpis).getByRole("link", { name: /3\s*Ativos únicos/ }).getAttribute("href")).toBe("/inventory");
    cleanup();
    routes({ "GET /api/v1/meta": { version: "x", merge_authorization: "disabled", capabilities: [] } });
    at("/", "developer");
    expect(screen.queryByRole("heading", { name: "Primeiros passos" })).toBeNull();
    cleanup();
    routes({ "GET /api/v1/meta": { version: "x", merge_authorization: "disabled", capabilities: [] } });
    at("/", "billing");
    expect(screen.queryByRole("region", { name: "Resumo do inventário" })).toBeNull();
  });
});

describe("M5: Owner console and consultant access", () => {
  const ORG = "00000000-0000-4000-8000-000000000001";
  const O = `/api/v1/orgs/${ORG}`;
  function routes(table: Record<string, unknown>) {
    const calls: { method: string; path: string; body?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, path: url, body: init?.body as string | undefined });
      const hit = table[`${method} ${url}`];
      if (hit === undefined) return new Response("{}", { status: 404 });
      return hit === null ? new Response(null, { status: 204 }) : new Response(JSON.stringify(hit), { status: 200 });
    }));
    return calls;
  }
  function staff(roles: ("platform_owner" | "consultant")[], orgs: Org[] = []): SessionState {
    return { kind: "ready", me: { ...me(null), email: "ops@example.com", organizations: orgs, platform_roles: roles } };
  }
  const overview = {
    api_version: "0.3.0.dev0", schema_version: "0005", database: "ok", customers: 2,
    customers_by_contract: { trial: 1, none: 1 }, members_active: 5, systems_active: 3, assets_active: 7,
    active_consultant_grants: 1, active_customers_7d: 1, revenue: "not_available", costs: "not_available",
  };

  it("hides the Owner console from everyone without the platform role", () => {
    at("/owner", "org_admin");
    expect(screen.getByRole("heading", { name: "Página não encontrada" })).toBeTruthy();
  });

  it("sends an Owner without memberships to a separate console with no tenant navigation", async () => {
    routes({ "GET /api/v1/platform/overview": overview });
    at("/", null, staff(["platform_owner"]));
    expect(await screen.findByRole("heading", { level: 1, name: "Visão geral" })).toBeTruthy();
    expect(screen.getByText("Separado dos dados técnicos dos clientes")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Sistemas" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Central de políticas" })).toBeNull();
    await waitFor(() => expect(screen.getByText("Clientes por contrato")).toBeTruthy());
    const fin = screen.getByRole("heading", { name: "Receita e custos" }).closest("section")!;
    expect(within(fin).getByText("Indisponível")).toBeTruthy();
    expect(within(fin).queryByText(/R\$|\$\s?\d/)).toBeNull();
  });

  it("saves a contract with optimistic versioning and says it does not gate access", async () => {
    const customer = {
      org_id: "c1", name: "Synthetic Customer", created_at: "2026-12-01T00:00:00Z", mfa_required: true,
      members_active: 2, systems_active: 1, assets_active: 4, last_activity_at: null, active_consultant_grants: 0,
      contract: { status: "trial", plan: "pilot", starts_on: "2026-12-01", ends_on: null, notes: "", version: 3, updated_at: null },
      code_repositories_active: 1, findings_open: 7, max_code_repositories: 1, entitlement_version: 0,
    };
    const calls = routes({
      "GET /api/v1/platform/customers/c1": customer,
      "PUT /api/v1/platform/customers/c1/contract": customer.contract,
    });
    at("/owner/customers/c1", null, staff(["platform_owner"]));
    expect(await screen.findByRole("heading", { level: 1, name: "Synthetic Customer" })).toBeTruthy();
    expect(screen.getByText(/não liga nem desliga acesso/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Situação"), { target: { value: "active" } });
    const contract = screen.getByRole("heading", { name: "Contrato" }).closest("form")!;
    fireEvent.click(within(contract).getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const body = JSON.parse(calls.find((c) => c.method === "PUT")!.body!);
    expect(body).toMatchObject({ base_version: 3, status: "active", plan: "pilot", ends_on: null });
  });

  it("sets the code repository limit per customer", async () => {
    const customer = {
      org_id: "c1", name: "Synthetic Customer", created_at: "2026-12-01T00:00:00Z", mfa_required: true,
      members_active: 2, systems_active: 1, assets_active: 4, last_activity_at: null, active_consultant_grants: 0,
      contract: null, code_repositories_active: 1, findings_open: 7, max_code_repositories: 1, entitlement_version: 0,
    };
    const calls = routes({
      "GET /api/v1/platform/customers/c1": customer,
      "PUT /api/v1/platform/customers/c1/entitlements": customer,
    });
    at("/owner/customers/c1", null, staff(["platform_owner"]));
    expect(await screen.findByText("1 de 1 em uso · 7 vulnerabilidades abertas")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Repositórios com análise de código/), { target: { value: "3" } });
    const form = screen.getByRole("heading", { name: "Limites do plano" }).closest("form")!;
    fireEvent.click(within(form).getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("/entitlements"))).toBe(true));
    expect(JSON.parse(calls.find((c) => c.path.endsWith("/entitlements"))!.body!)).toEqual({
      base_version: 0, max_code_repositories: 3,
    });
  });

  it("lets the Owner remove consultants but never other Owners from the UI", async () => {
    routes({ "GET /api/v1/platform/staff": [
      { user_id: "o1", email: "ops@example.com", role: "platform_owner", granted_by: "cli", granted_at: "2026-12-01T00:00:00Z" },
      { user_id: "c9", email: "consult@example.com", role: "consultant", granted_by: "ops@example.com", granted_at: "2026-12-02T00:00:00Z" },
    ] });
    at("/owner/staff", null, staff(["platform_owner"]));
    const owner = (await screen.findByText("ops@example.com", { selector: "strong" })).closest("li")!;
    expect(within(owner).queryByRole("button")).toBeNull();
    expect(within(owner).getByText("Somente pela linha de comando")).toBeTruthy();
    const c = screen.getByText("consult@example.com").closest("li")!;
    expect(within(c).getByRole("button", { name: "Remover" })).toBeTruthy();
  });

  it("lists a consultant's customers in their own workspace", async () => {
    routes({ "GET /api/v1/consultant/customers": [
      { org_id: ORG, name: "Synthetic Org", role: "auditor", expires_at: "2027-01-10T00:00:00Z", granted_at: "2026-12-10T00:00:00Z" },
    ] });
    at("/", null, staff(["consultant"]));
    expect(await screen.findByRole("heading", { level: 1, name: "Meus clientes" })).toBeTruthy();
    expect(await screen.findByRole("button", { name: "Abrir Synthetic Org" })).toBeTruthy();
  });

  it("shows a consultant banner with role and deadline inside a customer", async () => {
    routes({ "GET /api/v1/meta": { version: "x", merge_authorization: "disabled", capabilities: [] } });
    const org: Org = {
      id: ORG, name: "Synthetic Org", locale: "pt-BR", mfa_required: true, role: "auditor",
      access: "consultant", access_expires_at: "2027-01-10T00:00:00Z",
    };
    at("/", null, staff(["consultant"], [org]));
    const note = screen.getByRole("note");
    expect(note.textContent).toMatch(/Synthetic Org como consultor \(Auditor\)/);
    expect(screen.getByRole("link", { name: "Meus clientes" })).toBeTruthy();
  });

  it("lets an admin grant time-boxed consultant access with a reason", async () => {
    const calls = routes({
      [`GET ${O}/members`]: [], [`GET ${O}/invitations`]: [], [`GET ${O}/consultant-grants`]: [],
      [`POST ${O}/consultant-grants`]: {},
    });
    at("/admin", "org_admin");
    const form = await screen.findByRole("form", { name: "Conceder acesso a consultor" });
    const days = within(form).getByLabelText("Prazo em dias (1 a 90)") as HTMLInputElement;
    expect(days.max).toBe("90");
    fireEvent.change(within(form).getByLabelText("E-mail do consultor"), { target: { value: "consult@example.com" } });
    fireEvent.change(within(form).getByLabelText("Motivo (mínimo 10 caracteres)"), { target: { value: "Revisão trimestral de políticas" } });
    fireEvent.submit(form);
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "POST")!.body!)).toEqual({
      email: "consult@example.com", role: "auditor", days: 30, reason: "Revisão trimestral de políticas",
    });
    expect(await screen.findByText("Acesso concedido a consult@example.com por 30 dias.")).toBeTruthy();
  });

  it("never offers the grant form to a consultant or to an auditor", async () => {
    routes({ [`GET ${O}/members`]: [], [`GET ${O}/consultant-grants`]: [] });
    at("/admin", "auditor");
    expect(await screen.findByRole("heading", { name: "Consultores externos" })).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Conceder acesso a consultor" })).toBeNull();
  });
});

describe("toasts (UX feedback)", () => {
  it("announces a success message politely and can be dismissed", async () => {
    const { ToastProvider, useToast } = await import("./components/Toast");
    function Saver() {
      const toast = useToast();
      return <button type="button" onClick={() => toast("Sistema “Checkout” criado.")}>salvar</button>;
    }
    render(<ToastProvider><Saver /></ToastProvider>);
    const region = document.querySelector(".toast-region")!;
    expect(region.getAttribute("aria-live")).toBe("polite");
    fireEvent.click(screen.getByRole("button", { name: "salvar" }));
    expect(region.textContent).toContain("Sistema “Checkout” criado.");
    fireEvent.click(screen.getByRole("button", { name: "Fechar aviso" }));
    expect(region.textContent).toBe("");
  });
});

describe("code analysis (ADR-0021)", () => {
  const ORG = "00000000-0000-4000-8000-000000000001";
  const O = `/api/v1/orgs/${ORG}`;
  /** Matches on method + path prefix so query strings do not need to be spelled out. */
  function routes(table: Record<string, unknown>) {
    const calls: { method: string; path: string; body?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, path: url, body: init?.body as string | undefined });
      const key = Object.keys(table).sort((a, b) => b.length - a.length)
        .find((k) => `${method} ${url}`.startsWith(k));
      if (key === undefined) return new Response("{}", { status: 404 });
      return new Response(JSON.stringify(table[key]), { status: 200 });
    }));
    return calls;
  }
  const zero = { critical: 0, high: 0, medium: 0, low: 0, info: 0 };
  const summary = (over: object = {}) => ({
    max_repositories: 1, repositories_active: 1, open: { ...zero, critical: 1, high: 2 },
    open_by_category: { sast: 2, secrets: 1, sca: 0, iac: 0 }, last_scan_at: "2026-12-16T10:00:00Z",
    merge_authorization: "disabled", ...over,
  });
  const finding = {
    id: "f1", asset_id: "a1", asset_name: "loja-web", tool: "gitleaks", category: "secrets",
    rule_id: "generic-api-key", title: "Detected a Generic API Key", severity: "high", path: "config/settings.py",
    start_line: 12, status: "open", first_seen_at: "2026-12-16T10:00:00Z", last_seen_at: "2026-12-16T10:00:00Z", version: 1,
  };

  it("lists findings by severity with a merge disclaimer and filters by severity", async () => {
    const calls = routes({
      [`GET ${O}/code/summary`]: summary(),
      [`GET ${O}/findings`]: { total: 1, items: [finding] },
    });
    at("/findings", "developer");
    expect(await screen.findByRole("link", { name: "Detected a Generic API Key" })).toBeTruthy();
    expect(screen.getByText(/nunca é uma autorização nossa/)).toBeTruthy();
    expect(screen.getByText("config/settings.py:12")).toBeTruthy();
    expect(screen.getByText(/loja-web · gitleaks/)).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Gerenciar repositório" })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /Críticas abertas/ }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("severity=critical"))).toBe(true));
  });

  it("shows deadlines, filters overdue findings and links to the dashboard", async () => {
    const late = { ...finding, due_at: "2026-01-01T10:00:00Z" };
    const calls = routes({
      [`GET ${O}/code/summary`]: summary(),
      [`GET ${O}/findings`]: { total: 1, items: [late] },
    });
    at("/findings?overdue=1", "appsec");
    expect(await screen.findByText(/^Venceu em/)).toBeTruthy();
    expect((screen.getByLabelText("Só vencidas") as HTMLInputElement).checked).toBe(true);
    expect(calls.some((c) => c.path.includes("overdue=true") && c.path.includes("sort=due"))).toBe(true);
    expect(within(screen.getByRole("main")).getByRole("link", { name: "Métricas" }).getAttribute("href")).toBe("/metrics");
  });

  it("renders the metrics dashboard with a table view and lets managers set deadlines", async () => {
    const trend = [0, 1, 2, 3].map((i) => ({ week_start: `2026-11-${String(23 + i).padStart(2, "0")}`, open: i, new: 1, fixed: 0 }));
    const sev = (severity: string, over: object = {}) => ({
      severity, open: 0, overdue: 0, due_soon: 0, sla_days: null, mean_days_to_fix: null, fixed_in_period: 0, ...over,
    });
    const calls = routes({
      [`GET ${O}/findings/metrics`]: {
        generated_at: "2026-12-17T10:00:00Z", weeks: 4, open: 3, overdue: 1, due_soon: 1, within_sla_pct: 66.7,
        new_in_period: 4, fixed_in_period: 0, oldest_open_days: 40, trend,
        by_severity: [sev("critical"), sev("high", { open: 3, overdue: 1, sla_days: 30, mean_days_to_fix: 12.5 }),
          sev("medium"), sev("low"), sev("info")],
      },
      [`GET ${O}/findings/sla`]: { days: { critical: 7, high: 30, medium: 90, low: 180, info: null }, version: 0, default: true },
      [`GET ${O}/findings?`]: { total: 1, items: [{ ...finding, due_at: "2026-01-01T10:00:00Z" }] },
      [`PUT ${O}/findings/sla`]: { days: { critical: 5, high: 30, medium: 90, low: 180, info: null }, version: 1, default: false },
    });
    at("/metrics", "org_admin");
    expect(await screen.findByRole("heading", { level: 1, name: "Métricas" })).toBeTruthy();
    expect(screen.getByText("66,7%")).toBeTruthy();
    expect(screen.getByRole("img", { name: /4 semanas: 0 abertas no início e 3 no fim/ })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Novas ou reabertas" })).toBeTruthy();
    expect(screen.getByText("12,5 dias")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Vencidas/ }).getAttribute("href")).toBe("/findings?overdue=1");
    fireEvent.change(screen.getByLabelText("Crítica"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Salvar prazos" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "PUT")!.body!)).toEqual({
      version: 0, days: { critical: 5, high: 30, medium: 90, low: 180, info: null },
    });
  });

  it("points managers to connect a repository when none is connected", async () => {
    routes({
      [`GET ${O}/code/summary`]: summary({ repositories_active: 0, open: zero, last_scan_at: null }),
      [`GET ${O}/findings`]: { total: 0, items: [] },
    });
    at("/findings", "appsec");
    expect(await screen.findByText("Nenhum repositório conectado")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Conectar repositório" }).getAttribute("href")).toBe("/scans");
  });

  it("triages with a reason and shows that secrets keep no scanner message", async () => {
    const detail = {
      ...finding, message: "", end_line: 12, cwe: ["CWE-798"], cve: null, package: null, installed_version: null,
      fixed_version: null, help_uri: null, fixed_at: null, triage_reason: null, triaged_by_email: null,
      triaged_at: null, default_branch: "main", systems: [{ id: "s1", name: "Loja" }],
      events: [{ kind: "detected", from_status: null, to_status: "open", reason: null, actor: "ingest_token:t1",
        actor_email: null, scan_id: "sc1", occurred_at: "2026-12-16T10:00:00Z" }],
    };
    const calls = routes({
      [`GET ${O}/findings/f1`]: detail,
      [`POST ${O}/findings/f1/triage`]: { ...detail, status: "false_positive" },
    });
    at("/findings/f1", "appsec");
    expect(await screen.findByRole("heading", { level: 1, name: "Detected a Generic API Key" })).toBeTruthy();
    expect(screen.getByText(/não é guardada/)).toBeTruthy();
    expect(screen.getByText(/Revogue e troque a credencial/)).toBeTruthy();
    expect(screen.getByText("CI do repositório", { exact: false })).toBeTruthy();
    expect(screen.getByRole("link", { name: "CWE-798" }).getAttribute("href")).toBe("https://cwe.mitre.org/data/definitions/798.html");
    fireEvent.click(screen.getByRole("button", { name: "Falso positivo" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByRole("textbox"), { target: { value: "Chave de teste sem acesso" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Falso positivo" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.method === "POST")!.body!)).toEqual({
      status: "false_positive", reason: "Chave de teste sem acesso", version: 1,
    });
  });

  it("hides triage from auditors", async () => {
    routes({ [`GET ${O}/findings/f1`]: {
      ...finding, message: "x", end_line: null, cwe: [], cve: null, package: null, installed_version: null,
      fixed_version: null, help_uri: null, fixed_at: null, triage_reason: null, triaged_by_email: null,
      triaged_at: null, default_branch: "main", systems: [], events: [],
    } });
    at("/findings/f1", "auditor");
    expect(await screen.findByText(/Administradores e AppSec fazem a triagem/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Aceitar risco" })).toBeNull();
  });

  it("connects a repository, shows the token once with the CI workflow, and enforces the plan", async () => {
    const repo = {
      id: "r1", asset_id: "a1", asset_name: "loja-web", external_id: "github:acme/loja-web", default_branch: "main",
      enabled_at: "2026-12-16T10:00:00Z", last_scan_at: null, version: 1,
      token: { prefix: "acp_ing_abcd", created_at: "2026-12-16T10:00:00Z", last_used_at: null }, open: zero, systems: [],
    };
    const calls = routes({
      [`GET ${O}/code/summary`]: summary({ repositories_active: 0, open: zero, last_scan_at: null }),
      [`GET ${O}/code/repositories`]: [],
      [`GET ${O}/code/scans`]: [],
      [`GET ${O}/assets`]: [{ id: "a1", kind: "repository", name: "loja-web" }],
      [`POST ${O}/code/repositories`]: { ...repo, ingest_token: "acp_ing_abcdSECRETVALUE" },
    });
    at("/scans", "org_admin");
    expect(await screen.findByText("0 de 1 em uso")).toBeTruthy();
    expect(screen.getByText(/Seu código não sai da sua CI/)).toBeTruthy();
    fireEvent.change(await screen.findByLabelText("Repositório"), { target: { value: "a1" } });
    fireEvent.click(screen.getByRole("button", { name: "Conectar e gerar token" }));
    expect(await screen.findByText("acp_ing_abcdSECRETVALUE")).toBeTruthy();
    expect(JSON.parse(calls.find((c) => c.method === "POST")!.body!)).toEqual({ asset_id: "a1", default_branch: "main" });
    const yaml = screen.getByLabelText("Workflow do GitHub Actions").textContent!;
    expect(yaml).toContain("secrets.ACP_INGEST_TOKEN");
    expect(yaml).toContain(`${window.location.origin}/api/v1/ingest/sarif`);
    expect(yaml).not.toContain("acp_ing_abcdSECRETVALUE");
    expect(yaml).toMatch(/semgrep\/semgrep:\d+\.\d+\.\d+/);
    cleanup();
    routes({
      [`GET ${O}/code/summary`]: summary(),
      [`GET ${O}/code/repositories`]: [repo],
      [`GET ${O}/code/scans`]: [],
    });
    at("/scans", "org_admin");
    expect(await screen.findByText("1 de 1 em uso")).toBeTruthy();
    expect(screen.getByText(/Limite de repositórios atingido/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Conectar e gerar token" })).toBeNull();
    expect(screen.getByText("acp_ing_abcd…")).toBeTruthy();
  });
});

describe("audit trail (readable)", () => {
  const A = "/api/v1/orgs/00000000-0000-4000-8000-000000000001/audit";
  const ev = (id: number, action: string, detail: Record<string, unknown> = {}) => ({
    id, actor: "u1", action, target: null, detail, occurred_at: "2026-12-16T12:00:00Z",
  });

  it("names actions in plain language and lists details as key/value", async () => {
    mockFetch({
      [A]: [ev(2, "member.role_change", { from: "developer", to: "appsec" }), { ...ev(1, "future.thing"), actor: "cli" }],
      "/api/v1/orgs/00000000-0000-4000-8000-000000000001/members": [
        { user_id: "u1", email: "ana@example.com", display_name: "Ana", role: "org_admin", status: "active", version: 1 },
      ],
    });
    at("/audit", "auditor");
    await waitFor(() => expect(screen.getByText("Papel de membro alterado")).toBeTruthy());
    await waitFor(() => expect(screen.getByText("Ana")).toBeTruthy());
    expect(screen.getByText("cli")).toBeTruthy();
    expect(screen.getByText("member.role_change")).toBeTruthy();
    expect(screen.getAllByText("future.thing").length).toBeGreaterThan(0);
    expect(screen.getByText("appsec")).toBeTruthy();
    expect(screen.getByText("2 eventos exibidos")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Carregar eventos anteriores" })).toBeNull();
  });

  it("loads earlier events with the before cursor", async () => {
    const first = Array.from({ length: 50 }, (_, i) => ev(100 - i, "system.create"));
    const fetchMock = vi.fn(async (url: string) =>
      new Response(JSON.stringify(
        url.includes("/members") ? [] : url.includes("before=51") ? [ev(50, "demo.load")] : first,
      ), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    at("/audit", "org_admin");
    const more = await screen.findByRole("button", { name: "Carregar eventos anteriores" });
    fireEvent.click(more);
    await waitFor(() => expect(screen.getByText("Dados de exemplo carregados")).toBeTruthy());
    expect(screen.getByText("51 eventos exibidos")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Carregar eventos anteriores" })).toBeNull();
  });
});

describe("audit CSV export", () => {
  it("quotes cells and neutralises spreadsheet formulas", async () => {
    const { auditCsv } = await import("./pages/Audit");
    const csv = auditCsv(
      [{ id: 1, actor: "u1", action: "asset.rename", target: "=HYPERLINK(\"x\")", detail: { to: "a\"b" }, occurred_at: "2026-12-16T12:00:00Z" }],
      () => "@ana",
    );
    const [head, row] = csv.trim().split("\r\n");
    expect(head).toBe("occurred_at,action,actor,target,detail");
    expect(row).toBe('"2026-12-16T12:00:00Z","asset.rename","\'@ana","\'=HYPERLINK(""x"")","{""to"":""a\\""b""}"');
  });
});

describe("page titles (WCAG 2.4.2)", () => {
  it("names the browser tab after the page heading", async () => {
    at("/approvals");
    await waitFor(() => expect(document.title).toBe("Aprovações · AppSec Control Plane"));
  });
});

describe("inventory CSV export", () => {
  it("lists linked systems and neutralises formulas in asset names", async () => {
    const { inventoryCsv } = await import("./pages/Inventory");
    const csv = inventoryCsv([{
      id: "a1", kind: "repository", provider: "github", external_id: "github:acme/api", name: "-cmd",
      parent_id: null, path: null, coverage: "not_monitored", status: "active", retired_at: null,
      retire_reason: null, version: 1, systems: [{ id: "s1", name: "Pagamentos" }, { id: "s2", name: "Loja" }],
    }]);
    expect(csv.trim().split("\r\n")[1]).toBe(
      '"\'-cmd","repository","github","github:acme/api","","Pagamentos; Loja","not_monitored","active"');
  });
});

describe("CSRF cookie over HTTPS", () => {
  it("sends the __Host- prefixed token", async () => {
    // jsdom runs on http and (correctly) refuses to store __Host- cookies, so stub the read.
    const spy = vi.spyOn(document, "cookie", "get").mockReturnValue("theme=dark; __Host-acp_csrf=hosttok");
    const fetchMock = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const { api } = await import("./api");
    await api("POST", "/v1/x", {});
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("hosttok");
    spy.mockRestore();
  });
});

describe("systems CSV export", () => {
  it("includes owners and asset count, formula-safe", async () => {
    const { systemsCsv } = await import("./pages/Systems");
    const csv = systemsCsv([{
      id: "s1", name: "+Pagamentos", description: "Checkout", criticality: "high", data_classification: "confidential",
      business_owner_id: null, technical_owner_id: null, business_owner_email: "ana@example.com",
      technical_owner_email: null, status: "active", decommissioned_at: null, decommission_reason: null,
      version: 1, asset_count: 3,
    }]);
    expect(csv.trim().split("\r\n")[1]).toBe(
      '"\'+Pagamentos","high","confidential","ana@example.com","","3","active","Checkout"');
  });
});

describe("audit filter by action type", () => {
  it("asks the API for one family and offers to clear an empty result", async () => {
    const A = "/api/v1/orgs/00000000-0000-4000-8000-000000000001/audit";
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      urls.push(url);
      return new Response("[]", { status: 200 });
    }));
    at("/audit", "auditor");
    const select = await screen.findByRole("combobox", { name: "Tipo de ação" });
    fireEvent.change(select, { target: { value: "auth" } });
    await waitFor(() => expect(urls.some((u) => u.startsWith(A) && u.includes("action=auth"))).toBe(true));
    fireEvent.click(await screen.findByRole("button", { name: "Limpar filtros" }));
    expect((select as HTMLSelectElement).value).toBe("");
  });
});

describe("recent activity on the overview", () => {
  it("shows the last audit events to roles that read the trail", async () => {
    mockFetch({
      "/api/v1/orgs/00000000-0000-4000-8000-000000000001/audit": [
        { id: 1, actor: "u1", action: "system.create", target: null, detail: {}, occurred_at: "2026-12-16T12:00:00Z" },
      ],
    });
    at("/", "appsec");
    expect(await screen.findByRole("heading", { name: "Atividade recente" })).toBeTruthy();
    expect(screen.getByText("Sistema cadastrado")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Ver toda a auditoria" }).getAttribute("href")).toBe("/audit");
  });

  it("stays hidden from developers", async () => {
    mockFetch({});
    at("/", "developer");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("heading", { name: "Atividade recente" })).toBeNull();
  });
});
