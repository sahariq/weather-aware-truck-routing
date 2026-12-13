import type { Coordinate, Route } from "../types";

/** Distance in miles. Flat-earth maths is accurate enough over the short hops used here. */
export function milesBetween(a: Coordinate, b: Coordinate) {
  const north = (b[1] - a[1]) * 69.09;
  const east = (b[0] - a[0]) * 69.09 * Math.cos(((a[1] + b[1]) / 2) * (Math.PI / 180));
  return Math.hypot(north, east);
}

export const routePath = (route: Route): Coordinate[] =>
  route.checkpoints.flatMap((checkpoint) => checkpoint.path);

/** The point `fraction` (0 to 1) of the way along a path. */
export function pointAlong(path: Coordinate[], fraction: number): Coordinate {
  const lengths = path.slice(1).map((point, i) => milesBetween(path[i], point));
  let remaining = fraction * lengths.reduce((sum, length) => sum + length, 0);
  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i] && lengths[i] > 0) {
      const t = remaining / lengths[i];
      const [a, b] = [path[i], path[i + 1]];
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    remaining -= lengths[i];
  }
  return path[path.length - 1];
}

/** How many miles the truck has driven at a moment (ms since 1970), from the checkpoint ETAs. */
export function mileAt(route: Route, moment: number) {
  const stops = route.checkpoints;
  const next = stops.findIndex((stop) => Date.parse(stop.eta) > moment);
  if (next === 0) return 0;
  if (next === -1) return route.distance_miles;
  const [a, b] = [stops[next - 1], stops[next]];
  const [from, to] = [Date.parse(a.eta), Date.parse(b.eta)];
  return a.mile + ((b.mile - a.mile) * (moment - from)) / (to - from);
}

/** Where to pin a route's label: the place farthest from all the other routes. */
export function labelPoint(route: Route, others: Route[]): Coordinate {
  const candidates = route.checkpoints.map(({ path }) => path[Math.floor(path.length / 2)]);
  const rivals = others.flatMap((other) =>
    other.checkpoints.map((checkpoint): Coordinate => [checkpoint.lon, checkpoint.lat]),
  );
  const clearance = (point: Coordinate) =>
    Math.min(...rivals.map((rival) => milesBetween(point, rival)));
  if (!rivals.length) return candidates[Math.floor(candidates.length / 2)];
  return candidates.reduce((best, point) => (clearance(point) > clearance(best) ? point : best));
}
