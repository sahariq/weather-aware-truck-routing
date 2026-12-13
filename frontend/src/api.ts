import type { Place, Plan, TripRequest } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    /** The form field to fix, when the problem is with one. */
    readonly field: string | null = null,
  ) {
    super(message);
  }
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError("Could not reach the planner. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (response.ok && body) return body as T;
  throw new ApiError(
    body?.error?.message ?? "The planner ran into a problem. Try again in a moment.",
    body?.error?.field ?? null,
  );
}

export async function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  const url = `/api/places?q=${encodeURIComponent(query)}`;
  return (await request<{ places: Place[] }>(url, { signal })).places;
}

/** The time zone and current clock time at a place, for labelling the departure field. */
export function localTimeAt({ lat, lon }: Place, signal: AbortSignal) {
  return request<{ timezone: string; now: string }>(`/api/local-time?lat=${lat}&lon=${lon}`, {
    signal,
  });
}

export function planTrip(trip: TripRequest, signal: AbortSignal) {
  return request<Plan>("/api/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(trip),
    signal,
  });
}
