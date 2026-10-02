import { motion, useReducedMotion } from "framer-motion";
import { AnimatedNumber } from "@/components/ui/AnimatedNumber";
import type { RiskLevel } from "@/services/types";

/**
 * Instrument-style gauge: 240° dial with tick marks, the conformal "likely range" drawn as a band,
 * the pass mark and the student's own target as reference ticks, and the prediction as the needle.
 */
const START = 150; // degrees, measured clockwise from the positive x axis
const SWEEP = 240;

function polar(cx: number, cy: number, r: number, value: number) {
  const angle = ((START + (SWEEP * Math.max(0, Math.min(100, value))) / 100) * Math.PI) / 180;
  return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) };
}

function arc(cx: number, cy: number, r: number, from: number, to: number) {
  const a = polar(cx, cy, r, from);
  const b = polar(cx, cy, r, to);
  const large = ((to - from) / 100) * SWEEP > 180 ? 1 : 0;
  return `M ${a.x} ${a.y} A ${r} ${r} 0 ${large} 1 ${b.x} ${b.y}`;
}

const RISK_COLOR: Record<RiskLevel, string> = {
  low: "var(--k-signal-line)",
  medium: "var(--k-amber)",
  high: "var(--k-ember)",
};

export function ScoreGauge({
  score,
  low,
  high,
  risk,
  passMark = 40,
  target,
  size = 320,
  caption = "Your current trajectory",
  compact = false,
}: {
  score: number;
  low: number;
  high: number;
  risk: RiskLevel;
  passMark?: number;
  target?: number;
  size?: number;
  caption?: string;
  compact?: boolean;
}) {
  const reduce = useReducedMotion();
  const cx = 160;
  const cy = 160;
  const r = 128;
  const color = RISK_COLOR[risk];
  const ticks = Array.from({ length: 51 }, (_, i) => i * 2);
  const needle = polar(cx, cy, r, score);

  return (
    <figure
      className="relative mx-auto aspect-square w-full"
      style={{ maxWidth: size }}
      aria-label={`Predicted score ${score.toFixed(0)} out of 100, likely between ${low.toFixed(0)} and ${high.toFixed(0)}. Risk ${risk}.`}
    >
      <svg viewBox="0 0 320 320" className="h-full w-full overflow-visible" role="img" aria-hidden>
        <defs>
          <filter id="gauge-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="4" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* tick marks */}
        {ticks.map((t) => {
          const major = t % 10 === 0;
          const outer = polar(cx, cy, r + 18, t);
          const inner = polar(cx, cy, r + (major ? 8 : 12), t);
          return (
            <line
              key={t}
              x1={inner.x}
              y1={inner.y}
              x2={outer.x}
              y2={outer.y}
              stroke="var(--k-line-strong)"
              strokeWidth={major ? 1.5 : 1}
              opacity={t <= score ? 1 : 0.6}
            />
          );
        })}
        {!compact &&
          [0, 20, 40, 60, 80, 100].map((t) => {
            const p = polar(cx, cy, r + 32, t);
            return (
              <text key={t} x={p.x} y={p.y} textAnchor="middle" dominantBaseline="middle" className="fill-[var(--k-faint)] font-mono text-[10px]">
                {t}
              </text>
            );
          })}

        {/* track */}
        <path d={arc(cx, cy, r, 0, 100)} fill="none" stroke="var(--k-surface-3)" strokeWidth={14} strokeLinecap="round" />
        {/* likely range (conformal interval) */}
        <motion.path
          d={arc(cx, cy, r, low, high)}
          fill="none"
          stroke={color}
          strokeOpacity={0.22}
          strokeWidth={26}
          strokeLinecap="butt"
          initial={{ opacity: reduce ? 1 : 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.9, duration: 0.6 }}
        />
        {/* prediction arc */}
        <motion.path
          d={arc(cx, cy, r, 0, Math.max(score, 0.5))}
          fill="none"
          stroke={color}
          strokeWidth={14}
          strokeLinecap="round"
          initial={{ pathLength: reduce ? 1 : 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 1.4, ease: [0.16, 1, 0.3, 1] }}
        />

        {/* pass mark */}
        <ReferenceTick cx={cx} cy={cy} r={r} value={passMark} label={`PASS ${passMark}`} color="var(--k-ember)" />
        {target !== undefined && <ReferenceTick cx={cx} cy={cy} r={r} value={target} label={`TARGET ${target}`} color="var(--k-ice)" />}

        {/* needle */}
        <motion.g
          initial={{ opacity: reduce ? 1 : 0, scale: reduce ? 1 : 0.4 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: reduce ? 0 : 1.2, type: "spring", stiffness: 300, damping: 18 }}
          style={{ transformOrigin: `${needle.x}px ${needle.y}px` }}
        >
          <circle cx={needle.x} cy={needle.y} r={14} fill={color} opacity={0.18} />
          <circle cx={needle.x} cy={needle.y} r={7} fill="var(--k-surface)" stroke={color} strokeWidth={3} filter="url(#gauge-glow)" />
        </motion.g>
      </svg>

      {/* Caption sits below the number, in the open bottom of the dial, so it never collides with reference labels. */}
      <figcaption className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center pt-8 text-center">
        <span className="flex items-baseline">
          <AnimatedNumber value={score} className={compact ? "numeric text-5xl font-medium tracking-tight text-ink" : "numeric text-[76px] leading-none font-medium tracking-[-0.04em] text-ink"} />
          <span className="numeric ml-1 text-lg text-faint">/100</span>
        </span>
        <span className="numeric mt-2 rounded-full border border-line bg-surface/80 px-2.5 py-0.5 text-[11px] text-muted backdrop-blur">
          likely {low.toFixed(0)}–{high.toFixed(0)}
        </span>
        {!compact && <span className="eyebrow mt-3 text-[10px]">{caption}</span>}
      </figcaption>
    </figure>
  );
}

function ReferenceTick({ cx, cy, r, value, label, color }: { cx: number; cy: number; r: number; value: number; label: string; color: string }) {
  const inner = polar(cx, cy, r - 16, value);
  const outer = polar(cx, cy, r + 10, value);
  const text = polar(cx, cy, r - 38, value);
  return (
    <g>
      <line x1={inner.x} y1={inner.y} x2={outer.x} y2={outer.y} stroke={color} strokeWidth={2.5} strokeLinecap="round" />
      <text x={text.x} y={text.y} textAnchor="middle" dominantBaseline="middle" fill={color} className="font-mono text-[8.5px] tracking-[0.12em]">
        {label}
      </text>
    </g>
  );
}
