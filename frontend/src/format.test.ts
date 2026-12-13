import { expect, test } from "vitest";

import { dateTime, dayTime, duration, roadNames } from "./format";

test("one moment reads differently in each place's time zone", () => {
  const moment = "2026-12-14T20:05:00+00:00";
  expect(dateTime(moment, "America/Chicago")).toBe("Mon, Dec 14, 2:05 PM CST");
  expect(dayTime(moment, "America/Denver")).toBe("Mon 1:05 PM MST");
  expect(dayTime("2026-07-14T20:05:00+00:00", "America/Chicago")).toBe("Tue 3:05 PM CDT");
});

test("durations and road names", () => {
  expect(duration(1066)).toBe("17 h 46 min");
  expect(duration(120)).toBe("2 h");
  expect(duration(45)).toBe("45 min");
  expect(roadNames(["I 80", "US 36", "Main Street"])).toBe("I-80, US-36, Main Street");
});
