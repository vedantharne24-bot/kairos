import { motion } from "framer-motion";
import { BookOpenCheck, Check, ClipboardCheck, FilePenLine, GraduationCap, Repeat2, Timer } from "lucide-react";
import type { PlanTask, TaskType } from "@/services/types";
import { cn } from "@/utils/cn";
import { hours } from "@/utils/format";

export const TASK_META: Record<TaskType, { label: string; icon: typeof Check; tone: string }> = {
  learn: { label: "Strengthen", icon: GraduationCap, tone: "text-ember" },
  revise: { label: "Revise", icon: Repeat2, tone: "text-ice" },
  practice: { label: "Practice", icon: BookOpenCheck, tone: "text-amber" },
  mock_test: { label: "Mock test", icon: Timer, tone: "text-amber" },
  assignment: { label: "Assignment", icon: ClipboardCheck, tone: "text-ember" },
  custom: { label: "Custom", icon: FilePenLine, tone: "text-muted" },
};

export function TaskCheck({ done, onToggle, label, disabled }: { done: boolean; onToggle: () => void; label: string; disabled?: boolean }) {
  return (
    <button
      role="checkbox"
      aria-checked={done}
      aria-label={label}
      disabled={disabled}
      onClick={onToggle}
      className={cn(
        "grid size-6 shrink-0 place-items-center rounded-lg border-2 transition-all",
        done ? "border-signal-line bg-signal text-signal-ink" : "border-line-strong hover:border-signal-line",
      )}
    >
      {done && (
        <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 600, damping: 20 }}>
          <Check className="size-3.5" strokeWidth={3} />
        </motion.span>
      )}
    </button>
  );
}

export function TaskItem({ task, onToggle, compact = false, busy }: { task: PlanTask; onToggle: () => void; compact?: boolean; busy?: boolean }) {
  const meta = TASK_META[task.task_type];
  const done = task.status === "completed";
  return (
    <div className={cn("flex items-start gap-3 rounded-xl px-2 py-2.5", done && "opacity-60")}>
      <TaskCheck done={done} onToggle={onToggle} disabled={busy} label={`${done ? "Mark not done" : "Mark done"}: ${task.title}`} />
      <div className="min-w-0 flex-1">
        <p className={cn("text-[14px] leading-snug text-ink", done && "line-through decoration-faint")}>{task.title}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[12px] text-faint">
          <span className={cn("inline-flex items-center gap-1", meta.tone)}>
            <meta.icon className="size-3" /> {meta.label}
          </span>
          <span>·</span>
          <span>{task.subject_code}</span>
          <span>·</span>
          <span className="numeric">{hours(task.duration_minutes)}</span>
          {!compact && task.rationale && <span className="hidden sm:inline">· {task.rationale}</span>}
        </p>
      </div>
    </div>
  );
}
