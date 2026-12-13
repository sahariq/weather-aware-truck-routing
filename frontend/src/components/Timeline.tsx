import { dateTime } from "../format";
import { mileAt } from "../map/geometry";
import { RISK_LEVELS, riskName, riskOfSeverity } from "../risk";
import type { Plan, Route } from "../types";

interface Props {
  plan: Plan;
  route: Route;
  hour: number;
  onHourChange: (hour: number) => void;
}

/** The 0 to 48 hour slider, with words that separate it from the route's own risk. */
export function Timeline({ plan, route, hour, onHourChange }: Props) {
  const moment = Date.parse(plan.departure) + hour * 3_600_000;
  const when = dateTime(moment, plan.timezone);
  const worst = worstAt(plan, route, hour);
  const mile = mileAt(route, moment);
  const truck =
    mile >= route.distance_miles
      ? "has arrived"
      : `is near mile ${Math.round(mile).toLocaleString("en-US")}`;
  const summary = `Worst on Route ${route.id} at this hour: ${riskName(riskOfSeverity(worst.severity))}${
    worst.severity >= 1 ? ` near mile ${worst.mile.toLocaleString("en-US")}` : ""
  }. The truck ${truck}.`;

  return (
    <section className="timeline" aria-label="Weather map time">
      <div className="timeline-head">
        <label htmlFor="hour">
          Weather map at <output htmlFor="hour">+{hour} h</output> <span>{when}</span>
        </label>
        <p>{summary}</p>
      </div>
      <input
        id="hour"
        type="range"
        min={0}
        max={plan.heatmap.hours}
        step={1}
        value={hour}
        aria-valuetext={`${hour} hours after departure, ${when}`}
        onChange={(event) => onHourChange(Number(event.target.value))}
      />
      <div className="ticks" aria-hidden="true">
        {[0, 12, 24, 36, 48].map((tick) => (
          <span key={tick}>{tick ? `+${tick} h` : "Departure"}</span>
        ))}
      </div>
      <div className="key">
        <ul aria-label="Risk colours">
          {RISK_LEVELS.map(({ name, letter, color, ink }) => (
            <li key={name}>
              <span className="badge-letter" style={{ background: color, color: ink }}>
                {letter}
              </span>
              {name}
            </li>
          ))}
        </ul>
        <p>
          <strong>Shading</strong> is the weather everywhere at the slider's hour.{" "}
          <strong>Route lines</strong> are the weather when the truck reaches each stretch, so they
          do not change with the slider.
        </p>
      </div>
    </section>
  );
}

function worstAt(plan: Plan, route: Route, hour: number) {
  return route.checkpoints
    .map((stop) => ({
      mile: stop.mile,
      severity: plan.heatmap.points[stop.weather_index].severity[hour],
    }))
    .reduce((worst, stop) => (stop.severity > worst.severity ? stop : worst));
}
