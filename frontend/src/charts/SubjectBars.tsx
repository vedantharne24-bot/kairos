import { motion, useReducedMotion } from "framer-motion";
import { ChevronRight } from "lucide-react";
import { Delta, riskFill } from "@/components/ui/Badge";
import type { SubjectPrediction } from "@/services/types";
import { cn } from "@/utils/cn";

/** One row per subject: predicted score with its likely range, pass mark and target as references. */
export function SubjectBars({
  subjects,
  target,
  passMark = 40,
  onSelect,
  selectedId,
}: {
  subjects: SubjectPrediction[];
  target?: number;
  passMark?: number;
  onSelect?: (subject: SubjectPrediction) => void;
  selectedId?: number | null;
}) {
  const reduce = useReducedMotion();
  return (
    <ul className="space-y-1" aria-label="Predicted score by subject">
      {subjects.map((s, i) => {
        const color = riskFill[s.risk_level];
        const Wrapper = onSelect ? "button" : "div";
        return (
          <li key={s.subject.id}>
            <Wrapper
              onClick={onSelect ? () => onSelect(s) : undefined}
              className={cn(
                "group grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 rounded-2xl px-3 py-2.5 text-left transition-colors sm:grid-cols-[minmax(150px,200px)_1fr_auto]",
                onSelect && "hover:bg-surface-2",
                selectedId === s.subject.id && "bg-surface-2",
              )}
              aria-label={`${s.subject.name}: predicted ${s.predicted_score.toFixed(0)}, ${s.risk_level} risk`}
            >
              <span className="min-w-0">
                <span className="flex items-center gap-2">
                  <span className="size-2 shrink-0 rounded-full" style={{ background: color }} aria-hidden />
                  <span className="truncate text-sm font-medium text-ink">{s.subject.name}</span>
                </span>
                <span className="ml-4 font-mono text-[10px] uppercase tracking-widest text-faint">
                  {s.subject.code} · {s.risk_level} risk
                </span>
              </span>
              <span className="order-3 col-span-2 sm:order-none sm:col-span-1">
                <span className="relative block h-5" aria-hidden>
                  <span className="absolute inset-x-0 top-1/2 h-2 -translate-y-1/2 rounded-full bg-surface-3" />
                  <span
                    className="absolute top-1/2 h-4 -translate-y-1/2 rounded-full opacity-25"
                    style={{ left: `${s.interval_low}%`, width: `${s.interval_high - s.interval_low}%`, background: color }}
                  />
                  <motion.span
                    className="absolute left-0 top-1/2 h-2 -translate-y-1/2 rounded-full"
                    style={{ background: color }}
                    initial={{ width: reduce ? `${s.predicted_score}%` : 0 }}
                    whileInView={{ width: `${s.predicted_score}%` }}
                    viewport={{ once: true }}
                    transition={{ delay: 0.05 * i, duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
                  />
                  <span className="absolute inset-y-0 w-px bg-ember" style={{ left: `${passMark}%` }} />
                  {target !== undefined && <span className="absolute inset-y-0 w-px bg-ice" style={{ left: `${target}%` }} />}
                </span>
              </span>
              <span className="flex items-center gap-3">
                <span className="text-right">
                  <span className="numeric block text-lg font-semibold leading-none text-ink">{s.predicted_score.toFixed(0)}</span>
                  <Delta value={s.change} className="text-[11px]" />
                </span>
                {onSelect && <ChevronRight className="size-4 text-faint transition-transform group-hover:translate-x-0.5 group-hover:text-ink" aria-hidden />}
              </span>
            </Wrapper>
          </li>
        );
      })}
    </ul>
  );
}

export function ChartLegend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1">
      {items.map((item) => (
        <span key={item.label} className="flex items-center gap-1.5 text-[11px] text-muted">
          <span className="h-[2px] w-3.5 rounded-full" style={{ background: item.color, opacity: item.dashed ? 0.6 : 1 }} aria-hidden />
          {item.label}
        </span>
      ))}
    </div>
  );
}
