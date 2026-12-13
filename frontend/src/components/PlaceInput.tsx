import { useEffect, useId, useState, type KeyboardEvent } from "react";

import { ApiError, searchPlaces } from "../api";
import type { Place } from "../types";

const PAUSE_BEFORE_SEARCH_MS = 300;

interface Props {
  label: string;
  name: string;
  value: Place | null;
  error?: string;
  onChange: (place: Place | null) => void;
}

interface Answer {
  query: string;
  places: Place[];
  status: string;
}

/** A text box that suggests places. Only a place picked from the list counts as an answer. */
export function PlaceInput({ label, name, value, error, onChange }: Props) {
  const id = useId();
  const [text, setText] = useState(value?.label ?? "");
  const [answer, setAnswer] = useState<Answer>({ query: "", places: [], status: "" });
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);

  const query = text.trim();
  useEffect(() => {
    if (value || query.length < 2) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setAnswer({ query, places: [], status: "Searching..." });
      try {
        const places = await searchPlaces(query, controller.signal);
        const status = places.length ? "" : "No places found. Try a city and state.";
        setAnswer({ query, places, status });
        setActive(0);
      } catch (problem) {
        if (controller.signal.aborted) return;
        const status = problem instanceof ApiError ? problem.message : "Search failed. Try again.";
        setAnswer({ query, places: [], status });
      }
    }, PAUSE_BEFORE_SEARCH_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, value]);

  // Ignore an answer to something the user has since changed.
  const { places, status } =
    !value && answer.query === query ? answer : { places: [], status: "" };

  const choose = (place: Place) => {
    setText(place.label);
    setOpen(false);
    onChange(place);
  };

  const expanded = open && places.length > 0;
  const onKeyDown = (event: KeyboardEvent) => {
    if (!expanded) return;
    if (event.key === "ArrowDown") setActive((active + 1) % places.length);
    else if (event.key === "ArrowUp") setActive((active - 1 + places.length) % places.length);
    else if (event.key === "Enter") choose(places[active]);
    else if (event.key === "Escape") setOpen(false);
    else return;
    event.preventDefault();
  };

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="combo">
        <input
          id={id}
          name={name}
          value={text}
          placeholder="City, address or ZIP"
          autoComplete="off"
          role="combobox"
          aria-expanded={expanded}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={expanded ? `${id}-${active}` : undefined}
          aria-invalid={Boolean(error)}
          aria-describedby={`${id}-note`}
          onChange={(event) => {
            setText(event.target.value);
            setOpen(true);
            if (value) onChange(null);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
        />
        <ul id={`${id}-list`} role="listbox" aria-label={label} hidden={!expanded}>
          {places.map((place, index) => (
            <li
              key={place.label}
              id={`${id}-${index}`}
              role="option"
              aria-selected={index === active}
              // Runs before the input loses focus, which would close the list.
              onMouseDown={(event) => {
                event.preventDefault();
                choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      </div>
      <p id={`${id}-note`} className={error ? "note note-error" : "note"} role="status">
        {error || (open && status)}
      </p>
    </div>
  );
}
