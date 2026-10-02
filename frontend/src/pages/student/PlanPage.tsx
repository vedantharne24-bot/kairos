import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { CalendarPlus, MoreHorizontal, Plus, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { TASK_META, TaskCheck } from "@/components/domain/TaskItem";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ChipGroup } from "@/components/ui/Controls";
import { SelectField, TextField } from "@/components/ui/Field";
import { Modal } from "@/components/ui/Overlay";
import { ProgressBar, ProgressRing } from "@/components/ui/Progress";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { useTaskMutation } from "@/hooks/useTaskMutation";
import { ApiError } from "@/services/api";
import { academicApi, planApi } from "@/services/endpoints";
import type { PlanTask, StudyPlan } from "@/services/types";
import { cn } from "@/utils/cn";
import { hours, isoDay, longWeekday, parseDay, shortDate, weekday } from "@/utils/format";

const CONFIDENCE = [
  { value: 1, label: "Lost", tone: "ember" as const },
  { value: 2, label: "Shaky", tone: "ember" as const },
  { value: 3, label: "Okay", tone: "amber" as const },
  { value: 4, label: "Good", tone: "signal" as const },
  { value: 5, label: "Strong", tone: "signal" as const },
];

function days(plan: StudyPlan): string[] {
  const start = parseDay(plan.week_start);
  return Array.from({ length: 7 }, (_, i) => isoDay(new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)));
}

function TaskCard({ task, plan }: { task: PlanTask; plan: StudyPlan }) {
  const mutation = useTaskMutation();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [menu, setMenu] = useState(false);
  const [askConfidence, setAskConfidence] = useState(false);
  const meta = TASK_META[task.task_type];
  const done = task.status === "completed";
  const remove = useMutation({
    mutationFn: () => planApi.deleteTask(task.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["plan"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.push({ title: "Task removed" });
    },
    onError: (err) => toast.error("Can't remove", err instanceof ApiError ? err.message : undefined),
  });
  const toggle = () => {
    mutation.mutate(
      { task, changes: { status: done ? "pending" : "completed" } },
      { onSuccess: () => !done && task.topic_id && setAskConfidence(true) },
    );
  };
  return (
    <motion.li layout initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }} className={cn("rounded-2xl border bg-surface p-3 transition-colors", done ? "border-signal-line/30" : "border-line hover:border-line-strong")}>
      <div className="flex items-start gap-2.5">
        <TaskCheck done={done} onToggle={toggle} disabled={mutation.isPending} label={`${done ? "Mark not done" : "Mark done"}: ${task.title}`} />
        <div className="min-w-0 flex-1">
          <p className={cn("text-[13px] font-medium leading-snug text-ink", done && "text-muted line-through decoration-faint")}>{task.title}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-[11px] text-faint">
            <span className={cn("inline-flex items-center gap-1", meta.tone)}>
              <meta.icon className="size-3" /> {meta.label}
            </span>
            · <span>{task.subject_code}</span> · <span className="numeric">{hours(task.duration_minutes)}</span>
          </p>
        </div>
        <button aria-label={`Options for ${task.title}`} aria-expanded={menu} onClick={() => setMenu(!menu)} className="rounded-lg p-1 text-faint hover:bg-surface-2 hover:text-ink">
          <MoreHorizontal className="size-4" />
        </button>
      </div>
      {task.rationale && !done && <p className="mt-2 pl-8 text-[11.5px] leading-snug text-muted">{task.rationale}</p>}
      <AnimatePresence>
        {askConfidence && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <p className="mb-1.5 mt-3 pl-8 text-[12px] text-ink">How confident do you feel about {task.topic_name} now?</p>
            <div className="pl-8">
              <ChipGroup
                label="Topic confidence"
                options={CONFIDENCE}
                selected={[]}
                onToggle={(value) => {
                  mutation.mutate({ task, changes: { confidence: value } });
                  setAskConfidence(false);
                }}
              />
            </div>
          </motion.div>
        )}
        {menu && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="mt-3 grid grid-cols-2 gap-2 border-t border-line pt-3">
              <SelectField
                label="Move to"
                value={task.scheduled_date}
                onChange={(e) => mutation.mutate({ task, changes: { scheduled_date: e.target.value } })}
                options={days(plan).map((d) => ({ value: d, label: `${weekday(d)} ${shortDate(d)}` }))}
              />
              <SelectField
                label="Duration"
                value={String(task.duration_minutes)}
                disabled={done}
                onChange={(e) => mutation.mutate({ task, changes: { duration_minutes: Number(e.target.value) } })}
                options={[...new Set([30, 45, 60, 90, 120, 180, task.duration_minutes])].sort((a, b) => a - b).map((m) => ({ value: String(m), label: hours(m) }))}
              />
            </div>
            {!done && (
              <button onClick={() => remove.mutate()} className="mt-2 flex items-center gap-1.5 rounded-lg px-1 py-1 text-[12px] text-ember hover:underline">
                <Trash2 className="size-3.5" /> Remove task
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </motion.li>
  );
}

function AddTaskModal({ open, onClose, plan }: { open: boolean; onClose: () => void; plan: StudyPlan }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data: subjects = [] } = useQuery({ queryKey: ["academic", "subjects"], queryFn: academicApi.subjects, enabled: open });
  const today = isoDay(new Date());
  const planDays = days(plan);
  const [form, setForm] = useState({ subject_id: "", title: "", scheduled_date: planDays.includes(today) ? today : plan.week_start, duration_minutes: "60" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const create = useMutation({
    mutationFn: () => planApi.addTask({ subject_id: Number(form.subject_id), title: form.title.trim(), scheduled_date: form.scheduled_date, duration_minutes: Number(form.duration_minutes) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["plan"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Task added");
      setForm((f) => ({ ...f, title: "" }));
      onClose();
    },
    onError: (err) => toast.error("Couldn't add the task", err instanceof ApiError ? err.message : undefined),
  });
  const submit = () => {
    const e: Record<string, string> = {};
    if (!form.subject_id) e.subject_id = "Choose a subject.";
    if (!form.title.trim()) e.title = "Describe the task.";
    setErrors(e);
    if (!Object.keys(e).length) create.mutate();
  };
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add a study task"
      description="Custom tasks count towards your plan progress and study log."
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} loading={create.isPending} icon={<Plus className="size-4" />}>Add task</Button>
        </>
      }
    >
      <div className="grid gap-4">
        <SelectField label="Subject" placeholder="Choose a subject" value={form.subject_id} error={errors.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })} options={subjects.map((s) => ({ value: s.subject.id, label: s.subject.name }))} />
        <TextField label="Task" value={form.title} error={errors.title} placeholder="e.g. Solve 2018 question paper" onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="Day" value={form.scheduled_date} onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })} options={planDays.map((d) => ({ value: d, label: `${weekday(d)} ${shortDate(d)}` }))} />
          <SelectField label="Duration" value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} options={[30, 45, 60, 90, 120].map((m) => ({ value: String(m), label: hours(m) }))} />
        </div>
      </div>
    </Modal>
  );
}

export default function PlanPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const { data: plan, isLoading, error, refetch } = useQuery({ queryKey: ["plan", "current"], queryFn: planApi.current, retry: false });
  const [adding, setAdding] = useState(false);
  const generate = useMutation({
    mutationFn: planApi.generate,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["plan"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.push({ tone: "signal", title: "New 7-day plan generated", description: "Built from your latest prediction and topic confidence." });
    },
    onError: (err) => toast.error("Couldn't generate a plan", err instanceof ApiError ? err.message : undefined),
  });
  const byDay = useMemo(() => {
    if (!plan) return [];
    return days(plan).map((d) => ({ day: d, tasks: plan.tasks.filter((t) => t.scheduled_date === d).sort((a, b) => a.position - b.position) }));
  }, [plan]);

  if (isLoading) return <PageSkeleton />;
  if (error instanceof ApiError && error.status === 404) {
    return (
      <>
        <PageHeader eyebrow="Study plan" title="Your week, planned." />
        <EmptyState
          icon={<CalendarPlus className="size-5" />}
          title="No study plan yet"
          description="Kairos builds a 7-day plan from your prediction, weak topics, exam dates and the hours you have."
          action={<Button loading={generate.isPending} onClick={() => generate.mutate()} icon={<Sparkles className="size-4" />}>Generate my plan</Button>}
        />
      </>
    );
  }
  if (error || !plan) return <ErrorState error={error} onRetry={() => refetch()} />;

  const today = isoDay(new Date());
  const p = plan.progress;
  const budget = plan.config.budget_minutes ?? plan.total_planned_minutes;
  return (
    <div>
      <PageHeader
        eyebrow={`Week of ${shortDate(plan.week_start)} – ${shortDate(plan.week_end)} · generated ${shortDate(plan.generated_at)}`}
        title={
          <>
            Your week, <em>planned</em>.
          </>
        }
        description="Sessions are weighted towards your highest-priority subjects and the topics you rated weakest. Ticking one off logs the study time automatically."
        actions={
          <>
            <Button variant="secondary" icon={<Plus className="size-4" />} onClick={() => setAdding(true)}>
              Add task
            </Button>
            <Button variant={plan.is_stale ? "primary" : "secondary"} icon={<RefreshCw className="size-4" />} loading={generate.isPending} onClick={() => generate.mutate()}>
              Regenerate
            </Button>
          </>
        }
      />
      {plan.is_stale && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber/30 bg-amber-soft px-4 py-3 text-[13px] text-amber">
          Your prediction has changed since this plan was built, so priorities may have shifted. Regenerating keeps completed sessions in your history.
        </div>
      )}

      <div className="mb-5 grid gap-5 lg:grid-cols-[minmax(0,320px)_1fr]">
        <Card className="flex items-center gap-5">
          <ProgressRing value={p.completion_pct / 100} size={104} stroke={9} label={`${p.completion_pct}% of planned time completed`}>
            <span className="text-center">
              <span className="numeric block text-2xl font-medium text-ink">{p.completion_pct.toFixed(0)}%</span>
              <span className="text-[10px] text-faint">done</span>
            </span>
          </ProgressRing>
          <div>
            <p className="numeric text-[15px] text-ink">
              {hours(p.minutes_completed)} <span className="text-faint">of {hours(p.minutes_planned)}</span>
            </p>
            <p className="mt-0.5 text-[13px] text-muted">
              {p.tasks_completed}/{p.tasks_total} sessions · budget {hours(budget)}
            </p>
          </div>
        </Card>
        <Card>
          <p className="eyebrow mb-3">By subject</p>
          <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2 xl:grid-cols-3">
            {p.by_subject.map((s) => (
              <div key={s.subject}>
                <div className="mb-1 flex items-baseline justify-between gap-2 text-[12px]">
                  <span className="truncate text-ink">{s.subject}</span>
                  <span className="numeric shrink-0 text-faint">
                    {Math.round(s.completed / 60 * 10) / 10}/{Math.round(s.planned / 60 * 10) / 10} h
                  </span>
                </div>
                <ProgressBar value={s.planned ? s.completed / s.planned : 0} label={`${s.subject} progress`} />
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4 2xl:grid-cols-7">
          {byDay.map(({ day, tasks }) => {
            const isToday = day === today;
            const minutes = tasks.reduce((s, t) => s + t.duration_minutes, 0);
            const past = day < today;
            return (
              <section key={day} aria-label={longWeekday(day)} className={cn("flex flex-col rounded-[20px] border p-2.5 sm:min-h-[220px]", isToday ? "border-signal-line/50 bg-signal-soft/40" : "border-line bg-surface-2/40")}>
                <header className="mb-2.5 flex items-baseline justify-between px-1.5 pt-1">
                  <span>
                    <span className={cn("block text-[13px] font-semibold", isToday ? "text-signal-line" : past ? "text-faint" : "text-ink")}>{isToday ? "Today" : weekday(day)}</span>
                    <span className="numeric text-[11px] text-faint">{shortDate(day)}</span>
                  </span>
                  <span className="numeric text-[11px] text-faint">{minutes ? hours(minutes) : "rest"}</span>
                </header>
                <ul className="flex flex-1 flex-col gap-2">
                  <AnimatePresence initial={false}>
                    {tasks.map((t) => (
                      <TaskCard key={t.id} task={t} plan={plan} />
                    ))}
                  </AnimatePresence>
                  {!tasks.length && <li className="grid flex-1 place-items-center rounded-2xl border border-dashed border-line px-2 text-center text-[11px] text-faint">No sessions</li>}
                </ul>
              </section>
            );
          })}
        </div>
      </div>
      <AddTaskModal open={adding} onClose={() => setAdding(false)} plan={plan} />
    </div>
  );
}
