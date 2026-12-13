import { expect, test } from "vitest";

import type { Checkpoint, Route } from "../types";
import { labelPoint, mileAt, pointAlong } from "./geometry";

const stop = (mile: number, eta: string, lon: number, lat = 40) =>
  ({ mile, eta, lon, lat, path: [[lon, lat]] }) as unknown as Checkpoint;
const route = {
  distance_miles: 120,
  checkpoints: [
    stop(0, "2026-12-14T14:00:00+00:00", -100),
    stop(50, "2026-12-14T15:00:00+00:00", -99),
    stop(120, "2026-12-14T17:00:00+00:00", -98),
  ],
} as Route;
const at = (clock: string) => mileAt(route, Date.parse(`2026-12-14T${clock}Z`));

test("the truck's mile follows the checkpoint ETAs", () => {
  expect(at("14:00")).toBe(0);
  expect(at("14:30")).toBe(25);
  expect(at("16:00")).toBe(85);
  expect(at("17:00")).toBe(120);
  expect(at("23:00")).toBe(120);
});

test("a position part of the way along a bent path", () => {
  const [lon, lat] = pointAlong([[0, 0], [1, 0], [1, 1]], 0.75);
  expect(lon).toBeCloseTo(1);
  expect(lat).toBeCloseTo(0.5, 2);
});

test("labels go where routes are far apart", () => {
  const other = { ...route, checkpoints: [stop(0, "", -100), stop(50, "", -99, 42), stop(120, "", -98)] };
  expect(labelPoint(route, [other])).toEqual([-99, 40]);
});
