// The shapes returned by the Django API. See backend/planner/plan.py.

/** 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel. */
export type Risk = 0 | 1 | 2 | 3 | 4;
export type Coordinate = [lon: number, lat: number];

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface Checkpoint {
  mile: number;
  lon: number;
  lat: number;
  eta: string;
  timezone: string;
  covers_miles: number;
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  wind_risk: Risk;
  rain_risk: Risk;
  snow_risk: Risk;
  wind_raised_by_load: boolean;
  risk: Risk;
  /** Position of this checkpoint's forecast in `heatmap.points`. */
  weather_index: number;
  /** The stretch of road this checkpoint speaks for. */
  path: Coordinate[];
}

export interface Route {
  id: string;
  roads: string[];
  distance_miles: number;
  minutes: number;
  arrival: string;
  arrival_timezone: string;
  /** Miles at each risk level, indexed by Risk. */
  miles_by_risk: number[];
  average_risk: number;
  worst_risk: Risk;
  checkpoints: Checkpoint[];
}

export interface HeatPoint {
  lon: number;
  lat: number;
  /** One value per hour from departure. The whole part is the Risk level. */
  severity: number[];
}

export interface Plan {
  origin: Place;
  destination: Place;
  departure: string;
  timezone: string;
  load_lb: number;
  interval_miles: number;
  /** Best first. */
  routes: Route[];
  routes_wanted: number;
  recommendation: {
    route_id: string;
    do_not_travel: boolean;
    reasons: { route_id: string; decided_by: string | null; text: string }[];
    tradeoff: string | null;
  };
  heatmap: { hours: number; points: HeatPoint[] };
}

export interface TripRequest {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_miles: number;
}
