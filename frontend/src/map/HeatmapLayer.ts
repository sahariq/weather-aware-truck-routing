import type { CanvasSource, Map as MapLibreMap } from "maplibre-gl";

import type { Coordinate, HeatPoint } from "../types";
import { buildField, paintField, type HeatField } from "./heatField";

const ID = "heat";
const EASE_MS = 140;

/** Draws the heatmap on a small canvas that the map stretches over the trip. */
export class HeatmapLayer {
  private readonly canvas = document.createElement("canvas");
  private readonly context: CanvasRenderingContext2D;
  private readonly field: HeatField;
  private readonly image: ImageData;
  private shown = 0;
  private frame = 0;

  constructor(
    private readonly map: MapLibreMap,
    points: HeatPoint[],
    paths: Coordinate[][],
    beforeLayer: string | undefined,
    hour: number,
  ) {
    const context = this.canvas.getContext("2d");
    if (!context) throw new Error("This browser cannot draw on a canvas");
    this.context = context;
    this.field = buildField(points, paths);
    this.canvas.width = this.field.width;
    this.canvas.height = this.field.height;
    this.image = this.context.createImageData(this.field.width, this.field.height);
    this.draw(hour);
    map.addSource(ID, {
      type: "canvas",
      canvas: this.canvas,
      coordinates: this.field.corners,
      animate: false,
    });
    map.addLayer(
      { id: ID, type: "raster", source: ID, paint: { "raster-fade-duration": 0 } },
      beforeLayer,
    );
  }

  /** Glide to an hour. Calling it again mid-glide simply changes the target. */
  setHour(hour: number) {
    cancelAnimationFrame(this.frame);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return this.update(hour);
    const from = this.shown;
    const began = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - began) / EASE_MS));
      this.update(from + (hour - from) * t);
      if (t < 1) this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }

  remove() {
    cancelAnimationFrame(this.frame);
    this.map.removeLayer(ID);
    this.map.removeSource(ID);
  }

  private update(hour: number) {
    this.draw(hour);
    // play() then pause() copies the canvas to the GPU once, instead of on every frame.
    const source = this.map.getSource(ID) as CanvasSource;
    source.play();
    source.pause();
  }

  private draw(hour: number) {
    paintField(this.field, hour, this.image.data);
    this.context.putImageData(this.image, 0, 0);
    this.shown = hour;
  }
}
