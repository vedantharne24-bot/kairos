import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useChartColors } from "@/hooks/useChartColors";
import type { HistoryPoint } from "@/services/types";
import { shortDate } from "@/utils/format";

interface Point {
  date: string;
  score: number;
  band: [number, number];
  risk: string;
  [subject: string]: number | string | [number, number];
}

/** Prediction history: the score line inside its likely-range band, with pass and target references. */
export function TrendChart({
  history,
  target,
  passMark = 40,
  height = 240,
  subjectCodes = [],
}: {
  history: HistoryPoint[];
  target?: number;
  passMark?: number;
  height?: number;
  subjectCodes?: string[];
}) {
  const c = useChartColors();
  const data: Point[] = history.map((h) => {
    const point: Point = {
      date: h.created_at,
      score: Number(h.overall_score.toFixed(1)),
      band: [Number(h.interval_low.toFixed(1)), Number(h.interval_high.toFixed(1))],
      risk: h.risk_level,
    };
    for (const s of h.subjects) point[s.code] = Number(s.predicted_score.toFixed(1));
    return point;
  });
  const lows = data.flatMap((d) => [d.band[0], ...subjectCodes.map((code) => Number(d[code] ?? 100))]);
  const yMin = Math.max(0, Math.floor((Math.min(passMark, ...lows) - 6) / 10) * 10);

  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 10, right: 12, left: -18, bottom: 0 }}>
          <defs>
            <linearGradient id="band-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={c.signalLine} stopOpacity={0.22} />
              <stop offset="100%" stopColor={c.signalLine} stopOpacity={0.06} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={c.line} vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={(v: string) => shortDate(v)}
            tick={{ fill: c.faint, fontSize: 11, fontFamily: "JetBrains Mono Variable" }}
            axisLine={{ stroke: c.lineStrong }}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis
            domain={[yMin, 100]}
            tick={{ fill: c.faint, fontSize: 11, fontFamily: "JetBrains Mono Variable" }}
            axisLine={false}
            tickLine={false}
            width={44}
          />
          <ReferenceLine y={passMark} stroke={c.ember} strokeDasharray="4 4" label={{ value: "PASS", fill: c.ember, fontSize: 9, position: "insideTopLeft" }} />
          {target !== undefined && (
            <ReferenceLine y={target} stroke={c.ice} strokeDasharray="4 4" label={{ value: "TARGET", fill: c.ice, fontSize: 9, position: "insideTopLeft" }} />
          )}
          <Area type="monotone" dataKey="band" stroke="none" fill="url(#band-fill)" isAnimationActive animationDuration={900} name="Likely range" />
          {subjectCodes.map((code, i) => (
            <Line
              key={code}
              type="monotone"
              dataKey={code}
              stroke={c.series[(i + 1) % c.series.length]}
              strokeWidth={1.5}
              strokeOpacity={0.85}
              dot={false}
              name={code}
              animationDuration={900}
            />
          ))}
          <Line
            type="monotone"
            dataKey="score"
            stroke={c.signalLine}
            strokeWidth={2.5}
            dot={{ r: 3, fill: c.surface, stroke: c.signalLine, strokeWidth: 2 }}
            activeDot={{ r: 5, fill: c.signal, stroke: c.signalLine }}
            name="Predicted"
            animationDuration={1100}
          />
          <Tooltip
            cursor={{ stroke: c.lineStrong }}
            content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload as Point;
              return (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="eyebrow mb-1">{shortDate(p.date)}</p>
                  <p className="numeric text-ink">
                    <span className="text-base font-semibold">{p.score}</span> <span className="text-faint">/100</span>
                  </p>
                  <p className="numeric text-faint">
                    likely {p.band[0]}–{p.band[1]}
                  </p>
                  {subjectCodes.map((code) => (
                    <p key={code} className="numeric text-muted">
                      {code}: {String(p[code] ?? "—")}
                    </p>
                  ))}
                </div>
              );
            }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
