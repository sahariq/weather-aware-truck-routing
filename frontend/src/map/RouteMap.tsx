import { LngLatBounds, Map as MapLibreMap, Marker, NavigationControl, Popup, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { memo, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { CheckpointDetails } from "../components/CheckpointDetails";
import { duration } from "../format";
import { RISK_LEVELS } from "../risk";
import type { Coordinate, Plan } from "../types";
import { loadBasemap } from "./basemap";
import { labelPoint, mileAt, pointAlong, routePath } from "./geometry";
import { HeatmapLayer } from "./HeatmapLayer";
import { addTripLayers, CLICKABLE, setSelectedRoute, setTripData } from "./layers";

setWorkerUrl(workerUrl);

const CREDITS =
  'Routes <a href="https://project-osrm.org" target="_blank" rel="noreferrer">OSRM</a> | ' +
  'Weather <a href="https://open-meteo.com" target="_blank" rel="noreferrer">Open-Meteo</a> (CC BY 4.0)';
// The street map credits OpenStreetMap itself. Without it the route lines still need the credit.
const MAP_DATA_CREDIT =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>';

interface Props {
  plan: Plan | null;
  selectedId: string | null;
  checkpoint: number | null;
  hour: number;
  onSelectRoute: (id: string) => void;
  onSelectCheckpoint: (index: number | null) => void;
}

export const RouteMap = memo(function RouteMap(props: Props) {
  const { plan, selectedId, checkpoint, hour, onSelectRoute, onSelectCheckpoint } = props;
  const container = useRef<HTMLDivElement>(null);
  const heat = useRef<HeatmapLayer | null>(null);
  const truck = useRef<Marker | null>(null);
  const latestHour = useRef(hour);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [notice, setNotice] = useState("");
  const [popupNode, setPopupNode] = useState<HTMLElement | null>(null);

  const selected = plan?.routes.find((route) => route.id === selectedId) ?? null;

  // Create the map once.
  useEffect(() => {
    let created: MapLibreMap | undefined;
    let cancelled = false;
    loadBasemap().then(({ style, available }) => {
      if (cancelled || !container.current) return;
      let instance: MapLibreMap;
      if (!available) setNotice("The street map could not load. Routes and weather still work.");
      try {
        instance = new MapLibreMap({
          container: container.current,
          style,
          center: [-96, 39],
          zoom: 3.2,
          attributionControl: { compact: true, customAttribution: available ? CREDITS : [CREDITS, MAP_DATA_CREDIT] },
          dragRotate: false,
          pitchWithRotate: false,
        });
      } catch {
        setNotice("This browser cannot draw the map. The route details are still listed.");
        return;
      }
      created = instance;
      instance.touchZoomRotate.disableRotation();
      instance.addControl(new NavigationControl({ showCompass: false }), "top-right");
      instance.once("load", () => {
        addTripLayers(instance, available);
        foldCreditsOnSmallMaps(instance);
        setMap(instance);
      });
    });
    return () => {
      cancelled = true;
      created?.remove();
      setMap(null);
    };
  }, []);

  // Draw a new plan: routes, checkpoints, heatmap, and the start and end pins.
  useEffect(() => {
    if (!map || !plan) return;
    setTripData(map, plan);
    const paths = plan.routes.map(routePath);
    heat.current = new HeatmapLayer(
      map,
      plan.heatmap.points,
      paths,
      firstLabelLayer(map),
      latestHour.current,
    );
    const pins = [pin("Start", plan.origin), pin("End", plan.destination)];
    pins.forEach((marker) => marker.addTo(map));
    const bounds = new LngLatBounds();
    paths.flat().forEach((point) => bounds.extend(point));
    // On a phone the credits take two lines, and the zoom buttons sit top right,
    // so keep the start and end markers clear of both.
    const isNarrow = map.getContainer().clientWidth < 600;
    const padding = isNarrow ? { top: 36, right: 68, bottom: 90, left: 36 } : 70;
    map.fitBounds(bounds, { padding, duration: 0 });
    return () => {
      heat.current?.remove();
      heat.current = null;
      pins.forEach((marker) => marker.remove());
    };
  }, [map, plan]);

  // Highlight the selected route and label all of them.
  useEffect(() => {
    if (!map || !plan || !selectedId) return;
    setSelectedRoute(map, selectedId);
    const labels = plan.routes.map((route) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "route-label";
      button.setAttribute("aria-pressed", String(route.id === selectedId));
      const { name, letter, color, ink } = RISK_LEVELS[route.worst_risk];
      const badge = document.createElement("span");
      badge.className = "badge-letter";
      badge.textContent = letter;
      badge.style.cssText = `background:${color};color:${ink}`;
      badge.setAttribute("aria-hidden", "true");
      const spoken = document.createElement("span");
      spoken.className = "visually-hidden";
      spoken.textContent = `, worst risk ${name}`;
      button.append(`${route.id}: ${duration(route.minutes)}`, badge, spoken);
      button.title = `Worst risk ${name}`;
      button.addEventListener("click", (event) => {
        event.stopPropagation();
        onSelectRoute(route.id);
      });
      const others = plan.routes.filter((other) => other !== route);
      return new Marker({ element: button, anchor: "bottom", offset: [0, -10] })
        .setLngLat(labelPoint(route, others))
        .addTo(map);
    });
    return () => labels.forEach((marker) => marker.remove());
  }, [map, plan, selectedId, onSelectRoute]);

  // Clicking a checkpoint opens it, and clicking a line selects that route.
  useEffect(() => {
    if (!map || !plan) return;
    const hit = (point: { x: number; y: number }) =>
      map.queryRenderedFeatures(
        [
          [point.x - 6, point.y - 6],
          [point.x + 6, point.y + 6],
        ],
        { layers: CLICKABLE },
      )[0];
    const click = map.on("click", (event) => {
      const feature = hit(event.point);
      if (!feature) return;
      onSelectRoute(feature.properties.route);
      if (feature.properties.index !== undefined) onSelectCheckpoint(feature.properties.index);
    });
    const hover = map.on("mousemove", (event) => {
      map.getCanvas().style.cursor = hit(event.point) ? "pointer" : "";
    });
    return () => {
      click.unsubscribe();
      hover.unsubscribe();
    };
  }, [map, plan, onSelectRoute, onSelectCheckpoint]);

  // Show the open checkpoint's details.
  useEffect(() => {
    const stop = checkpoint === null ? null : selected?.checkpoints[checkpoint];
    if (!map || !stop) return;
    const node = document.createElement("div");
    const popup = new Popup({ anchor: "bottom", offset: 12, maxWidth: "260px", focusAfterOpen: false })
      .setLngLat([stop.lon, stop.lat])
      .setDOMContent(node)
      .addTo(map);
    setPopupNode(node);
    let replaced = false;
    popup.on("close", () => {
      if (!replaced) onSelectCheckpoint(null);
    });
    // Place the checkpoint below the middle, so its details fit above it even on a short map.
    map.easeTo({ center: [stop.lon, stop.lat], offset: [0, 100], duration: 300 });
    return () => {
      replaced = true;
      popup.remove();
      setPopupNode(null);
    };
  }, [map, selected, checkpoint, onSelectCheckpoint]);

  // The slider: recolour the heatmap, and move the truck to where it would be at that hour.
  useEffect(() => {
    latestHour.current = hour;
    heat.current?.setHour(hour);
  }, [hour]);

  useEffect(() => {
    if (!map || !plan || !selected) return;
    const moment = Date.parse(plan.departure) + hour * 3_600_000;
    const fraction = mileAt(selected, moment) / selected.distance_miles;
    const position = pointAlong(routePath(selected), fraction);
    truck.current ??= new Marker({ element: truckIcon() });
    truck.current.setLngLat(position).addTo(map);
  }, [map, plan, selected, hour]);

  const openStop = checkpoint === null ? null : selected?.checkpoints[checkpoint];
  return (
    <div className="map">
      <div ref={container} className="map-canvas" role="region" aria-label="Route map" />
      {notice && (
        <p className="map-notice" role="status">
          {notice}
        </p>
      )}
      {popupNode && openStop && createPortal(<CheckpointDetails stop={openStop} />, popupNode)}
    </div>
  );
});

/** The heatmap goes under the basemap's place names so they stay readable. */
function firstLabelLayer(map: MapLibreMap) {
  const layers = map.getStyle().layers;
  return layers.find((layer) => layer.type === "symbol")?.id ?? "casing-other";
}

function pin(text: string, place: { lon: number; lat: number }) {
  const element = document.createElement("div");
  element.className = "pin";
  element.textContent = text;
  const position: Coordinate = [place.lon, place.lat];
  return new Marker({ element, anchor: "top", offset: [0, 10] }).setLngLat(position);
}

/** On a phone the open credits cover a third of the map, so fold them into their button. */
function foldCreditsOnSmallMaps(map: MapLibreMap) {
  if (map.getContainer().clientWidth >= 600) return;
  const credits = map.getContainer().querySelector(".maplibregl-ctrl-attrib");
  setTimeout(() => credits?.classList.remove("maplibregl-compact-show"), 6000);
}

function truckIcon() {
  const element = document.createElement("div");
  element.className = "truck";
  element.setAttribute("role", "img");
  element.setAttribute("aria-label", "Truck position at the slider's hour");
  element.innerHTML =
    '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" ' +
    'd="M2 6h12v10h-1.2a2.8 2.8 0 0 0-5.6 0H2zM15 9h4l3 4v3h-1.2a2.8 2.8 0 0 0-5.5 0H15z"/>' +
    '<circle cx="10" cy="17" r="2" fill="currentColor"/><circle cx="18" cy="17" r="2" fill="currentColor"/></svg>';
  return element;
}
