import type { ExpressionSpecification, GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";

import { RISK_LEVELS } from "../risk";
import type { Plan } from "../types";

/** Layers a click can land on. Every feature in them carries `route` and, for dots, `index`. */
export const CLICKABLE = ["stops-selected", "stops-other", "line-selected", "line-other"];

const riskColor: ExpressionSpecification = [
  "match",
  ["get", "risk"],
  ...RISK_LEVELS.slice(1).flatMap(({ color }, i) => [i + 1, color]),
  RISK_LEVELS[0].color,
] as unknown as ExpressionSpecification;

/** Add empty route and checkpoint layers. Data and selection are set separately. */
export function addTripLayers(map: MapLibreMap, hasLabels: boolean) {
  const empty = { type: "FeatureCollection", features: [] } as const;
  map.addSource("lines", { type: "geojson", data: empty });
  map.addSource("stops", { type: "geojson", data: empty });
  const round = { "line-cap": "round", "line-join": "round" } as const;

  for (const [group, casing, width] of [
    ["other", 6, 3],
    ["selected", 11, 6],
  ] as const) {
    map.addLayer({
      id: `casing-${group}`,
      type: "line",
      source: "lines",
      layout: round,
      paint: {
        "line-color": group === "selected" ? "#17212b" : "#ffffff",
        "line-width": casing,
      },
    });
    map.addLayer({
      id: `line-${group}`,
      type: "line",
      source: "lines",
      layout: round,
      paint: { "line-color": riskColor, "line-width": width },
    });
    // Dots grow with risk, so a bad stretch stands out without relying on colour.
    const size = group === "selected" ? 5 : 2.5;
    map.addLayer({
      id: `stops-${group}`,
      type: "circle",
      source: "stops",
      layout: { "circle-sort-key": ["get", "risk"] },
      paint: {
        "circle-color": riskColor,
        "circle-radius": ["+", size, ["*", ["get", "risk"], group === "selected" ? 1.2 : 0.6]],
        "circle-stroke-color": group === "selected" ? "#17212b" : "#ffffff",
        "circle-stroke-width": 1.5,
      },
    });
  }
  if (!hasLabels) return;
  map.addLayer({
    id: "letters",
    type: "symbol",
    source: "stops",
    filter: [">", ["get", "risk"], 0],
    layout: {
      "text-field": ["slice", "LMHSN", ["get", "risk"], ["+", ["get", "risk"], 1]],
      "text-font": ["Noto Sans Bold"],
      "text-size": 11,
      "symbol-sort-key": ["-", 0, ["get", "risk"]],
    },
    paint: {
      "text-color": ["match", ["get", "risk"], [3, 4], "#ffffff", "#17212b"],
    },
  });
}

export function setTripData(map: MapLibreMap, plan: Plan) {
  const stops = plan.routes.flatMap((route) =>
    route.checkpoints.map((checkpoint, index) => ({ route: route.id, index, ...checkpoint })),
  );
  map.getSource<GeoJSONSource>("lines")?.setData({
    type: "FeatureCollection",
    features: stops.map(({ route, risk, path }) => ({
      type: "Feature",
      properties: { route, risk },
      geometry: { type: "LineString", coordinates: path },
    })),
  });
  map.getSource<GeoJSONSource>("stops")?.setData({
    type: "FeatureCollection",
    features: stops.map(({ route, index, risk, lon, lat }) => ({
      type: "Feature",
      properties: { route, index, risk },
      geometry: { type: "Point", coordinates: [lon, lat] },
    })),
  });
}

export function setSelectedRoute(map: MapLibreMap, routeId: string) {
  for (const layer of ["casing", "line", "stops"]) {
    map.setFilter(`${layer}-selected`, ["==", ["get", "route"], routeId]);
    map.setFilter(`${layer}-other`, ["!=", ["get", "route"], routeId]);
  }
  if (map.getLayer("letters")) {
    map.setFilter("letters", [
      "all",
      [">", ["get", "risk"], 0],
      ["==", ["get", "route"], routeId],
    ]);
  }
}
