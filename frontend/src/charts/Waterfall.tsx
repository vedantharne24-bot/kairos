import { motion, useReducedMotion } from "framer-motion";
import { cn } from "@/utils/cn";

export interface WaterfallStep {
  key: string;
  label: string;
  value: number; // contribution in marks
  detail?: string;
}

/**
 * Explains a prediction as a walk from the model's baseline (a typical student in the reference
 * data) to this prediction: each bar is one factor's Shapley contribution in marks.
 */
export function Waterfall({
  base,
  steps,
  total,
  activeKey,
  onSelect,
  baseLabel = "Typical student",
  totalLabel = "Your prediction",
}: {
  base: number;
  steps: WaterfallStep[];
  total: number;
  activeKey?: string | null;
  onSelect?: (key: string) => void;
  baseLabel?: string;
  totalLabel?: string;
}) {
  const reduce = useReducedMotion();
  let running = base;
  const rows = steps.map((step) => {
    const start = running;
    running += step.value;
    return { ...step, start, end: running };
  });
  const values = [base, total, ...rows.flatMap((r) => [r.start, r.end])];
  const min = Math.max(0, Math.floor((Math.min(...values) - 4) / 5) * 5);
  const max = Math.min(100, Math.ceil((Math.max(...values) + 4) / 5) * 5);
  const span = max - min || 1;
  const pos = (v: number) => ((v - min) / span) * 100;
  const gridlines = Array.from({ length: Math.floor(span / 5) + 1 }, (_, i) => min + i * 5).filter((v) => v % 10 === 0);

  return (
    <div className="w-full" role="table" aria-label="How each factor moves the prediction from the baseline">
      <div className="relative">
        <Row label={baseLabel} sub="baseline" kind="base" left={0} width={pos(base)} value={base} delay={0} reduce={!!reduce} gridlines={gridlines} pos={pos} />
        {rows.map((row, i) => {
          const left = pos(Math.min(row.start, row.end));
          const width = Math.max(0.6, Math.abs(pos(row.end) - pos(row.start)));
          return (
            <Row
              key={row.key}
              label={row.label}
              sub={row.detail}
              kind={row.value >= 0 ? "pos" : "neg"}
              left={left}
              width={width}
              value={row.value}
              delay={0.08 * (i + 1)}
              reduce={!!reduce}
              gridlines={gridlines}
              pos={pos}
              active={activeKey === row.key}
              dimmed={!!activeKey && activeKey !== row.key}
              onClick={onSelect ? () => onSelect(row.key) : undefined}
              connectorAt={pos(row.start)}
            />
          );
        })}
        <Row label={totalLabel} kind="total" left={0} width={pos(total)} value={total} delay={0.08 * (rows.length + 1)} reduce={!!reduce} gridlines={gridlines} pos={pos} />
      </div>
      <div className="mt-1 grid grid-cols-[minmax(110px,32%)_1fr] gap-3 sm:grid-cols-[180px_1fr]">
        <span />
        <div className="relative h-4">
          {gridlines.map((g) => (
            <span key={g} className="numeric absolute -translate-x-1/2 text-[10px] text-faint" style={{ left: `${pos(g)}%` }}>
              {g}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Row({
  label,
  sub,
  kind,
  left,
  width,
  value,
  delay,
  reduce,
  gridlines,
  pos,
  active,
  dimmed,
  onClick,
  connectorAt,
}: {
  label: string;
  sub?: string;
  kind: "base" | "pos" | "neg" | "total";
  left: number;
  width: number;
  value: number;
  delay: number;
  reduce: boolean;
  gridlines: number[];
  pos: (v: number) => number;
  active?: boolean;
  dimmed?: boolean;
  onClick?: () => void;
  connectorAt?: number;
}) {
  const color =
    kind === "pos" ? "bg-signal-line" : kind === "neg" ? "bg-ember" : kind === "total" ? "bg-ink" : "bg-faint/50";
  const Wrapper = onClick ? "button" : "div";
  return (
    <Wrapper
      role="row"
      onClick={onClick}
      className={cn(
        "grid w-full grid-cols-[minmax(110px,32%)_1fr] items-center gap-3 rounded-xl px-1 py-1 text-left transition-opacity sm:grid-cols-[180px_1fr]",
        onClick && "hover:bg-surface-2",
        active && "bg-surface-2",
        dimmed && "opacity-45",
        (kind === "base" || kind === "total") && "py-1.5",
      )}
    >
      <span role="cell" className="min-w-0">
        <span className={cn("block truncate text-[13px]", kind === "total" ? "font-semibold text-ink" : "text-ink")}>{label}</span>
        {sub && <span className="block truncate text-[11px] text-faint">{sub}</span>}
      </span>
      <span role="cell" className="relative h-7">
        {gridlines.map((g) => (
          <span key={g} className="absolute inset-y-0 w-px bg-line" style={{ left: `${pos(g)}%` }} aria-hidden />
        ))}
        {connectorAt !== undefined && (
          <span className="absolute -top-2 h-2 w-px bg-line-strong" style={{ left: `${connectorAt}%` }} aria-hidden />
        )}
        <motion.span
          className={cn("absolute top-1/2 h-4 -translate-y-1/2 rounded-[5px]", color, kind === "base" && "border border-dashed border-faint bg-transparent")}
          style={{ left: `${left}%`, transformOrigin: kind === "neg" ? "right" : "left" }}
          initial={{ width: reduce ? `${width}%` : 0 }}
          whileInView={{ width: `${width}%` }}
          viewport={{ once: true }}
          transition={{ delay, duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
        />
        <span
          className={cn(
            "numeric absolute top-1/2 -translate-y-1/2 text-[11px] font-medium",
            kind === "pos" && "text-signal-line",
            kind === "neg" && "text-ember",
            (kind === "base" || kind === "total") && "text-ink",
          )}
          style={kind === "neg" ? { right: `${Math.min(97, 100 - left + 1)}%` } : { left: `${Math.min(92, left + width + 1)}%` }}
        >
          {kind === "pos" ? "+" : kind === "neg" ? "−" : ""}
          {Math.abs(value).toFixed(1)}
        </span>
      </span>
    </Wrapper>
  );
}
