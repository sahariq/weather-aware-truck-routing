import type { Risk } from "./types";

/** How each level looks. The letter means colour is never the only signal. */
export const RISK_LEVELS = [
  { name: "Low", letter: "L", color: "#2c7f78", ink: "#ffffff" },
  { name: "Moderate", letter: "M", color: "#f2c230", ink: "#17212b" },
  { name: "High", letter: "H", color: "#e9730c", ink: "#17212b" },
  { name: "Severe", letter: "S", color: "#c4122f", ink: "#ffffff" },
  { name: "No Travel", letter: "N", color: "#4b1560", ink: "#ffffff" },
] as const;

export const riskName = (risk: Risk) => RISK_LEVELS[risk].name;

/** A heatmap severity such as 2.4 belongs to the level of its whole part. */
export const riskOfSeverity = (severity: number) => Math.min(Math.floor(severity), 4) as Risk;
