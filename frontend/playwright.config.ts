import { defineConfig, devices } from "@playwright/test";

// LIVE=1 uses the real routing, weather and map services, and only runs live.spec.ts.
// GPU=1 draws with the Mac's graphics chip. Headless Chromium otherwise draws on the CPU.
// BASE_URL=https://... with LIVE=1 checks a deployed copy instead of starting a local server.
const live = Boolean(process.env.LIVE);
const deployed = process.env.BASE_URL;
const port = live ? 8124 : 8123;
const settings = live ? "config.settings" : "config.settings_e2e";

export default defineConfig({
  testDir: "e2e",
  testMatch: live ? "live.spec.ts" : ["trip.spec.ts", "errors.spec.ts", "slider.spec.ts", "accessibility.spec.ts"],
  outputDir: "e2e/results",
  workers: live ? 1 : undefined,
  timeout: live ? 120_000 : 30_000,
  use: {
    baseURL: deployed ?? `http://127.0.0.1:${port}`,
    timezoneId: "Asia/Karachi", // far from every trip, to catch use of the browser's own clock
    launchOptions: { args: process.env.GPU ? ["--use-angle=metal", "--enable-gpu"] : [] },
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    // Chromium with a phone's size, touch and pixel density.
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
  ],
  webServer: deployed ? undefined : {
    command: `uv run python manage.py runserver ${port} --noreload --settings ${settings}`,
    cwd: "../backend",
    env: { DJANGO_DEBUG: "true" },
    url: `http://127.0.0.1:${port}/api/health`,
    reuseExistingServer: false,
  },
});
