import type { ReactNode } from "react";
import type { RiskLevel, Severity } from "@/services/types";
import { cn } from "@/utils/cn";

const RISK_STYLE: Record<RiskLevel, string> = {
  low: "bg-signal-soft text-signal-line border-signal-line/25",
  medium: "bg-amber-soft text-amber border-amber/25",
  high: "bg-ember-soft text-ember border-ember/30",
};
const RISK_DOT: Record<RiskLevel, string> = { low: "bg-signal-line", medium: "bg-amber", high: "bg-ember" };

export function RiskPill({ level, size = "md", suffix = "risk" }: { level: RiskLevel; size?: "sm" | "md" | "lg"; suffix?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border font-mono uppercase tracking-[0.12em]",
        RISK_STYLE[level],
        size === "sm" && "px-2 py-0.5 text-[10px]",
        size === "md" && "px-2.5 py-1 text-[11px]",
        size === "lg" && "px-3.5 py-1.5 text-[13px]",
      )}
    >
      <span className={cn("rounded-full", RISK_DOT[level], size === "lg" ? "size-2" : "size-1.5")} aria-hidden />
      {level}
      {suffix && <span className="sr-only sm:not-sr-only sm:opacity-70">{suffix}</span>}
    </span>
  );
}

export const riskText: Record<RiskLevel, string> = { low: "text-signal-line", medium: "text-amber", high: "text-ember" };
export const riskFill: Record<RiskLevel, string> = { low: "var(--k-signal-line)", medium: "var(--k-amber)", high: "var(--k-ember)" };

const SEVERITY_STYLE: Record<Severity, string> = {
  info: "bg-ice-soft text-ice",
  warning: "bg-amber-soft text-amber",
  critical: "bg-ember-soft text-ember",
};

export function SeverityTag({ severity }: { severity: Severity }) {
  return (
    <span className={cn("rounded-full px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.14em]", SEVERITY_STYLE[severity])}>
      {severity}
    </span>
  );
}

export function Tag({ children, className, tone = "neutral" }: { children: ReactNode; className?: string; tone?: "neutral" | "signal" | "ice" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[12px]",
        tone === "neutral" && "border-line-strong bg-surface-2 text-muted",
        tone === "signal" && "border-signal-line/25 bg-signal-soft text-signal-line",
        tone === "ice" && "border-ice/25 bg-ice-soft text-ice",
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Delta({ value, digits = 1, suffix = "", className }: { value: number | null | undefined; digits?: number; suffix?: string; className?: string }) {
  if (value === null || value === undefined) return <span className={cn("numeric text-faint", className)}>—</span>;
  const tone = Math.abs(value) < 0.05 ? "text-muted" : value > 0 ? "text-signal-line" : "text-ember";
  const arrow = Math.abs(value) < 0.05 ? "→" : value > 0 ? "↑" : "↓";
  return (
    <span className={cn("numeric inline-flex items-center gap-0.5", tone, className)}>
      <span aria-hidden>{arrow}</span>
      {value > 0 ? "+" : value < 0 ? "−" : ""}
      {Math.abs(value).toFixed(digits)}
      {suffix}
    </span>
  );
}
