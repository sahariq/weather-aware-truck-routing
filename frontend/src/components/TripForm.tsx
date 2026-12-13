import { useEffect, useRef, useState, type FormEvent } from "react";

import { localTimeAt } from "../api";
import { dayTime } from "../format";
import type { Place, TripRequest } from "../types";
import { PlaceInput } from "./PlaceInput";

export interface FormProblem {
  message: string;
  field: string | null;
}

/** What the clock said at an origin when it was picked. */
interface OriginClock {
  origin: Place;
  text: string;
}

interface Props {
  busy: boolean;
  problem: FormProblem | null;
  onSubmit: (trip: TripRequest) => void;
}

export function TripForm({ busy, problem, onSubmit }: Props) {
  const form = useRef<HTMLFormElement>(null);
  const [origin, setOrigin] = useState<Place | null>(null);
  const [destination, setDestination] = useState<Place | null>(null);
  const [departure, setDeparture] = useState("");
  const departureEdited = useRef(false);
  const [load, setLoad] = useState("");
  const [interval, setInterval] = useState(25);
  const [clock, setClock] = useState<OriginClock | null>(null);
  const [missing, setMissing] = useState<Record<string, string>>({});

  // The departure time means local time at the origin, so look up that clock and say so.
  useEffect(() => {
    if (!origin) return;
    const controller = new AbortController();
    localTimeAt(origin, controller.signal)
      .then(({ timezone, now }) => {
        setClock({ origin, text: dayTime(Date.now(), timezone) });
        setDeparture((typed) => (departureEdited.current ? typed : nextFullHour(now)));
      })
      .catch(() => {}); // Only a convenience: the server still checks the time when planning.
    return () => controller.abort();
  }, [origin]);

  const errors: Record<string, string> = { ...missing };
  if (problem?.field) errors[problem.field] = problem.message;

  // Take the user to the first field that needs fixing.
  useEffect(() => {
    if (!problem?.field) return;
    form.current?.querySelector<HTMLElement>(`[name="${problem.field}"]`)?.focus();
  }, [problem]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const pounds = Number(load);
    const found: Record<string, string> = {};
    if (!origin) found.origin = "Pick the origin from the list.";
    if (!destination) found.destination = "Pick the destination from the list.";
    if (!departure) found.departure = "Enter a departure date and time.";
    if (load === "" || !Number.isInteger(pounds) || pounds < 0 || pounds > 200_000) {
      found.load_lb = "Enter a whole number from 0 to 200,000.";
    }
    setMissing(found);
    const first = Object.keys(found)[0];
    if (first) form.current?.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
    if (first || !origin || !destination) return;
    onSubmit({ origin, destination, departure, load_lb: pounds, interval_miles: interval });
  };

  return (
    <form ref={form} className="trip-form" onSubmit={submit} noValidate>
      <PlaceInput
        label="Origin"
        name="origin"
        value={origin}
        error={errors.origin}
        onChange={setOrigin}
      />
      <PlaceInput
        label="Destination"
        name="destination"
        value={destination}
        error={errors.destination}
        onChange={setDestination}
      />
      <div className="field-row">
        <div className="field">
          <label htmlFor="departure">Departure, local to origin</label>
          <input
            id="departure"
            name="departure"
            type="datetime-local"
            value={departure}
            aria-invalid={Boolean(errors.departure)}
            aria-describedby="departure-note"
            onChange={(event) => {
              setDeparture(event.target.value);
              departureEdited.current = true;
            }}
          />
          <p id="departure-note" className={errors.departure ? "note note-error" : "note"}>
            {errors.departure ?? (clock?.origin === origin && clock && `Now ${clock.text} there`)}
          </p>
        </div>
        <div className="field field-load">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            name="load_lb"
            type="number"
            inputMode="numeric"
            min={0}
            max={200000}
            placeholder="35000"
            value={load}
            aria-invalid={Boolean(errors.load_lb)}
            aria-describedby="load-note"
            onChange={(event) => setLoad(event.target.value)}
          />
          <p id="load-note" className={errors.load_lb ? "note note-error" : "note"}>
            {errors.load_lb}
          </p>
        </div>
      </div>
      <fieldset aria-describedby="interval-note">
        <legend>Check weather every</legend>
        <div className="segments">
          {[10, 25, 50].map((miles) => (
            <label key={miles}>
              <input
                type="radio"
                name="interval_miles"
                value={miles}
                checked={interval === miles}
                onChange={() => setInterval(miles)}
              />
              <span>{miles} miles</span>
            </label>
          ))}
        </div>
        <p id="interval-note" className="note note-error">
          {errors.interval_miles}
        </p>
      </fieldset>
      {problem && !problem.field && (
        <p className="alert" role="alert">
          {problem.message}
        </p>
      )}
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Planning..." : "Compare routes"}
      </button>
      <p className="note" role="status">
        {busy && "Finding three routes and checking the forecast. This usually takes 5 to 20 seconds."}
      </p>
    </form>
  );
}

/** "2026-12-14T10:37" becomes "2026-12-14T11:00". Plain clock arithmetic, so UTC is safe here. */
function nextFullHour(clock: string) {
  const time = new Date(`${clock}Z`);
  time.setUTCHours(time.getUTCHours() + 1, 0);
  return time.toISOString().slice(0, 16);
}
