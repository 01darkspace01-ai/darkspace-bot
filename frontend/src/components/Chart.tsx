import { useState } from "react";
import { useApp } from "../app";
import { compact, money } from "../format";

/** Monthly income line chart (12 points), plain SVG. */
export function IncomeChart({ values }: { values: number[] }) {
  const { t } = useApp();
  const [hover, setHover] = useState<number | null>(null);
  const W = 640;
  const H = 220;
  const pad = { l: 44, r: 12, t: 14, b: 26 };
  const max = Math.max(...values, 1);
  const step = niceStep(max / 4);
  const top = Math.ceil(max / step) * step || 1;
  const x = (i: number) => pad.l + (i * (W - pad.l - pad.r)) / 11;
  const y = (v: number) => pad.t + (1 - v / top) * (H - pad.t - pad.b);
  const months = t("months_short").split(",");
  const line = values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const area = `${line} L${x(11)},${y(0)} L${x(0)},${y(0)} Z`;
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={t("dash.income")}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} className="grid" />
            <text x={pad.l - 8} y={y(v) + 4} textAnchor="end" className="axis">
              {compact(v)}
            </text>
          </g>
        ))}
        {months.map((m, i) => (
          <text key={m} x={x(i)} y={H - 6} textAnchor="middle" className="axis">
            {m}
          </text>
        ))}
        <path d={area} className="area" />
        <path d={line} className="line" />
        {values.map((v, i) => (
          <g key={i}>
            <circle cx={x(i)} cy={y(v)} r={hover === i ? 5.5 : 3.5} className="point" />
            <rect
              x={x(i) - 20}
              y={pad.t}
              width={40}
              height={H - pad.t - pad.b}
              fill="transparent"
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
              onClick={() => setHover(i)}
            />
          </g>
        ))}
      </svg>
      <div className="chart-note">
        {hover !== null ? (
          <>
            <span className="muted">{t("months").split(",")[hover]}: </span>
            <strong className="text-success">{money(values[hover], t)}</strong>
          </>
        ) : (
          <span className="muted">&nbsp;</span>
        )}
      </div>
    </div>
  );
}

function niceStep(raw: number): number {
  if (raw <= 0) return 1;
  const pow = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / pow;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * pow;
}
