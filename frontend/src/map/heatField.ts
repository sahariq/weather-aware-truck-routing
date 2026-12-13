/**
 * The heatmap's maths, with no map or DOM in it so it can be tested.
 *
 * MapLibre's built-in heatmap layer draws point density: two mild points close together look
 * worse than one bad point alone. That would be wrong here, so we colour a small image instead,
 * where each pixel is the severity interpolated from the nearest checkpoints.
 *
 * The slow part (which checkpoints matter to which pixel) is done once per trip in `buildField`.
 * `paintField` then only does a little arithmetic per pixel, so it can run on every frame.
 */

import { RISK_LEVELS } from "../risk";
import type { Coordinate, HeatPoint } from "../types";

const LONG_SIDE_PIXELS = 360;
const NEIGHBOURS = 4;
const EARTH_MILES = 24_901;

export interface HeatField {
  width: number;
  height: number;
  /** Map corners for the image: top left, top right, bottom right, bottom left. */
  corners: [Coordinate, Coordinate, Coordinate, Coordinate];
  hours: number;
  pointCount: number;
  /** severity[hour * pointCount + point] */
  severity: Float32Array;
  /** For each coloured pixel: its index, how solid it is, and its neighbours with weights. */
  pixels: Uint32Array;
  opacity: Float32Array;
  neighbours: Uint16Array;
  weights: Float32Array;
}

// Web Mercator in the range 0 to 1, so the image lines up with the map.
const toX = (lon: number) => (lon + 180) / 360;
const toY = (lat: number) =>
  0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI);
const toLon = (x: number) => x * 360 - 180;
const toLat = (y: number) => (Math.atan(Math.exp((0.5 - y) * 2 * Math.PI)) * 360) / Math.PI - 90;

export function buildField(points: HeatPoint[], paths: Coordinate[][]): HeatField {
  const lines = paths.map((path) => path.map(([lon, lat]) => [toX(lon), toY(lat)]));
  const all = lines.flat();
  const xs = all.map((p) => p[0]);
  const ys = all.map((p) => p[1]);
  const [minX, maxX] = [min(xs), max(xs)];
  const [minY, maxY] = [min(ys), max(ys)];

  // The band is 4 to 30 miles either side of the road, wider on longer trips.
  const milesPerUnit = EARTH_MILES * Math.cos((toLat((minY + maxY) / 2) * Math.PI) / 180);
  const tripMiles = Math.hypot(maxX - minX, maxY - minY) * milesPerUnit;
  const reach = Math.min(30, Math.max(4, tripMiles * 0.06)) / milesPerUnit;

  const left = minX - reach;
  const top = minY - reach;
  const spanX = maxX - minX + 2 * reach;
  const spanY = maxY - minY + 2 * reach;
  const pixel = Math.max(spanX, spanY) / LONG_SIDE_PIXELS;
  const width = Math.max(2, Math.ceil(spanX / pixel));
  const height = Math.max(2, Math.ceil(spanY / pixel));

  const opacity = fadeFromRoad(lines, { left, top, pixel, width, height, reach });
  const pixels = Uint32Array.from(opacity.keys());
  const neighbours = new Uint16Array(pixels.length * NEIGHBOURS);
  const weights = new Float32Array(pixels.length * NEIGHBOURS);
  const pointXY = points.map((point) => [toX(point.lon), toY(point.lat)]);
  pixels.forEach((index, i) => {
    const x = left + ((index % width) + 0.5) * pixel;
    const y = top + (Math.floor(index / width) + 0.5) * pixel;
    nearest(x, y, pointXY).forEach(([point, weight], n) => {
      neighbours[i * NEIGHBOURS + n] = point;
      weights[i * NEIGHBOURS + n] = weight;
    });
  });

  const hours = points[0].severity.length;
  const severity = new Float32Array(hours * points.length);
  points.forEach((point, p) =>
    point.severity.forEach((value, hour) => (severity[hour * points.length + p] = value)),
  );
  const [west, east] = [toLon(left), toLon(left + width * pixel)];
  const [north, south] = [toLat(top), toLat(top + height * pixel)];
  return {
    width,
    height,
    corners: [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ],
    hours,
    pointCount: points.length,
    severity,
    pixels,
    opacity: Float32Array.from(opacity.values()),
    neighbours,
    weights,
  };
}

/** Colour `rgba` for an hour. Fractions blend two hours, which smooths the step between them. */
export function paintField(field: HeatField, hour: number, rgba: Uint8ClampedArray) {
  const { pointCount, severity, pixels, opacity, neighbours, weights } = field;
  const before = Math.floor(hour);
  const after = Math.min(before + 1, field.hours - 1);
  const blend = hour - before;
  const values = new Float32Array(pointCount);
  for (let p = 0; p < pointCount; p++) {
    const now = severity[before * pointCount + p];
    values[p] = now + (severity[after * pointCount + p] - now) * blend;
  }
  for (let i = 0; i < pixels.length; i++) {
    let value = 0;
    for (let n = i * NEIGHBOURS; n < (i + 1) * NEIGHBOURS; n++) {
      value += values[neighbours[n]] * weights[n];
    }
    const color = Math.min(Math.round((value / 4) * (PALETTE_SIZE - 1)), PALETTE_SIZE - 1) * 4;
    const target = pixels[i] * 4;
    rgba[target] = PALETTE[color];
    rgba[target + 1] = PALETTE[color + 1];
    rgba[target + 2] = PALETTE[color + 2];
    rgba[target + 3] = PALETTE[color + 3] * opacity[i];
  }
}

/** Pixel index to opacity: solid near a road, fading to nothing at `reach`. */
function fadeFromRoad(
  lines: number[][][],
  grid: { left: number; top: number; pixel: number; width: number; height: number; reach: number },
) {
  const { left, top, pixel, width, height, reach } = grid;
  const closest = new Map<number, number>();
  const radius = Math.ceil(reach / pixel);
  for (const line of lines) {
    for (const [x, y] of resample(line, reach / 4)) {
      const column = Math.floor((x - left) / pixel);
      const row = Math.floor((y - top) / pixel);
      for (let r = Math.max(0, row - radius); r <= Math.min(height - 1, row + radius); r++) {
        for (let c = Math.max(0, column - radius); c <= Math.min(width - 1, column + radius); c++) {
          const distance = Math.hypot(left + (c + 0.5) * pixel - x, top + (r + 0.5) * pixel - y);
          const index = r * width + c;
          if (distance < reach && distance < (closest.get(index) ?? Infinity)) {
            closest.set(index, distance);
          }
        }
      }
    }
  }
  for (const [index, distance] of closest) {
    const edge = Math.min(1, (1 - distance / reach) / 0.45);
    closest.set(index, edge * edge * (3 - 2 * edge));
  }
  return closest;
}

/** The nearest points and their weights, which add up to 1. Closer points count for more. */
function nearest(x: number, y: number, points: number[][]) {
  const ordered = points
    .map(([px, py], index): [number, number] => [index, Math.hypot(px - x, py - y)])
    .sort((a, b) => a[1] - b[1]);
  // Weights fall to zero at the first point left out, so there is no seam where the set changes.
  const limit = (ordered[NEIGHBOURS]?.[1] ?? ordered[ordered.length - 1][1] * 2) || 1;
  const chosen = ordered
    .slice(0, NEIGHBOURS)
    .map(([index, d]): [number, number] => [index, (Math.max(0, limit - d) / (limit * d + 1e-12)) ** 2]);
  const total = chosen.reduce((sum, [, weight]) => sum + weight, 0);
  if (!total) return [[ordered[0][0], 1]] as [number, number][];
  return chosen.map(([index, weight]): [number, number] => [index, weight / total]);
}

function resample(line: number[][], spacing: number) {
  const points = [line[0]];
  for (let i = 1; i < line.length; i++) {
    const [[ax, ay], [bx, by]] = [line[i - 1], line[i]];
    const steps = Math.ceil(Math.hypot(bx - ax, by - ay) / spacing);
    for (let s = 1; s <= steps; s++) {
      points.push([ax + ((bx - ax) * s) / steps, ay + ((by - ay) * s) / steps]);
    }
  }
  return points;
}

const min = (values: number[]) => values.reduce((a, b) => Math.min(a, b), Infinity);
const max = (values: number[]) => values.reduce((a, b) => Math.max(a, b), -Infinity);

const PALETTE_SIZE = 401; // one entry per 0.01 of severity
const PALETTE = buildPalette();

/**
 * Each level keeps its own colour, the same one the routes use, and gets more solid as the weather
 * worsens inside the level. Colours only mix in a thin strip below each limit.
 */
function buildPalette() {
  const palette = new Uint8ClampedArray(PALETTE_SIZE * 4);
  const rgb = RISK_LEVELS.map(({ color }) =>
    [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16)),
  );
  const solidity = [0.12, 0.5, 0.6, 0.66, 0.78];
  for (let i = 0; i < PALETTE_SIZE; i++) {
    const severity = i / 100;
    const level = Math.min(Math.floor(severity), 4);
    const next = Math.min(level + 1, 4);
    const progress = severity - level;
    const mix = Math.max(0, (progress - 0.8) / 0.2);
    const alpha = solidity[level] + (solidity[next] - solidity[level]) * progress * 0.85;
    for (let channel = 0; channel < 3; channel++) {
      palette[i * 4 + channel] =
        rgb[level][channel] + (rgb[next][channel] - rgb[level][channel]) * mix;
    }
    palette[i * 4 + 3] = alpha * 255;
  }
  return palette;
}
