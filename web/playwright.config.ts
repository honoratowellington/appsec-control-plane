import { defineConfig } from "@playwright/test";

/**
 * Browser E2E + accessibility (axe) across the viewport range required for v0.3.
 * Starts the API harness (fake IdP, disposable Postgres: see api/tests/e2e_server.py) and the
 * production build of the web app. Needs ACP_TEST_ADMIN_URL pointing at a throwaway server.
 */
const python = process.env.ACP_E2E_PYTHON ?? "python";
const executablePath = process.env.PW_CHROMIUM_PATH; // optional: use a preinstalled Chromium
const VIEWPORTS: [string, number, number][] = [
  ["mobile-390", 390, 844], ["laptop-1366", 1366, 768], ["desktop-1920", 1920, 1080],
  ["qhd-2560", 2560, 1440], ["ultrawide-3440", 3440, 1440],
];

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.e2e.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://127.0.0.1:4173",
    locale: "pt-BR",
    trace: "off",
    launchOptions: executablePath ? { executablePath } : {},
  },
  projects: [
    { name: "flows", testMatch: "flows.e2e.ts", use: { viewport: { width: 1366, height: 768 } } },
    ...VIEWPORTS.map(([name, width, height]) => ({
      name: `a11y-${name}`, testMatch: "a11y.e2e.ts", use: { viewport: { width, height } },
    })),
  ],
  webServer: [
    {
      command: `${python} tests/e2e_server.py`,
      cwd: "../api",
      url: "http://127.0.0.1:8000/health",
      env: { ACP_E2E: "1", ACP_TEST_ADMIN_URL: process.env.ACP_TEST_ADMIN_URL ?? "" },
      reuseExistingServer: false,
      timeout: 60_000,
      stdout: "ignore",
    },
    {
      command: "npx vite build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort",
      url: "http://127.0.0.1:4173",
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
