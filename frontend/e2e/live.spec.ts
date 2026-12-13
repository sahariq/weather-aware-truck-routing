import { expect, test } from "@playwright/test";

import { dragSlider, fillTrip, measureFrames } from "./helpers";

// Real services. Run with: LIVE=1 npx playwright test
const TRIPS = [
  { from: "Chicago, IL", to: "Denver, CO", load: 35_000, every: 25 },
  { from: "New York, NY", to: "Boston, MA", load: 42_000, every: 10 },
] as const;

for (const trip of TRIPS) {
  test(`${trip.from} to ${trip.to}`, async ({ page }, info) => {
    const errors: string[] = [];
    page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
    await page.goto("/");
    await fillTrip(page, trip);
    // Tomorrow at 5 PM, so the trips are not always planned for the calmest hours.
    const departure = page.getByLabel("Departure, local to origin");
    const tomorrow = new Date(`${await departure.inputValue()}Z`);
    tomorrow.setUTCDate(tomorrow.getUTCDate() + 1);
    await departure.fill(`${tomorrow.toISOString().slice(0, 10)}T17:00`);
    await page.getByRole("button", { name: "Compare routes" }).click();
    await expect(page.getByRole("heading", { name: /^(Take Route|Do not travel)/ })).toBeVisible({
      timeout: 90_000,
    });
    const spill = await page.locator(".checkpoint-table").evaluate((table) => {
      const panel = table.parentElement as HTMLElement;
      return table.getBoundingClientRect().right - panel.getBoundingClientRect().right;
    });
    expect(spill, "the checkpoint table must fit its panel").toBeLessThanOrEqual(0.5);
    await page.waitForTimeout(3000);
    const name = `e2e/screenshots/live-${info.project.name}-${trip.to.split(",")[0]}`;
    await page.screenshot({ path: `${name}.png` });
    await page.screenshot({ path: `${name}-full.png`, fullPage: true });
    const timing = await measureFrames(page, () => dragSlider(page, 0, 30, 150));
    console.log(info.project.name, trip.to, "slider frames, ms:", timing);
    await page.locator(".checkpoint-table button").nth(3).click();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${name}-slider.png` });
    expect(errors).toEqual([]);
  });
}
