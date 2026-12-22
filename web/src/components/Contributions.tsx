import type { S } from "../api/client";

const fmt = (c: S["Contribution"]) => {
  if (c.unit === "CZK") return `${Math.round(c.value).toLocaleString("en-GB")} CZK`;
  if (c.unit === "share") return `${(c.value * 100).toFixed(0)}%`;
  if (c.unit === "yes/no") return c.value >= 0.5 ? "Yes" : "No";
  return `${Math.round(c.value * 10) / 10} ${c.unit === "count" ? "" : c.unit}`.trim();
};

/** The score, feature by feature: bars to the right raised the risk, bars to the left lowered it. */
export function Contributions({ score }: { score: S["Score"] }) {
  const max = Math.max(...score.contributions.map((c) => Math.abs(c.log_odds)), 0.01);
  return (
    <div className="contrib" role="table" aria-label="What moved this score">
      <div role="row" style={{ display: "contents" }}>
        <span className="head" role="columnheader">Input and value</span>
        <span className="head" role="columnheader" style={{ textAlign: "right" }}>Lowers risk</span>
        <span className="head" role="columnheader">Raises risk</span>
        <span className="head val" role="columnheader" style={{ textAlign: "right" }}>Points</span>
      </div>
      {score.contributions.map((c) => {
        const w = `${(Math.abs(c.log_odds) / max) * 100}%`;
        return (
          <div key={c.feature} role="row" style={{ display: "contents" }}>
            <span role="cell">
              {c.label}: <strong>{fmt(c)}</strong>
              {c.imputed && <span className="muted"> (typical)</span>}
              {c.capped && <span className="risk"> (you entered {Math.round(c.given * 100) / 100}; capped to the highest value the model was trained on)</span>}
            </span>
            <span role="cell" className="bar-cell left">{c.log_odds < 0 && <span className="bar down" style={{ width: w }} />}</span>
            <span role="cell" className="bar-cell">{c.log_odds > 0 && <span className="bar up" style={{ width: w }} />}</span>
            <span role="cell" className={`num val ${Math.round(c.points) < 0 ? "risk" : ""}`}>{Math.round(c.points) > 0 ? "+" : ""}{Math.round(c.points) === 0 ? "0" : Math.round(c.points)}</span>
          </div>
        );
      })}
    </div>
  );
}
