import { RISK_LEVELS } from "../risk";
import type { Risk } from "../types";

/** A coloured letter and the level's name. */
export function RiskBadge({ risk }: { risk: Risk }) {
  const { name, letter, color, ink } = RISK_LEVELS[risk];
  return (
    <span className="badge">
      <span className="badge-letter" style={{ background: color, color: ink }} aria-hidden="true">
        {letter}
      </span>
      {name}
    </span>
  );
}
