import type { StyleSpecification } from "maplibre-gl";

const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";

const PLAIN_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "background", type: "background", paint: { "background-color": "#eceff1" } }],
};

/** The street map style. If it cannot load, a plain background keeps the routes usable. */
export async function loadBasemap(): Promise<{ style: StyleSpecification; available: boolean }> {
  try {
    const response = await fetch(STYLE_URL, { signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw new Error(`Map style returned ${response.status}`);
    return { style: await response.json(), available: true };
  } catch {
    return { style: PLAIN_STYLE, available: false };
  }
}
