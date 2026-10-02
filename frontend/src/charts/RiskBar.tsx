import { motion } from "framer-motion";
import type { RiskDistribution } from "@/services/types";

/** Stacked bar of low / medium / high counts with an accessible text equivalent. */
export function RiskBar({ distribution, showLegend = true, height = 12 }: { distribution: RiskDistribution; showLegend?: boolean; height?: number }) {
  const total = distribution.low + distribution.medium + distribution.high;
  const parts = [
    { key: "low", label: "Low", value: distribution.low, color: "var(--k-signal-line)" },
    { key: "medium", label: "Medium", value: distribution.medium, color: "var(--k-amber)" },
    { key: "high", label: "High", value: distribution.high, color: "var(--k-ember)" },
  ];
  return (
    <div>
      <div
        className="flex w-full gap-[3px] overflow-hidden rounded-full bg-surface-3"
        style={{ height }}
        role="img"
        aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}
      >
        {total > 0 &&
          parts.map((p, i) =>
            p.value ? (
              <motion.span
                key={p.key}
                className="h-full first:rounded-l-full last:rounded-r-full"
                style={{ background: p.color }}
                initial={{ width: 0 }}
                animate={{ width: `${(p.value / total) * 100}%` }}
                transition={{ delay: i * 0.1, duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
              />
            ) : null,
          )}
      </div>
      {showLegend && (
        <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1">
          {parts.map((p) => (
            <span key={p.key} className="flex items-center gap-1.5 text-[12px] text-muted">
              <span className="size-2 rounded-full" style={{ background: p.color }} aria-hidden />
              {p.label}
              <span className="numeric text-ink">{p.value}</span>
              {total > 0 && <span className="numeric text-faint">({Math.round((p.value / total) * 100)}%)</span>}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function Sparkline({ values, width = 96, height = 28, color = "var(--k-signal-line)" }: { values: number[]; width?: number; height?: number; color?: string }) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * width},${height - 3 - ((v - min) / span) * (height - 6)}`);
  const last = points[points.length - 1].split(",").map(Number);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden className="overflow-visible">
      <polyline points={points.join(" ")} fill="none" stroke={color} strokeWidth={1.75} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={last[0]} cy={last[1]} r={2.5} fill={color} />
    </svg>
  );
}
