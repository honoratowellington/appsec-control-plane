import { expect, test } from "@playwright/test";
import { call, createOrg, identity, signIn } from "./helpers";

test.describe.configure({ mode: "serial" });

test("admin sets up an org; developer sees only assigned scope (IAM, AST, POL, UX-04)", async ({ browser }) => {
  const adminId = identity("admin");
  const devId = identity("dev");
  const admin = await signIn(browser, adminId);
  const orgId = await createOrg(admin, "Org Sintética E2E");

  // Getting started reflects real state
  await expect(admin.getByText("1 de 6 concluídos")).toBeVisible();

  // Invite a developer through the UI; accept through the link
  await admin.goto("/admin");
  await admin.getByLabel("E-mail", { exact: true }).fill(devId.email);
  await admin.getByRole("region", { name: "Convites" }).getByRole("combobox").selectOption("developer");
  await admin.getByRole("button", { name: "Convidar" }).click();
  const link = (await admin.locator(".callout code").textContent())!;
  const dev = await signIn(browser, devId);
  await dev.goto(link);
  await expect(dev.getByText(/Você entrou em Org Sintética E2E/)).toBeVisible();

  // Seed inventory through the API (same rules as the UI)
  const mine = await call(admin, "POST", `/v1/orgs/${orgId}/systems`, { name: "Checkout", criticality: "high" });
  await call(admin, "POST", `/v1/orgs/${orgId}/systems`, { name: "Payroll Secreto", criticality: "critical" });
  const repo = await call(admin, "POST", `/v1/orgs/${orgId}/assets`, { kind: "repository", name: "checkout-web", external_id: "github:acme/checkout-web" });
  await call(admin, "PUT", `/v1/orgs/${orgId}/systems/${mine.id}/assets/${repo.id}`);
  const devUser = (await call(admin, "GET", `/v1/orgs/${orgId}/members`)).find((m: { email: string }) => m.email === devId.email);
  await call(admin, "PUT", `/v1/orgs/${orgId}/systems/${mine.id}/assignments/${devUser.user_id}`);

  // Policy: template, then High only needs explicit confirmation
  await admin.goto("/policies");
  await admin.getByRole("button", { name: "Aplicar template recomendado" }).click();
  await admin.getByRole("group", { name: "SCA (dependências)" }).getByRole("radio", { name: "Somente High" }).check();
  const save = admin.getByRole("button", { name: "Salvar nova versão" });
  await expect(save).toBeDisabled();
  await admin.getByLabel("Entendo que Critical fica de fora e quero salvar assim.").check();
  await save.click();
  await expect(admin.getByText("Versão 1, salva por")).toBeVisible();

  // Global search by keyboard
  await admin.keyboard.press("Control+k");
  const box = admin.getByRole("combobox", { name: "Busca global" });
  await expect(box).toBeFocused();
  await box.fill("checkout");
  await expect(admin.getByRole("option", { name: /checkout-web/ })).toBeVisible();
  await expect(admin.getByRole("option", { name: /^Checkout/ })).toBeVisible();
  await box.press("ArrowDown"); // pages first, then systems
  await admin.getByRole("option", { name: /^Checkout/ }).click();
  await expect(admin.getByRole("heading", { level: 1, name: "Checkout" })).toBeVisible();
  await expect(admin.getByRole("heading", { name: "Política efetiva (desejada)" })).toBeVisible();

  // Developer search never reveals systems outside the assignment
  await dev.goto("/systems");
  await expect(dev.getByRole("link", { name: "Checkout" })).toBeVisible();
  await expect(dev.getByText("Payroll Secreto")).toHaveCount(0);
  await dev.keyboard.press("Control+k");
  await dev.getByRole("combobox", { name: "Busca global" }).fill("payroll");
  await expect(dev.getByRole("status").filter({ hasText: /resultado/ })).toBeVisible();
  await expect(dev.getByRole("option", { name: /Payroll/ })).toHaveCount(0);
  await dev.keyboard.press("Escape");
  await expect(dev.getByRole("dialog")).toHaveCount(0);

  // Destructive action uses an in-app dialog with Cancel focused
  await admin.goto("/admin");
  const membersRegion = admin.getByRole("region", { name: "Membros" });
  await membersRegion.getByRole("row", { name: new RegExp(devId.email) }).getByRole("button", { name: "Remover" }).click();
  const dlg = admin.getByRole("dialog", { name: "Remover membro?" });
  await expect(dlg.getByRole("button", { name: "Cancelar" })).toBeFocused();
  await dlg.getByRole("button", { name: "Remover" }).click();
  await expect(admin.getByRole("dialog")).toHaveCount(0);
  await expect(membersRegion.getByRole("row", { name: new RegExp(devId.email) }).getByRole("button", { name: "Remover" })).toHaveCount(0);

  // Audit trail has the policy version and the removal
  await admin.goto("/audit");
  await expect(admin.getByText("policy.version").first()).toBeVisible();
  await expect(admin.getByText("member.revoke").first()).toBeVisible();
});

test("owner console stays out of tenant data; consultant access is granted, audited and revoked (IAM-04/05, OWN-01)", async ({ browser }) => {
  const ownerId = identity("owner");
  const consultId = identity("consult");
  const adminId = identity("cadmin");

  // Owner role only through the operator CLI (the harness runs the real CLI with migrator credentials)
  const owner = await signIn(browser, ownerId);
  await expect(owner.getByLabel("Nome da organização")).toBeVisible();
  await call(owner, "POST", `/__e2e/platform-role?${new URLSearchParams({ email: ownerId.email, role: "platform_owner" })}`);
  await owner.goto("/");
  await expect(owner).toHaveURL(/\/owner$/);
  await expect(owner.getByText("Separado dos dados técnicos dos clientes")).toBeVisible();
  await expect(owner.getByRole("heading", { name: "Receita e custos" })).toBeVisible();

  // Owner enables a consultant (the person signed in once before)
  const consult = await signIn(browser, consultId);
  await expect(consult.getByLabel("Nome da organização")).toBeVisible();
  await owner.goto("/owner/staff");
  await owner.getByLabel("E-mail").fill(consultId.email);
  await owner.getByRole("button", { name: "Habilitar consultor" }).click();
  await expect(owner.getByText(consultId.email)).toBeVisible();

  // A customer admin grants time-boxed access through the UI
  const admin = await signIn(browser, adminId);
  const orgId = await createOrg(admin, "Cliente Sintético Consultoria");
  await call(admin, "POST", `/v1/orgs/${orgId}/systems`, { name: "Faturamento Interno", criticality: "high" });
  await admin.goto("/admin");
  const form = admin.getByRole("form", { name: "Conceder acesso a consultor" });
  await form.getByLabel("E-mail do consultor").fill(consultId.email);
  await form.getByLabel("Papel").selectOption("appsec");
  await form.getByLabel("Prazo em dias (1 a 90)").fill("7");
  await form.getByLabel("Motivo (mínimo 10 caracteres)").fill("Revisão das políticas antes do lançamento");
  await form.getByRole("button", { name: "Conceder acesso" }).click();
  await expect(admin.getByText(`Acesso concedido a ${consultId.email} por 7 dias.`)).toBeVisible();

  // Owner sees the customer and the portfolio, never its systems
  await owner.goto("/owner/customers");
  await owner.getByRole("link", { name: "Cliente Sintético Consultoria" }).click();
  await expect(owner.getByRole("heading", { level: 1, name: "Cliente Sintético Consultoria" })).toBeVisible();
  await expect(owner.getByText("Faturamento Interno")).toHaveCount(0);
  const r = await owner.request.get(`/api/v1/orgs/${orgId}/systems`);
  expect(r.status()).toBe(404);
  await owner.goto("/owner/portfolio");
  await expect(owner.getByRole("cell", { name: "Cliente Sintético Consultoria" })).toBeVisible();

  // Consultant opens the customer from their workspace, with a banner
  await consult.goto("/consultant");
  await consult.getByRole("button", { name: "Abrir Cliente Sintético Consultoria" }).click();
  await expect(consult.getByRole("note")).toContainText("como consultor (AppSec)");
  await consult.goto("/systems");
  await expect(consult.getByRole("link", { name: "Faturamento Interno" })).toBeVisible();

  // The customer's audit log shows the grant and the consultant's entry
  await admin.goto("/audit");
  await expect(admin.getByRole("rowheader", { name: "consultant.grant" }).or(admin.getByText("consultant.grant")).first()).toBeVisible();
  await expect(admin.getByText("consultant.access").first()).toBeVisible();

  // Revocation cuts access at once
  await admin.goto("/admin");
  const row = admin.getByRole("region", { name: "Consultores externos" }).getByRole("row", { name: new RegExp(consultId.email) });
  await row.getByRole("button", { name: "Revogar" }).click();
  await admin.getByRole("dialog").getByRole("button", { name: "Revogar" }).click();
  await expect(row.getByText("Revogado")).toBeVisible();
  const gone = await consult.request.get(`/api/v1/orgs/${orgId}/systems`);
  expect(gone.status()).toBe(404);
});
