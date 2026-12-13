import type { ReactNode } from "react";

import { dayTime, duration, miles, roadNames } from "../format";
import { RISK_LEVELS } from "../risk";
import type { Plan, Route } from "../types";
import { RiskBadge } from "./RiskBadge";

interface Props {
  plan: Plan;
  selectedId: string;
  onSelect: (id: string) => void;
}

/** One column per route, one row per measure, in the order the measures are applied. */
export function RouteTable({ plan, selectedId, onSelect }: Props) {
  const { routes, recommendation } = plan;
  const beatenOn = (measure: string | null) =>
    recommendation.reasons
      .filter((reason) => measure && reason.decided_by === measure)
      .map((reason) => reason.route_id);
  const measures: [string, string | null, (route: Route) => ReactNode][] = [
    ["No Travel miles", "no_travel_miles", (r) => miles(r.miles_by_risk[4], 1)],
    ["Severe miles", "severe_miles", (r) => miles(r.miles_by_risk[3], 1)],
    ["High miles", "high_miles", (r) => miles(r.miles_by_risk[2], 1)],
    ["Average risk, 0 to 4", "average_risk", (r) => r.average_risk.toFixed(2)],
    ["Travel time", "travel_time", (r) => duration(r.minutes)],
    ["Worst risk", null, (r) => <RiskBadge risk={r.worst_risk} />],
    ["Distance", null, (r) => miles(r.distance_miles, 1)],
    ["Arrives", null, (r) => dayTime(r.arrival, r.arrival_timezone)],
  ];
  return (
    <section aria-labelledby="routes-title">
      <h2 id="routes-title">Routes compared</h2>
      <table className="route-table">
        <thead>
          <tr>
            <th scope="col">
              <span className="visually-hidden">Measure</span>
            </th>
            {routes.map((route) => (
              <th key={route.id} scope="col" data-selected={route.id === selectedId}>
                <button
                  type="button"
                  aria-pressed={route.id === selectedId}
                  onClick={() => onSelect(route.id)}
                >
                  <strong>Route {route.id}</strong>
                  <span>{roadNames(route.roads)}</span>
                  <RiskBar route={route} />
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {measures.map(([name, key, show]) => {
            const beaten = beatenOn(key);
            return (
              <tr key={name} className={beaten.length ? "decisive" : undefined}>
                <th scope="row">
                  {name}
                  {beaten.length > 0 && (
                    <span className="decided">
                      {routes[0].id} beats {beaten.join(" and ")}
                    </span>
                  )}
                </th>
                {routes.map((route) => (
                  <td key={route.id} data-selected={route.id === selectedId}>
                    {show(route)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">
        Compared from the top row down to Travel time. The first row that differs decides. Times
        are nonstop driving at car speeds, without fuel or rest stops.
      </p>
    </section>
  );
}

/** The route from start to end as a strip, so you can see where the bad stretches are. */
function RiskBar({ route }: { route: Route }) {
  return (
    <span className="risk-bar" aria-hidden="true">
      {route.checkpoints.map((stop) => (
        <span
          key={stop.mile}
          style={{ flexGrow: stop.covers_miles, background: RISK_LEVELS[stop.risk].color }}
        />
      ))}
    </span>
  );
}
