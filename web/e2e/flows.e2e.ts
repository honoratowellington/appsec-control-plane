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
