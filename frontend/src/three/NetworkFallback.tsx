import { INPUT_NODES, OUTPUT_NODES } from "./nodes";

/** SVG rendering of the same input → model → output network (no WebGL needed). */
export function NetworkFallback({ animated = true }: { animated?: boolean }) {
  const inputs = INPUT_NODES.map((n, i) => ({ ...n, x: 70, y: 70 + i * 62 }));
  const outputs = OUTPUT_NODES.map((n, i) => ({ ...n, x: 450, y: 110 + i * 85 }));
  const core = { x: 270, y: 195 };
  return (
    <svg viewBox="0 0 540 400" className="h-full w-full" role="img" aria-label="Academic data flowing into the prediction model and out as score, risk and next actions">
      <defs>
        <radialGradient id="core-glow">
          <stop offset="0%" stopColor="var(--k-signal)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="var(--k-signal)" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx={core.x} cy={core.y} rx="230" ry="150" fill="none" stroke="var(--k-line-strong)" strokeDasharray="2 6" />
      {inputs.map((n) => (
        <path
          key={n.key}
          d={`M ${n.x + 10} ${n.y} C ${n.x + 110} ${n.y}, ${core.x - 110} ${core.y}, ${core.x - 34} ${core.y}`}
          fill="none"
          stroke="var(--k-ice)"
          strokeOpacity="0.6"
          strokeWidth="1.5"
          strokeDasharray="3 9"
          style={animated ? { animation: "dash 1.2s linear infinite" } : undefined}
        />
      ))}
      {outputs.map((n) => (
        <path
          key={n.key}
          d={`M ${core.x + 34} ${core.y} C ${core.x + 110} ${core.y}, ${n.x - 110} ${n.y}, ${n.x - 12} ${n.y}`}
          fill="none"
          stroke="var(--k-signal-line)"
          strokeWidth="1.75"
          strokeDasharray="3 9"
          style={animated ? { animation: "dash 1s linear infinite" } : undefined}
        />
      ))}
      <circle cx={core.x} cy={core.y} r="80" fill="url(#core-glow)" />
      <polygon
        points={Array.from({ length: 6 }, (_, i) => {
          const a = (Math.PI / 3) * i - Math.PI / 6;
          return `${core.x + 36 * Math.cos(a)},${core.y + 36 * Math.sin(a)}`;
        }).join(" ")}
        fill="var(--k-surface)"
        stroke="var(--k-signal-line)"
        strokeWidth="2"
      />
      <circle cx={core.x} cy={core.y} r="13" fill="var(--k-signal)" />
      <text x={core.x} y={core.y + 62} textAnchor="middle" className="fill-[var(--k-muted)] font-mono text-[10px] tracking-[0.18em]">
        MODEL
      </text>
      {inputs.map((n) => (
        <g key={n.key}>
          <circle cx={n.x} cy={n.y} r="6" fill="var(--k-ice)" />
          <text x={n.x + 14} y={n.y - 12} className="fill-[var(--k-muted)] font-mono text-[10px] uppercase tracking-[0.12em]">
            {n.label}
          </text>
        </g>
      ))}
      {outputs.map((n, i) => (
        <g key={n.key}>
          <circle cx={n.x} cy={n.y} r="8" fill={i === 1 ? "var(--k-amber)" : "var(--k-signal-line)"} />
          <text x={n.x - 12} y={n.y - 16} textAnchor="end" className="fill-[var(--k-ink)] font-mono text-[10px] uppercase tracking-[0.12em]">
            {n.label}
          </text>
        </g>
      ))}
    </svg>
  );
}
