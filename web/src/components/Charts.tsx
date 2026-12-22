/* Hand-drawn SVG charts: one linear scale per axis, every label a value the chart reaches. */
import { month as fmtMonth } from "../lib/format";

const W = 760;

function scale(d0: number, d1: number, r0: number, r1: number) {
  const span = d1 - d0 || 1;
  return (v: number) => r0 + ((v - d0) / span) * (r1 - r0);
}

/** Round, readable ticks across [lo, hi]. */
export function ticks(lo: number, hi: number, count = 4): number[] {
  if (lo === hi) return [lo];
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}

const compact = new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 });

type MonthRow = { month: string; credits_czk: number; debits_czk: number };

/** Money in and out per month, with an optional marked month (the alert). */
export function TurnoverChart({ months, mark, title }: { months: MonthRow[]; mark?: string; title: string }) {
  if (!months.length) return null;
  const H = 220, L = 56, R = 8, T = 16, B = 28;
  const max = Math.max(...months.map((m) => Math.max(m.credits_czk, m.debits_czk)), 1);
  const y = scale(0, max, H - B, T);
  const band = (W - L - R) / months.length;
  const bw = Math.max(1.5, band / 2 - 1);
  const markIndex = mark ? months.findIndex((m) => m.month.slice(0, 7) === mark.slice(0, 7)) : -1;
  const every = Math.ceil(months.length / 8);
  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        {ticks(0, max).map((t) => (
          <g key={t}>
            <line className="grid" x1={L} x2={W - R} y1={y(t)} y2={y(t)} />
            <text x={L - 6} y={y(t) + 4} textAnchor="end">
              {compact.format(t)}
            </text>
          </g>
        ))}
        {months.map((m, i) => {
          const x = L + i * band;
          return (
            <g key={m.month}>
              <rect className="credit" x={x + 1} y={y(m.credits_czk)} width={bw} height={H - B - y(m.credits_czk)}>
                <title>{`${fmtMonth(m.month)}: ${Math.round(m.credits_czk).toLocaleString("en-GB")} CZK in`}</title>
              </rect>
              <rect className="debit" x={x + 1 + bw} y={y(m.debits_czk)} width={bw} height={H - B - y(m.debits_czk)}>
                <title>{`${fmtMonth(m.month)}: ${Math.round(m.debits_czk).toLocaleString("en-GB")} CZK out`}</title>
              </rect>
              {i % every === 0 && (
                <text x={x + band / 2} y={H - 8} textAnchor="middle">
                  {fmtMonth(m.month)}
                </text>
              )}
            </g>
          );
        })}
        {markIndex >= 0 && (
          <g>
            <line className="marker" x1={L + (markIndex + 0.5) * band} x2={L + (markIndex + 0.5) * band} y1={T - 6} y2={H - B} />
            <text className="marker-label" y={T}
              x={L + (markIndex + 0.5) * band + (markIndex > months.length * 0.85 ? -4 : 4)}
              textAnchor={markIndex > months.length * 0.85 ? "end" : "start"}>
              alert
            </text>
          </g>
        )}
        <line className="axis" x1={L} x2={W - R} y1={H - B} y2={H - B} />
      </svg>
      <figcaption className="legend">
        <span style={{ ["--swatch" as string]: "var(--chart-credit)" }}>Money in</span>
        <span style={{ ["--swatch" as string]: "var(--chart-debit)" }}>Money out</span>
      </figcaption>
    </figure>
  );
}

type Day = { posted_on: string; expected_closing_czk: number; drift_czk: number };

/** The ledger strip: the balance rebuilt from postings, and below it the gap to the bank's recorded balance. */
export function LedgerStrip({ days, title }: { days: Day[]; title: string }) {
  if (!days.length) return null;
  const H = 300, L = 64, R = 8, T = 12, split = 190, B = 26;
  const t0 = Date.parse(days[0]!.posted_on), t1 = Date.parse(days[days.length - 1]!.posted_on);
  const x = scale(t0, t1, L, W - R);
  const bal = days.map((d) => d.expected_closing_czk);
  const lo = Math.min(0, ...bal), hi = Math.max(...bal, 1);
  const yb = scale(lo, hi, split - 14, T);
  const dmax = Math.max(0.1, ...days.map((d) => Math.abs(d.drift_czk)));
  const yd = scale(-dmax, dmax, H - B, split + 18);
  const path = days.map((d, i) => `${i ? "L" : "M"}${x(Date.parse(d.posted_on)).toFixed(1)},${yb(d.expected_closing_czk).toFixed(1)}`).join("");
  const years = [...new Set(days.map((d) => d.posted_on.slice(0, 4)))];
  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        {ticks(lo, hi, 3).map((t) => (
          <g key={`b${t}`}>
            <line className="grid" x1={L} x2={W - R} y1={yb(t)} y2={yb(t)} />
            <text x={L - 6} y={yb(t) + 4} textAnchor="end">
              {compact.format(t)}
            </text>
          </g>
        ))}
        <path className="expected" d={path} />
        <text x={W - R} y={split + 4} textAnchor="end">Recorded minus rebuilt balance, CZK</text>
        {[-dmax, 0, dmax].map((t) => (
          <text key={`d${t}`} x={L - 6} y={yd(t) + 4} textAnchor="end">
            {t.toFixed(1)}
          </text>
        ))}
        <line className="zero" x1={L} x2={W - R} y1={yd(0)} y2={yd(0)} />
        {days
          .filter((d) => d.drift_czk !== 0)
          .map((d) => {
            const xx = x(Date.parse(d.posted_on));
            const top = Math.min(yd(0), yd(d.drift_czk));
            return (
              <rect key={d.posted_on} className={d.drift_czk > 0 ? "drift-pos" : "drift-neg"} x={xx - 0.75} width={1.5}
                y={top} height={Math.max(0.5, Math.abs(yd(d.drift_czk) - yd(0)))}>
                <title>{`${d.posted_on}: ${d.drift_czk.toFixed(2)} CZK`}</title>
              </rect>
            );
          })}
        {years.map((yr) => (
          <text key={yr} x={x(Date.parse(`${yr}-07-01`))} y={H - 6} textAnchor="middle">
            {yr}
          </text>
        ))}
      </svg>
      <figcaption className="legend">
        <span style={{ ["--swatch" as string]: "var(--ink)" }}>Balance rebuilt from postings</span>
        <span style={{ ["--swatch" as string]: "var(--risk)" }}>Bank recorded less</span>
        <span style={{ ["--swatch" as string]: "var(--review)" }}>Bank recorded more</span>
      </figcaption>
    </figure>
  );
}

/** Net drift per month, split by cause. */
export function DriftByMonth({
  rows,
  title,
}: {
  rows: { month: string; interest_rounding_czk: number; other_czk: number }[];
  title: string;
}) {
  if (!rows.length) return null;
  const H = 200, L = 48, R = 8, T = 12, B = 26;
  const vals = rows.flatMap((r) => [r.interest_rounding_czk, r.other_czk, r.interest_rounding_czk + r.other_czk]);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const y = scale(lo, hi, H - B, T);
  const band = (W - L - R) / rows.length;
  return (
    <figure style={{ margin: 0 }}>
      <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title}>
        {ticks(lo, hi, 4).map((t) => (
          <g key={t}>
            <line className="grid" x1={L} x2={W - R} y1={y(t)} y2={y(t)} />
            <text x={L - 6} y={y(t) + 4} textAnchor="end">{t}</text>
          </g>
        ))}
        {rows.map((r, i) => (
          <g key={r.month}>
            <rect className="drift-neg" x={L + i * band + 0.5} width={Math.max(1, band - 1)}
              y={Math.min(y(0), y(r.interest_rounding_czk))} height={Math.abs(y(r.interest_rounding_czk) - y(0))}>
              <title>{`${fmtMonth(r.month)}: interest rounding ${r.interest_rounding_czk.toFixed(1)} CZK, other ${r.other_czk.toFixed(1)} CZK`}</title>
            </rect>
            {r.other_czk !== 0 && (
              <rect className="drift-pos" x={L + i * band + 0.5} width={Math.max(1, band - 1)}
                y={Math.min(y(0), y(r.other_czk))} height={Math.max(1, Math.abs(y(r.other_czk) - y(0)))} />
            )}
            {r.month.endsWith("-01") && <text x={L + i * band} y={H - 6}>{r.month.slice(0, 4)}</text>}
          </g>
        ))}
        <line className="zero" x1={L} x2={W - R} y1={y(0)} y2={y(0)} />
      </svg>
      <figcaption className="legend">
        <span style={{ ["--swatch" as string]: "var(--risk)" }}>Interest postings rounded</span>
        <span style={{ ["--swatch" as string]: "var(--review)" }}>Other differences</span>
      </figcaption>
    </figure>
  );
}
