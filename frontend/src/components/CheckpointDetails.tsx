import { dateTime, miles } from "../format";
import type { Checkpoint } from "../types";
import { RiskBadge } from "./RiskBadge";

/** What the map popup shows for one checkpoint. */
export function CheckpointDetails({ stop }: { stop: Checkpoint }) {
  const conditions = [
    ["Wind", `${stop.wind_mph.toFixed(1)} mph`, stop.wind_risk],
    ["Rain", `${stop.rain_in_hr.toFixed(2)} in/hr`, stop.rain_risk],
    ["Snow", `${stop.snow_in_hr.toFixed(2)} in/hr`, stop.snow_risk],
  ] as const;
  return (
    <div className="details">
      <p className="details-title">
        Mile {stop.mile.toLocaleString("en-US")} <RiskBadge risk={stop.risk} />
      </p>
      <p>Truck arrives {dateTime(stop.eta, stop.timezone)}</p>
      <table>
        <tbody>
          {conditions.map(([name, value, risk]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{value}</td>
              <td>
                <RiskBadge risk={risk} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {stop.wind_raised_by_load && <p>Wind risk is raised one level for this load.</p>}
      <p className="muted">Speaks for the nearest {miles(stop.covers_miles, 1)} of road.</p>
    </div>
  );
}
