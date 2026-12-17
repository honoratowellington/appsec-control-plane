import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { call, createOrg, identity, noHorizontalOverflow, signIn } from "./helpers";

/** WCAG 2.1 A/AA checks with axe, plus layout overflow, on every page of the slice. */
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

async function audit(page: Page, label: string) {
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const result = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const summary = result.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
  expect(summary, `axe violations on ${label}`).toEqual([]);
  await noHorizontalOverflow(page, label);
}

test("pages pass axe and fit the viewport", async ({ browser }, info) => {
  const viewport = info.project.use.viewport!;
  const page = await signIn(browser, identity("a11y"), "/", viewport);
  await audit(page, "onboarding");
  const orgId = await createOrg(page, `Org Sintética ${info.project.name}`);
  const sys = await call(page, "POST", `/v1/orgs/${orgId}/systems`, { name: "Checkout", criticality: "high", data_classification: "confidential" });
  const repo = await call(page, "POST", `/v1/orgs/${orgId}/assets`, { kind: "repository", name: "checkout-web", external_id: "github:acme/checkout-web" });
  await call(page, "PUT", `/v1/orgs/${orgId}/systems/${sys.id}/assets/${repo.id}`);
  const code = await call(page, "POST", `/v1/orgs/${orgId}/code/repositories`, { asset_id: repo.id });
  for (const tool of ["semgrep", "gitleaks", "trivy"]) {
    await call(page, "POST", `/v1/orgs/${orgId}/code/repositories/${code.id}/scans`,
      JSON.parse(readFileSync(join(process.cwd(), "..", "api", "tests", "fixtures", "sarif", `${tool}.sarif`), "utf8")));
  }
  const findings = await call(page, "GET", `/v1/orgs/${orgId}/findings`);
  for (const path of ["/", "/systems", `/systems/${sys.id}`, "/inventory", "/policies", `/policies?system=${sys.id}`,
    "/audit", "/admin", "/help", "/help/roles", "/findings", `/findings/${findings.items[0].id}`, "/scans", "/metrics", "/findings?overdue=1"]) {
    await page.goto(path);
    await audit(page, path);
  }
  // Owner console and consultant workspace (roles granted through the real operator CLI)
  const me = await call(page, "GET", "/v1/me");
  for (const role of ["platform_owner", "consultant"]) {
    await call(page, "POST", `/__e2e/platform-role?${new URLSearchParams({ email: me.email, role })}`);
  }
  for (const path of ["/owner", "/owner/customers", `/owner/customers/${orgId}`, "/owner/portfolio", "/owner/staff",
    "/owner/audit", "/consultant", "/help/consultants"]) {
    await page.goto(path);
    await audit(page, path);
  }
  // Dialogs and search are audited while open
  await page.goto("/");
  await page.getByRole("button", { name: /Buscar/ }).first().click();
  await page.getByRole("combobox", { name: "Busca global" }).fill("che");
  await expect(page.getByRole("dialog").getByRole("option").first()).toBeVisible();
  const open = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(open.violations.map((v) => v.id), "axe on open search").toEqual([]);
});

test("keyboard: skip link and focus visible", async ({ browser }, info) => {
  const page = await signIn(browser, identity("kbd"), "/", info.project.use.viewport!);
  await createOrg(page, "Org Sintética teclado");
  await page.goto("/systems");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Pular para o conteúdo" });
  await expect(skip).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main")).toBeFocused();
});

test("dark mode passes axe (contrast)", async ({ browser }, info) => {
  // One viewport is enough: colours do not change with width.
  test.skip(info.project.name !== "a11y-laptop-1366", "dark mode checked at 1366 px only");
  const page = await signIn(browser, identity("dark"), "/", info.project.use.viewport!);
  await page.emulateMedia({ colorScheme: "dark" });
  await audit(page, "onboarding (dark)");
  const orgId = await createOrg(page, "Org Escura");
  const sys = await call(page, "POST", `/v1/orgs/${orgId}/systems`, { name: "Checkout", criticality: "critical" });
  for (const path of ["/", "/systems", `/systems/${sys.id}`, "/inventory", "/policies", "/audit", "/admin", "/help"]) {
    await page.goto(path);
    await audit(page, `${path} (dark)`);
  }
});
