import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { App } from "./App";
import i18n from "./i18n";
import { Overview } from "./pages/Overview";

beforeEach(async () => {
  await i18n.changeLanguage("pt-BR");
});
afterEach(() => cleanup());

function at(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

const okMeta = (async () =>
  new Response(JSON.stringify({
    version: "0.3.0.dev0", merge_authorization: "disabled",
    capabilities: [{ id: "scm.github", state: "not_available", note: "planned" }],
  }), { status: 200 })) as typeof fetch;

describe("routing", () => {
  it("opens a module directly by URL (UX-03)", () => {
    at("/policies");
    expect(screen.getByRole("heading", { level: 1, name: "Central de políticas" })).toBeTruthy();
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
    fireEvent.change(screen.getByLabelText("Idioma"), { target: { value: "en-US" } });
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
