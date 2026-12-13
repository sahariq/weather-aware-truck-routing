import { expect, test } from "vitest";

import { RISK_LEVELS } from "../risk";
import type { Coordinate, HeatPoint } from "../types";
import { buildField, paintField, type HeatField } from "./heatField";

const point = (lon: number, severity: number[]): HeatPoint => ({ lon, lat: 40, severity });
const road: Coordinate[] = [
  [-100, 40],
  [-90, 40],
];
const eastWest = (west: number[], east: number[]) =>
  [-100, -97.5, -95, -92.5, -90].map((lon) => point(lon, lon < -95 ? west : east));

function colorAt(field: HeatField, hour: number, lon: number) {
  const rgba = new Uint8ClampedArray(field.width * field.height * 4);
  paintField(field, hour, rgba);
  const [[west], [east]] = field.corners;
  const x = Math.min(field.width - 1, Math.floor(((lon - west) / (east - west)) * field.width));
  const i = (Math.floor(field.height / 2) * field.width + x) * 4;
  return Array.from(rgba.slice(i, i + 4));
}
const hex = ([r, g, b]: number[]) =>
  "#" + [r, g, b].map((channel) => channel.toString(16).padStart(2, "0")).join("");

test("each place takes the colour of the risk level there", () => {
  const field = buildField(eastWest([1.5, 0], [3.5, 0]), [road]);
  expect(hex(colorAt(field, 0, -99))).toBe(RISK_LEVELS[1].color);
  expect(hex(colorAt(field, 0, -91))).toBe(RISK_LEVELS[3].color);
});

test("many mild points never add up to a bad one, as a density heatmap would show", () => {
  const crowd = Array.from({ length: 200 }, (_, i) => point(-100 + i * 0.05, [0.5]));
  expect(hex(colorAt(buildField(crowd, [road]), 0, -95))).toBe(RISK_LEVELS[0].color);
});

test("the hour decides the colour, and the last hour is usable", () => {
  const field = buildField(eastWest([0.5, 2.5], [0.5, 4]), [road]);
  expect(hex(colorAt(field, 0, -99))).toBe(RISK_LEVELS[0].color);
  expect(hex(colorAt(field, 1, -99))).toBe(RISK_LEVELS[2].color);
  expect(hex(colorAt(field, 1, -91))).toBe(RISK_LEVELS[4].color);
});

test("shading stays near the road", () => {
  const field = buildField(eastWest([2], [2]), [
    [
      [-100, 40],
      [-90, 40],
      [-90, 45],
    ],
  ]);
  const rgba = new Uint8ClampedArray(field.width * field.height * 4);
  paintField(field, 0, rgba);
  expect(rgba[(5 * field.width + 5) * 4 + 3]).toBe(0); // far corner, no road there
});

test("two checkpoints are enough", () => {
  const field = buildField([point(-100, [1.5]), point(-90, [1.5])], [road]);
  expect(hex(colorAt(field, 0, -95))).toBe(RISK_LEVELS[1].color);
});

test("one hour of a long trip is painted well within a frame", () => {
  const points = Array.from({ length: 500 }, (_, i) =>
    point(-120 + i * 0.09, Array.from({ length: 49 }, (_, hour) => (i + hour) % 5)),
  );
  const path = points.map(({ lon }, i): Coordinate => [lon, 36 + 6 * Math.sin(i / 40)]);
  const began = performance.now();
  const field = buildField(points, [path]);
  const built = performance.now() - began;
  const rgba = new Uint8ClampedArray(field.width * field.height * 4);
  const start = performance.now();
  for (let i = 0; i < 100; i++) paintField(field, (i * 0.47) % 48, rgba);
  const perPaint = (performance.now() - start) / 100;
  console.log(
    `${field.pixels.length} pixels: built in ${built.toFixed(0)} ms, painted in ${perPaint.toFixed(2)} ms`,
  );
  expect(perPaint).toBeLessThan(8);
});
