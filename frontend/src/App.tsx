import { useCallback, useMemo, useRef, useState } from "react";

import { ApiError, planTrip } from "./api";
import { CheckpointTable } from "./components/CheckpointTable";
import { RouteTable } from "./components/RouteTable";
import { Timeline } from "./components/Timeline";
import { TripForm, type FormProblem } from "./components/TripForm";
import { Verdict } from "./components/Verdict";
import { dateTime, pounds } from "./format";
import { RouteMap } from "./map/RouteMap";
import type { Plan, TripRequest } from "./types";

/** The highlighted route and, if one is open, the position of its checkpoint. */
interface Selection {
  routeId: string | null;
  checkpoint: number | null;
}

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<FormProblem | null>(null);
  const [editing, setEditing] = useState(true);
  const [selection, setSelection] = useState<Selection>({ routeId: null, checkpoint: null });
  const [hour, setHour] = useState(0);
  const request = useRef<AbortController | null>(null);
  const verdict = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLElement>(null);

  const submit = async (trip: TripRequest) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setProblem(null);
    try {
      const next = await planTrip(trip, controller.signal);
      setPlan(next);
      setSelection({ routeId: next.recommendation.route_id, checkpoint: null });
      setHour(0);
      setEditing(false);
      requestAnimationFrame(() => verdict.current?.focus());
    } catch (error) {
      if (controller.signal.aborted) return;
      const known = error instanceof ApiError;
      setProblem({
        message: known ? error.message : "Something went wrong. Try again.",
        field: known ? error.field : null,
      });
    } finally {
      if (request.current === controller) setBusy(false);
    }
  };

  // Stable functions, so dragging the slider does not redraw the route table or re-label the map.
  const selectRoute = useCallback((routeId: string) => {
    setSelection((now) => (now.routeId === routeId ? now : { routeId, checkpoint: null }));
  }, []);
  const openCheckpoint = useCallback((checkpoint: number | null) => {
    setSelection((now) => ({ ...now, checkpoint }));
  }, []);
  const openFromTable = useCallback(
    (checkpoint: number) => {
      openCheckpoint(checkpoint);
      stage.current?.scrollIntoView({ block: "nearest" }); // on a phone the map is off screen
    },
    [openCheckpoint],
  );

  const { routeId, checkpoint } = selection;
  const route = plan?.routes.find(({ id }) => id === routeId) ?? null;
  const details = useMemo(
    () =>
      plan &&
      route && (
        <>
          <RouteTable plan={plan} selectedId={route.id} onSelect={selectRoute} />
          <CheckpointTable route={route} openIndex={checkpoint} onOpen={openFromTable} />
        </>
      ),
    [plan, route, checkpoint, selectRoute, openFromTable],
  );

  return (
    <div className={plan ? "app has-plan" : "app"}>
      <header className="trip">
        <h1>Truck route weather planner</h1>
        {plan && !editing && (
          <div className="trip-summary">
            <p>
              <strong>
                {plan.origin.label} to {plan.destination.label}
              </strong>
              <br />
              Leaves {dateTime(plan.departure, plan.timezone)}. {pounds(plan.load_lb)}. Checked
              every {plan.interval_miles} miles.
            </p>
            <button type="button" onClick={() => setEditing(true)}>
              Change trip
            </button>
          </div>
        )}
        {/* Hidden rather than removed, so the answers are still there when changing the trip. */}
        <div hidden={!editing}>
          <TripForm busy={busy} problem={problem} onSubmit={submit} />
        </div>
        <div ref={verdict} tabIndex={-1} className="verdict-slot">
          {plan && <Verdict plan={plan} />}
        </div>
      </header>

      <main ref={stage} className="stage" aria-busy={busy}>
        <RouteMap
          plan={plan}
          selectedId={routeId}
          checkpoint={checkpoint}
          hour={hour}
          onSelectRoute={selectRoute}
          onSelectCheckpoint={openCheckpoint}
        />
        {plan && route ? (
          <Timeline plan={plan} route={route} hour={hour} onHourChange={setHour} />
        ) : (
          <p className="empty">
            Enter a trip to compare three routes by wind, rain and snow at the time your truck
            reaches each stretch of road.
          </p>
        )}
      </main>

      {details && <div className="results">{details}</div>}
    </div>
  );
}
