import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { useState } from "react";
import { useToast } from "@/context/ToastContext";
import { recommendationApi } from "@/services/endpoints";
import type { Recommendation } from "@/services/types";
import { cn } from "@/utils/cn";
import { hours } from "@/utils/format";

const PRIORITY_LABEL = ["", "Do first", "High", "Medium", "Later", "Optional"];

export function ImpactChip({ value }: { value: number | null }) {
  if (value === null || value === undefined) {
    return <span className="rounded-full border border-line px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-faint" title="Not part of the model, so no mark estimate">not modelled</span>;
  }
  return (
    <span className="numeric rounded-full bg-signal-soft px-2 py-0.5 text-[11px] font-medium text-signal-line" title="Model-estimated change in predicted marks">
      ≈ +{value.toFixed(1)} marks
    </span>
  );
}

export function RecommendationCard({ rec, index, compact = false }: { rec: Recommendation; index?: number; compact?: boolean }) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const toast = useToast();
  const update = useMutation({
    mutationFn: (body: { status?: "completed" | "dismissed" | "active"; helpful?: boolean }) => recommendationApi.update(rec.id, body),
    onSuccess: (_, body) => {
      queryClient.invalidateQueries({ queryKey: ["recommendations"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      if (body.status === "completed") toast.success("Nice — marked as done", "Update your data so Kairos can measure the effect.");
      if (body.status === "dismissed") toast.push({ title: "Dismissed", description: "We won't suggest this again for a week." });
      if (body.helpful !== undefined) toast.push({ title: "Thanks for the feedback" });
    },
  });
  return (
    <motion.article layout className={cn("group rounded-2xl border border-line bg-surface transition-colors hover:border-line-strong", rec.status !== "active" && "opacity-70")}>
      <div className="flex items-start gap-3 p-4">
        {index !== undefined && <span className="numeric mt-0.5 text-[12px] text-signal-line">{String(index + 1).padStart(2, "0")}</span>}
        <div className="min-w-0 flex-1">
          <div className="mb-1.5 flex flex-wrap items-center gap-2">
            <ImpactChip value={rec.estimated_impact} />
            <span className="font-mono text-[10px] uppercase tracking-wider text-faint">{PRIORITY_LABEL[rec.priority]}</span>
            {rec.subject_name && <span className="truncate text-[11px] text-muted">· {rec.subject_name}</span>}
          </div>
          <h3 className="text-[15px] font-medium leading-snug text-ink">{rec.title}</h3>
          {!compact && <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{rec.rationale}</p>}
          <AnimatePresence initial={false}>
            {open && (
              <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                {compact && <p className="mt-2 text-[13px] leading-relaxed text-muted">{rec.rationale}</p>}
                <ol className="mt-3 space-y-1.5">
                  {rec.steps.map((step, i) => (
                    <li key={i} className="flex gap-2 text-[13px] text-ink">
                      <span className="numeric text-faint">{i + 1}.</span>
                      {step}
                    </li>
                  ))}
                </ol>
                {rec.effort_minutes_per_week ? <p className="mt-2 text-[12px] text-faint">Effort: about {hours(rec.effort_minutes_per_week)}{rec.rec_type === "increase_study" ? " per week" : ""}</p> : null}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
      <div className="flex items-center gap-1 border-t border-line px-3 py-2">
        <button onClick={() => setOpen(!open)} className="flex items-center gap-1 rounded-lg px-2 py-1 text-[12px] text-muted hover:bg-surface-2 hover:text-ink" aria-expanded={open}>
          <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} /> {open ? "Less" : "How"}
        </button>
        <span className="flex-1" />
        {rec.status === "active" ? (
          <>
            <button onClick={() => update.mutate({ status: "dismissed" })} className="flex items-center gap-1 rounded-lg px-2 py-1 text-[12px] text-faint hover:bg-surface-2 hover:text-ink" aria-label={`Dismiss: ${rec.title}`}>
              <X className="size-3.5" /> Dismiss
            </button>
            <button onClick={() => update.mutate({ status: "completed" })} className="flex items-center gap-1 rounded-lg bg-signal-soft px-2.5 py-1 text-[12px] font-medium text-signal-line hover:bg-signal hover:text-signal-ink" aria-label={`Mark done: ${rec.title}`}>
              <Check className="size-3.5" /> Done
            </button>
          </>
        ) : (
          <span className="flex items-center gap-1 text-[12px] text-faint">
            Helpful?
            <button aria-label="Helpful" onClick={() => update.mutate({ helpful: true })} className={cn("rounded p-1 hover:text-signal-line", rec.helpful === true && "text-signal-line")}>
              <ThumbsUp className="size-3.5" />
            </button>
            <button aria-label="Not helpful" onClick={() => update.mutate({ helpful: false })} className={cn("rounded p-1 hover:text-ember", rec.helpful === false && "text-ember")}>
              <ThumbsDown className="size-3.5" />
            </button>
          </span>
        )}
      </div>
    </motion.article>
  );
}
