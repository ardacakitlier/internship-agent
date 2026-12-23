import { defineConfig } from "@playwright/test";

const PORT = 8799;
/** For example "python -m internship_agent.cli" when the command is not installed. */
const agent = process.env.INTERNOS_COMMAND ?? "internship-agent";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  workers: 4,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    // "chrome" uses the installed browser instead of a downloaded one.
    ...(process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {}),
    trace: "retain-on-failure",
  },
  // The real program with its fictional data. It needs no key, no account and no network.
  webServer: {
    command: `${agent} dashboard --demo --no-browser --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/v1/health`,
    reuseExistingServer: !process.env.CI,
  },
});
