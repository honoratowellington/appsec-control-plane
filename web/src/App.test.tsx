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
    at("/help");
    expect(screen.getByRole("heading", { level: 1, name: "Central de ajuda" })).toBeTruthy();
    expect(screen.getByText("Em construção na versão 0.3")).toBeTruthy();
  });

  it("labels not-yet-available modules as planned, without fake data", () => {
    at("/findings");
    expect(screen.getByText("Planejado para a versão 0.4")).toBeTruthy();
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
  });

  it("lets AppSec create systems and shows unique asset counts", async () => {
    mockFetch({ [`${O}/systems`]: [], [`${O}/inventory/summary`]: { ...summary, assets_unique: 3, assets_shared: 1 } });
    at("/systems", "appsec");
    await waitFor(() => expect(screen.getByText("Ativos únicos")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Novo sistema" }));
    expect(screen.getByLabelText("Criticidade de negócio")).toBeTruthy();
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

  it("states that the policy is desired only and never applied", async () => {
    routes(base);
    at("/policies", "appsec");
    await waitFor(() => expect(screen.getByRole("heading", { name: "Política de Synthetic Org" })).toBeTruthy());
    expect(screen.getByText("Política desejada, ainda não aplicada.")).toBeTruthy();
    expect(screen.getAllByText("Monitor").length).toBeGreaterThan(0);
    expect(screen.queryByRole("radio", { name: /enforce|bloque/i })).toBeNull();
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
