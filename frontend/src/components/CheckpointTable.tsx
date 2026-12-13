import { dayTime } from "../format";
import type { Route } from "../types";
import { RiskBadge } from "./RiskBadge";

interface Props {
  route: Route;
  openIndex: number | null;
  onOpen: (index: number) => void;
}

export function CheckpointTable({ route, openIndex, onOpen }: Props) {
  const raised = route.checkpoints.some((stop) => stop.wind_raised_by_load);
  return (
    <section aria-labelledby="checkpoints-title">
      <h2 id="checkpoints-title">Route {route.id} checkpoints</h2>
      <p className="muted">
        Weather at each one when the truck gets there. Times are local to the checkpoint.
      </p>
      <table className="checkpoint-table">
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">ETA</th>
            <th scope="col">Wind mph</th>
            <th scope="col">Rain in/hr</th>
            <th scope="col">Snow in/hr</th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((stop, index) => (
            <tr key={stop.mile} data-selected={index === openIndex}>
              <th scope="row">
                <button
                  type="button"
                  aria-label={`Show mile ${stop.mile} on the map`}
                  onClick={() => onOpen(index)}
                >
                  {stop.mile.toLocaleString("en-US")}
                </button>
              </th>
              <td className="eta">{dayTime(stop.eta, stop.timezone)}</td>
              <td>
                {stop.wind_mph.toFixed(1)}
                {stop.wind_raised_by_load && "*"}
              </td>
              <td>{stop.rain_in_hr.toFixed(2)}</td>
              <td>{stop.snow_in_hr.toFixed(2)}</td>
              <td>
                <RiskBadge risk={stop.risk} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {raised && <p className="muted">* Wind risk raised one level because of the load weight.</p>}
    </section>
  );
}
