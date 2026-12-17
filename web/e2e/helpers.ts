import { expect, type Browser, type Page } from "@playwright/test";

export const BASE = "http://127.0.0.1:4173";
let seq = 0;

/** A synthetic identity, unique per run. */
export function identity(prefix: string): { sub: string; email: string } {
  seq += 1;
  const sub = `${prefix}-${Date.now().toString(36)}-${seq}`;
  return { sub, email: `${sub}@example.com` };
}

/** Sign in through the real OIDC flow (fake IdP approves the identity in the cookies). */
export async function signIn(browser: Browser, who: { sub: string; email: string }, next = "/", viewport?: { width: number; height: number }): Promise<Page> {
  const ctx = await browser.newContext(viewport ? { viewport } : {});
  await ctx.addCookies([
    { name: "e2e_sub", value: who.sub, url: BASE },
    { name: "e2e_email", value: who.email, url: BASE },
  ]);
  const page = await ctx.newPage();
  await page.goto(`/api/auth/login?next=${encodeURIComponent(next)}`);
  return page;
}

export async function createOrg(page: Page, name: string): Promise<string> {
  await page.getByLabel("Nome da organização").fill(name);
  await page.getByRole("button", { name: "Criar organização" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Visão geral" })).toBeVisible();
  const me = await call(page, "GET", "/v1/me");
  return (me.organizations as { id: string; name: string }[]).find((o) => o.name === name)!.id;
}

/** API call with the session cookie and the CSRF token, as the app does. */
export async function call(page: Page, method: string, path: string, data?: unknown): Promise<any> {
  const cookies = await page.context().cookies(BASE);
  const csrf = cookies.find((c) => c.name.replace(/^__Host-/, "") === "acp_csrf")?.value ?? "";
  const r = await page.request.fetch(`${BASE}/api${path}`, {
    method, data, headers: { "X-CSRF-Token": decodeURIComponent(csrf), Origin: BASE },
  });
  expect(r.ok(), `${method} ${path} -> ${r.status()} ${await r.text()}`).toBeTruthy();
  return r.status() === 204 ? undefined : r.json();
}

export async function noHorizontalOverflow(page: Page, label = ""): Promise<void> {
  const r = await page.evaluate(() => {
    const overflow = document.documentElement.scrollWidth - window.innerWidth;
    const offenders = overflow <= 0 ? [] : [...document.querySelectorAll("body *")]
      .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1)
      .filter((el) => !el.parentElement?.closest(".table-wrap"))
      .slice(0, 5)
      .map((el) => `${el.parentElement?.className ?? ""} > ${el.tagName.toLowerCase()}.${[...el.classList].join(".")} right=${Math.round(el.getBoundingClientRect().right)}`);
    return { overflow, offenders };
  });
  expect(r.overflow, `horizontal overflow in px ${label}: ${r.offenders.join(" | ")}`).toBeLessThanOrEqual(0);
}
