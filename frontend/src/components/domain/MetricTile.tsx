import type { ReactNode } from "react";
import { Sparkline } from "@/charts/RiskBar";
import { cn } from "@/utils/cn";

export function MetricTile({
  label,
  value,
  unit,
  threshold,
  fill,
  note,
  trend,
  warn,
  icon,
}: {
  label: string;
  value: string;
  unit?: string;
  threshold?: number; // 0..1 position of a reference mark
  fill?: number; // 0..1
  note?: ReactNode;
  trend?: number[];
  warn?: boolean;
  icon?: ReactNode;
}) {
  return (
    <div className="card relative overflow-hidden p-4 sm:p-5">
      <div className="flex items-start justify-between gap-2">
        <p className="eyebrow flex items-center gap-1.5">
          {icon}
          {label}
        </p>
        {trend && trend.length > 1 && <Sparkline values={trend} width={64} height={22} color={warn ? "var(--k-ember)" : "var(--k-signal-line)"} />}
      </div>
      <p className="mt-3 flex items-baseline gap-1">
        <span className="numeric text-[30px] font-medium leading-none tracking-tight text-ink">{value}</span>
        {unit && <span className="numeric text-[13px] text-faint">{unit}</span>}
      </p>
      {fill !== undefined && (
        <div className="relative mt-3 h-1.5 rounded-full bg-surface-3">
          <div
            className={cn("h-full rounded-full", threshold !== undefined && fill < threshold ? "bg-ember" : "bg-signal-line")}
            style={{ width: `${Math.max(0, Math.min(1, fill)) * 100}%` }}
          />
          {threshold !== undefined && <span className="absolute -top-1 h-3.5 w-px bg-ink/50" style={{ left: `${threshold * 100}%` }} aria-hidden />}
        </div>
      )}
      {note && <p className={cn("mt-2 text-[12px] leading-snug", warn ? "text-ember" : "text-faint")}>{note}</p>}
    </div>
  );
}
