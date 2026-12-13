import { expect, test } from "@playwright/test";

import { blockStreetMap, dragSlider, measureFrames, planTrip } from "./helpers";

test("dragging the slider is smooth and makes no requests", async ({ page }, info) => {
  await blockStreetMap(page);
  await page.goto("/");
  await planTrip(page, { from: "chic", to: "denv", load: 35_000, every: 10 });
  await page.waitForTimeout(500);

  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  const map = page.locator(".map");
  const before = await map.screenshot();
  const lines = await page.locator(".route-table").innerText();

  const timing = await measureFrames(page, async () => {
    await dragSlider(page, 0, 48, 120);
    await dragSlider(page, 48, 20, 80);
  });
  console.log(`${info.project.name} slider frames, ms:`, timing);

  await expect(page.locator(".timeline output")).toHaveText("+20 h");
  await page.waitForTimeout(300);
  expect(before.equals(await map.screenshot())).toBe(false); // the shading moved
  expect(await page.locator(".route-table").innerText()).toBe(lines); // the route risk did not
  expect(requests).toEqual([]);
  // Generous, so a busy build machine does not fail it. Typical figures are in the README.
  expect(timing.median).toBeLessThan(34);
  expect(timing.p95).toBeLessThan(70);
});
