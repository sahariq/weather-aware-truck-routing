import { duration, miles, roadNames } from "../format";
import type { Plan } from "../types";

/** The answer first: which route to take, or not to travel, and why. */
export function Verdict({ plan }: { plan: Plan }) {
  const { recommendation, routes } = plan;
  const best = routes[0];
  const stop = recommendation.do_not_travel;
  return (
    <section className={stop ? "verdict verdict-stop" : "verdict"} aria-labelledby="verdict-title">
      <h2 id="verdict-title">{stop ? "Do not travel" : `Take Route ${best.id}`}</h2>
      {stop ? (
        <p>
          Every route found crosses No Travel weather at the time the truck would reach it. Choose
          another departure time.
          {routes.length > 1 && ` Route ${best.id} is listed first only because it ranks best.`}
        </p>
      ) : (
        <p>
          By {roadNames(best.roads)}. {duration(best.minutes)}, {miles(best.distance_miles)}.
        </p>
      )}
      <ul>
        {recommendation.reasons.map((reason) => (
          <li key={reason.route_id}>{reason.text}</li>
        ))}
        {recommendation.tradeoff && <li>{recommendation.tradeoff}</li>}
      </ul>
      {routes.length < plan.routes_wanted && (
        <p className="alert" role="status">
          Only {routes.length === 1 ? "one sensible route was" : "two sensible routes were"} found
          for this trip. The other roads we tried were near copies, doubled back, took over 1.5 times as long, or could not be checked.
        </p>
      )}
    </section>
  );
}
