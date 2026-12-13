/** "Mon, Dec 14, 2:05 PM CST", always in the given place's own time zone. */
export function dateTime(moment: string | number, timeZone: string) {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
    timeZoneName: "short",
  }).format(new Date(moment));
}

/** "Mon 2:05 PM CST", for tables where the date would be noise. */
export function dayTime(moment: string | number, timeZone: string) {
  const text = new Intl.DateTimeFormat("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
    timeZoneName: "short",
  }).format(new Date(moment));
  return text.replace(",", "");
}

export function duration(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

export const miles = (value: number, digits = 0) =>
  `${value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })} mi`;

export const pounds = (value: number) => `${value.toLocaleString("en-US")} lb`;

/** OpenStreetMap writes "I 80"; road signs and drivers write "I-80". */
export const roadNames = (roads: string[]) =>
  roads.map((road) => road.replace(/^([A-Z]{1,3}) (\d)/, "$1-$2")).join(", ");
