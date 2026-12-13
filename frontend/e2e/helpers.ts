import { expect, type Page } from "@playwright/test";

declare global {
  interface Window {
    frameTimes: number[];
    frameLoop: number;
  }
}

/** Block the street map so tests never leave this machine. The app falls back to a plain one. */
export async function blockStreetMap(page: Page) {
  await page.route("https://tiles.openfreemap.org/**", (route) => route.abort());
}

export async function pickPlace(page: Page, field: "Origin" | "Destination", text: string) {
  const input = page.getByRole("combobox", { name: field });
  await input.fill(text);
  await expect(page.getByRole("option").first()).toBeVisible({ timeout: 15_000 });
  await input.press("Enter");
  await expect(input).not.toHaveValue(text);
}

interface Trip {
  from: string;
  to: string;
  load: number;
  every: 10 | 25 | 50;
}

export async function fillTrip(page: Page, { from, to, load, every }: Trip) {
  await pickPlace(page, "Origin", from);
  await pickPlace(page, "Destination", to);
  await expect(page.getByLabel("Departure, local to origin")).not.toHaveValue("");
  await page.getByLabel("Load weight (lb)").fill(String(load));
  await page.getByText(`${every} miles`, { exact: true }).click();
}

export async function planTrip(page: Page, trip: Trip) {
  await fillTrip(page, trip);
  await page.getByRole("button", { name: "Compare routes" }).click();
  await expect(page.getByRole("heading", { name: /^(Take Route|Do not travel)/ })).toBeVisible({
    timeout: 90_000,
  });
  await expect(page.locator(".route-label")).toHaveCount(await page.locator(".route-table thead button").count());
}

/** Drag the slider's thumb from one hour to another, the way a hand would. */
export async function dragSlider(page: Page, from: number, to: number, steps: number) {
  await page.getByRole("slider").scrollIntoViewIfNeeded();
  const box = await page.getByRole("slider").boundingBox();
  if (!box) throw new Error("The slider is not on the page");
  const thumb = 16;
  const x = (hour: number) => box.x + thumb / 2 + ((box.width - thumb) * hour) / 48;
  const y = box.y + box.height / 2;
  await page.mouse.move(x(from), y);
  await page.mouse.down();
  await page.mouse.move(x(to), y, { steps });
  await page.mouse.up();
}

/** Run an action while recording the time between frames drawn by the page. */
export async function measureFrames(page: Page, action: () => Promise<void>) {
  await page.evaluate(() => {
    window.frameTimes = [];
    const tick = (now: number) => {
      window.frameTimes.push(now);
      window.frameLoop = requestAnimationFrame(tick);
    };
    window.frameLoop = requestAnimationFrame(tick);
  });
  await action();
  const times = await page.evaluate(() => {
    cancelAnimationFrame(window.frameLoop);
    return window.frameTimes;
  });
  const gaps = times.slice(1).map((time, i) => time - times[i]).sort((a, b) => a - b);
  const at = (share: number) => Math.round(gaps[Math.floor((gaps.length - 1) * share)] * 10) / 10;
  return { frames: gaps.length, median: at(0.5), p95: at(0.95), worst: at(1) };
}
