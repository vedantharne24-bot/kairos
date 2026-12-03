import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, ClipboardList, Clock3, FlaskConical, Layers, Pencil, Plus, Trash2, UserCheck } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { CollegeTag } from "@/components/college/College";
import { Button } from "@/components/ui/Button";
import { ChipGroup, Slider } from "@/components/ui/Controls";
import { SelectField, TextField } from "@/components/ui/Field";
import { ProgressBar } from "@/components/ui/Progress";
import { useToast } from "@/context/ToastContext";
import { useAfterDataChange } from "@/hooks/useRecalcToast";
import { ApiError } from "@/services/api";
import { academicApi } from "@/services/endpoints";
import type { Assessment, SubjectData } from "@/services/types";
import { cn } from "@/utils/cn";
import { hours, isoDay, pct, shortDate } from "@/utils/format";

function Section({ icon, title, hint, children, status }: { icon: ReactNode; title: string; hint?: string; children: ReactNode; status?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
      <header className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-surface-2 text-signal-line">{icon}</span>
          <div>
            <h3 className="text-[15px] font-semibold text-ink">{title}</h3>
            {hint && <p className="mt-0.5 text-[12px] leading-snug text-faint">{hint}</p>}
          </div>
        </div>
        {status}
      </header>
      {children}
    </section>
  );
}

function SavedTick({ show }: { show: boolean }) {
  return (
    <span className={cn("flex items-center gap-1 font-mono text-[10px] uppercase tracking-widest text-signal-line transition-opacity", show ? "opacity-100" : "opacity-0")} aria-live="polite">
      <Check className="size-3" /> {show ? "saved" : ""}
    </span>
  );
}

function useSaved() {
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (!saved) return;
    const id = window.setTimeout(() => setSaved(false), 2200);
    return () => window.clearTimeout(id);
  }, [saved]);
  return [saved, () => setSaved(true)] as const;
}

const COMPONENT_LABEL: Record<Assessment["component"], string> = {
  unit_test: "Unit test",
  mid_sem: "Mid-semester",
  quiz: "Quiz",
  lab: "Lab / practical",
  other: "Other",
};

/* ---------------- internal marks ---------------- */
function MarksSection({ data, compact }: { data: SubjectData; compact: boolean }) {
  const subjectId = data.subject.id;
  const after = useAfterDataChange();
  const toast = useToast();
  const { data: rows = [], refetch } = useQuery({ queryKey: ["academic", "assessments", subjectId], queryFn: () => academicApi.assessments(subjectId) });
  const internalMax = data.subject.internal_max ?? 30;
  const blank = { component: "unit_test" as Assessment["component"], title: "", marks_obtained: "", max_marks: String(internalMax), assessed_on: isoDay(new Date()) };
  const [draft, setDraft] = useState(blank);
  const [editing, setEditing] = useState<number | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const nextTitle = `Unit Test ${rows.filter((r) => r.component === "unit_test").length + 1}`;

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        component: draft.component,
        title: draft.title.trim() || (draft.component === "unit_test" ? nextTitle : COMPONENT_LABEL[draft.component]),
        marks_obtained: Number(draft.marks_obtained),
        max_marks: Number(draft.max_marks),
        assessed_on: draft.assessed_on,
      };
      return editing ? academicApi.updateAssessment(editing, body) : academicApi.addAssessment(subjectId, body);
    },
    onSuccess: (result) => {
      after(editing ? "Assessment updated" : "Assessment added", result.recalculation);
      setDraft(blank);
      setEditing(null);
      refetch();
    },
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Couldn't save the assessment", err instanceof ApiError ? err.message : undefined);
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => academicApi.deleteAssessment(id),
    onSuccess: (recalc) => {
      after("Assessment removed", recalc);
      refetch();
    },
  });

  const submit = () => {
    const next: Record<string, string> = {};
    const obtained = Number(draft.marks_obtained);
    const max = Number(draft.max_marks);
    if (draft.marks_obtained === "" || Number.isNaN(obtained) || obtained < 0) next.marks_obtained = "Enter the marks you scored.";
    if (!max || max <= 0 || max > 200) next.max_marks = "Maximum must be between 1 and 200.";
    if (!next.marks_obtained && !next.max_marks && obtained > max) next.marks_obtained = "Can't exceed the maximum.";
    if (draft.assessed_on > isoDay(new Date())) next.assessed_on = "Date can't be in the future.";
    setErrors(next);
    if (Object.keys(next).length === 0) save.mutate();
  };

  const theory = rows.filter((r) => r.component !== "lab");
  const internalPct = theory.length ? (theory.reduce((s, r) => s + r.marks_obtained, 0) / theory.reduce((s, r) => s + r.max_marks, 0)) * 100 : null;
  const locked = data.source === "college";

  if (locked) {
    return (
      <Section
        icon={<ClipboardList className="size-4" />}
        title="Internal assessments"
        hint="Entered by your teachers in the college Student Information System. New marks appear here automatically."
        status={<span className="flex items-center gap-2">{internalPct !== null && <span className="numeric text-sm text-ink">{internalPct.toFixed(0)}%</span>}<CollegeTag /></span>}
      >
        {rows.length > 0 ? (
          <ul className="divide-y divide-line rounded-xl border border-line">
            {rows.map((r) => (
              <li key={r.id} className="flex items-center gap-3 px-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13px] text-ink">{r.title}</span>
                  <span className="block text-[11px] text-faint">
                    {COMPONENT_LABEL[r.component]} · {shortDate(r.assessed_on)}
                  </span>
                </span>
                <span className="numeric text-[13px] text-ink">
                  {r.marks_obtained}/{r.max_marks}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-[13px] text-muted">No marks published yet.</p>
        )}
      </Section>
    );
  }

  return (
    <Section
      icon={<ClipboardList className="size-4" />}
      title="Internal assessments"
      hint={data.subject.has_lab ? "Unit tests, mid-sem, quizzes — and lab evaluations for the practical component." : "Unit tests, mid-semester exam and quizzes so far."}
      status={internalPct !== null ? <span className="numeric text-sm text-ink">{internalPct.toFixed(0)}%</span> : undefined}
    >
      {rows.length > 0 && (
        <ul className="mb-4 divide-y divide-line rounded-xl border border-line">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center gap-3 px-3 py-2">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] text-ink">{r.title}</span>
                <span className="block text-[11px] text-faint">
                  {COMPONENT_LABEL[r.component]} · {shortDate(r.assessed_on)}
                </span>
              </span>
              <span className="numeric text-[13px] text-ink">
                {r.marks_obtained}/{r.max_marks}
              </span>
              <button
                aria-label={`Edit ${r.title}`}
                className="rounded-lg p-1.5 text-faint hover:bg-surface-2 hover:text-ink"
                onClick={() => {
                  setEditing(r.id);
                  setDraft({ component: r.component, title: r.title, marks_obtained: String(r.marks_obtained), max_marks: String(r.max_marks), assessed_on: r.assessed_on });
                }}
              >
                <Pencil className="size-3.5" />
              </button>
              <button aria-label={`Delete ${r.title}`} className="rounded-lg p-1.5 text-faint hover:bg-ember-soft hover:text-ember" onClick={() => remove.mutate(r.id)}>
                <Trash2 className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className={cn("grid gap-3", compact ? "sm:grid-cols-[1.2fr_1fr_1fr]" : "sm:grid-cols-2 xl:grid-cols-[1.2fr_1.3fr_0.8fr_0.8fr]")}>
        <SelectField
          label="Type"
          value={draft.component}
          onChange={(e) => {
            const component = e.target.value as Assessment["component"];
            setDraft((d) => ({ ...d, component, max_marks: component === "lab" ? String(data.subject.lab_max ?? 25) : String(internalMax) }));
          }}
          options={Object.entries(COMPONENT_LABEL)
            .filter(([key]) => key !== "lab" || data.subject.has_lab)
            .map(([value, label]) => ({ value, label }))}
        />
        {!compact && <TextField label="Title" value={draft.title} placeholder={draft.component === "unit_test" ? nextTitle : COMPONENT_LABEL[draft.component]} onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))} />}
        <TextField label="Scored" type="number" inputMode="decimal" min={0} value={draft.marks_obtained} error={errors.marks_obtained} onChange={(e) => setDraft((d) => ({ ...d, marks_obtained: e.target.value }))} />
        <TextField label="Out of" type="number" inputMode="decimal" min={1} value={draft.max_marks} error={errors.max_marks} onChange={(e) => setDraft((d) => ({ ...d, max_marks: e.target.value }))} />
        {!compact && <TextField label="Date" type="date" value={draft.assessed_on} max={isoDay(new Date())} error={errors.assessed_on} onChange={(e) => setDraft((d) => ({ ...d, assessed_on: e.target.value }))} containerClassName="sm:col-span-2 xl:col-span-1" />}
      </div>
      <div className="mt-3 flex justify-end gap-2">
        {editing && (
          <Button variant="ghost" size="sm" onClick={() => { setEditing(null); setDraft(blank); setErrors({}); }}>
            Cancel
          </Button>
        )}
        <Button size="sm" variant="secondary" loading={save.isPending} icon={!save.isPending && (editing ? <Check className="size-3.5" /> : <Plus className="size-3.5" />)} onClick={submit}>
          {editing ? "Update" : "Add assessment"}
        </Button>
      </div>
    </Section>
  );
}

/* ---------------- attendance ---------------- */
function AttendanceSection({ data, compact }: { data: SubjectData; compact: boolean }) {
  const subjectId = data.subject.id;
  const after = useAfterDataChange();
  const toast = useToast();
  const [saved, markSaved] = useSaved();
  const [attended, setAttended] = useState(String(data.attendance?.attended ?? ""));
  const [held, setHeld] = useState(String(data.attendance?.held ?? ""));
  const [error, setError] = useState<string | null>(null);
  const { data: history = [], refetch } = useQuery({
    queryKey: ["academic", "attendance", subjectId],
    queryFn: () => academicApi.attendance(subjectId),
    enabled: !compact,
  });
  const a = Number(attended);
  const h = Number(held);
  const valid = attended !== "" && held !== "" && h > 0 && a >= 0 && a <= h;
  const live = valid ? (a / h) * 100 : null;
  const dirty = String(data.attendance?.attended ?? "") !== attended || String(data.attendance?.held ?? "") !== held;

  const save = useMutation({
    mutationFn: () => academicApi.saveAttendance(subjectId, a, h),
    onSuccess: (r) => {
      after("Attendance saved", r.recalculation);
      markSaved();
      refetch();
    },
    onError: (err) => toast.error("Couldn't save attendance", err instanceof ApiError ? err.message : undefined),
  });
  const remove = useMutation({ mutationFn: academicApi.deleteAttendance, onSuccess: (r) => { after("Snapshot removed", r); refetch(); } });

  if (data.source === "college") {
    const current = data.features.attendance_pct ?? null;
    return (
      <Section icon={<UserCheck className="size-4" />} title="Attendance" hint="Counted lecture by lecture in the college register (check-in codes and roll calls)." status={<CollegeTag />}>
        <p className="numeric text-[22px] text-ink">
          {data.attendance ? `${data.attendance.attended} / ${data.attendance.held}` : "—"}
          <span className="ml-2 text-[13px] text-muted">lectures</span>
        </p>
        <div className="mt-2 flex items-center gap-3">
          <ProgressBar value={(current ?? 0) / 100} color={current !== null && current < 75 ? "var(--k-ember)" : "var(--k-signal-line)"} className="flex-1" label="Attendance" />
          <span className={cn("numeric w-12 text-right text-sm", current !== null && current < 75 ? "text-ember" : "text-ink")}>{current === null ? "—" : `${current.toFixed(0)}%`}</span>
        </div>
        {current !== null && current < 75 && <p className="mt-2 text-[12px] text-amber">Below 75% — many institutions require this for exam eligibility.</p>}
        {!compact && history.length > 1 && (
          <details className="mt-3 text-[12px]">
            <summary className="cursor-pointer text-muted hover:text-ink">Week by week ({history.length})</summary>
            <ul className="mt-2 space-y-1">
              {[...history].reverse().map((r) => (
                <li key={r.id} className="flex items-center justify-between rounded-lg px-2 py-1 hover:bg-surface-2">
                  <span className="text-faint">{shortDate(r.recorded_on)}</span>
                  <span className="numeric text-ink">
                    {r.lectures_attended}/{r.lectures_held} · {((r.lectures_attended / r.lectures_held) * 100).toFixed(0)}%
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </Section>
    );
  }

  return (
    <Section icon={<UserCheck className="size-4" />} title="Attendance" hint="Lectures attended out of lectures held so far (cumulative)." status={<SavedTick show={saved} />}>
      <div className="grid grid-cols-2 gap-3">
        <TextField label="Attended" type="number" inputMode="numeric" min={0} value={attended} onChange={(e) => { setAttended(e.target.value); setError(null); }} />
        <TextField label="Held" type="number" inputMode="numeric" min={1} value={held} onChange={(e) => { setHeld(e.target.value); setError(null); }} />
      </div>
      <div className="mt-3 flex items-center gap-3">
        <ProgressBar value={(live ?? 0) / 100} color={live !== null && live < 75 ? "var(--k-ember)" : "var(--k-signal-line)"} className="flex-1" label="Attendance" />
        <span className={cn("numeric w-12 text-right text-sm", live !== null && live < 75 ? "text-ember" : "text-ink")}>{live === null ? "—" : `${live.toFixed(0)}%`}</span>
      </div>
      {attended !== "" && held !== "" && !valid && <p className="mt-2 text-[12px] font-medium text-ember">Attended can't exceed held, and held must be at least 1.</p>}
      {error && <p className="mt-2 text-[12px] text-ember">{error}</p>}
      {live !== null && live < 75 && <p className="mt-2 text-[12px] text-amber">Below 75% — many institutions require this for exam eligibility.</p>}
      <div className="mt-3 flex justify-end">
        <Button size="sm" variant="secondary" disabled={!valid || !dirty} loading={save.isPending} onClick={() => save.mutate()}>
          Save attendance
        </Button>
      </div>
      {!compact && history.length > 0 && (
        <details className="mt-3 text-[12px]">
          <summary className="cursor-pointer text-muted hover:text-ink">History ({history.length} snapshots)</summary>
          <ul className="mt-2 space-y-1">
            {[...history].reverse().map((r) => (
              <li key={r.id} className="flex items-center justify-between rounded-lg px-2 py-1 hover:bg-surface-2">
                <span className="text-faint">{shortDate(r.recorded_on)}</span>
                <span className="numeric text-ink">
                  {r.lectures_attended}/{r.lectures_held} · {((r.lectures_attended / r.lectures_held) * 100).toFixed(0)}%
                </span>
                <button aria-label="Delete snapshot" className="rounded p-1 text-faint hover:text-ember" onClick={() => remove.mutate(r.id)}>
                  <Trash2 className="size-3" />
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </Section>
  );
}

/* ---------------- assignments ---------------- */
function AssignmentsSection({ data }: { data: SubjectData }) {
  const subjectId = data.subject.id;
  const after = useAfterDataChange();
  const toast = useToast();
  const [saved, markSaved] = useSaved();
  const [done, setDone] = useState(data.assignments?.completed ?? 0);
  const [total, setTotal] = useState(data.assignments?.total ?? 0);
  const dirty = done !== (data.assignments?.completed ?? 0) || total !== (data.assignments?.total ?? 0) || !data.assignments;
  const valid = total >= 0 && done >= 0 && done <= total;
  const save = useMutation({
    mutationFn: () => academicApi.saveAssignments(subjectId, done, total),
    onSuccess: (r) => {
      after("Assignments saved", r.recalculation);
      markSaved();
    },
    onError: (err) => toast.error("Couldn't save assignments", err instanceof ApiError ? err.message : undefined),
  });
  const Stepper = ({ label, value, set, min, max }: { label: string; value: number; set: (v: number) => void; min: number; max: number }) => (
    <div>
      <p className="mb-1.5 text-[13px] font-medium text-ink">{label}</p>
      <div className="flex items-center rounded-[var(--radius-field)] border border-line-strong bg-surface">
        <button type="button" aria-label={`Decrease ${label}`} className="px-3 py-2 text-lg text-muted hover:text-ink disabled:opacity-30" disabled={value <= min} onClick={() => set(value - 1)}>
          −
        </button>
        <span className="numeric flex-1 text-center text-[15px] text-ink" aria-live="polite">
          {value}
        </span>
        <button type="button" aria-label={`Increase ${label}`} className="px-3 py-2 text-lg text-muted hover:text-ink disabled:opacity-30" disabled={value >= max} onClick={() => set(value + 1)}>
          +
        </button>
      </div>
    </div>
  );
  if (data.source === "college") {
    const given = data.assignments?.total ?? 0;
    const submitted = data.assignments?.completed ?? 0;
    return (
      <Section icon={<Layers className="size-4" />} title="Assignments" hint="From the Assignment Portal: released so far, and what you've submitted." status={<CollegeTag />}>
        <p className="numeric text-[22px] text-ink">
          {submitted} / {given}
          <span className="ml-2 text-[13px] text-muted">submitted</span>
        </p>
        <p className={cn("mt-2 text-[12px]", given - submitted > 0 ? "text-amber" : "text-faint")}>
          {given === 0 ? "No assignments released yet." : given - submitted > 0 ? `${given - submitted} not submitted yet · ${pct((submitted / given) * 100)} complete` : "Everything submitted."}
        </p>
      </Section>
    );
  }

  return (
    <Section icon={<Layers className="size-4" />} title="Assignments" hint="How many have been given so far, and how many you've submitted." status={<SavedTick show={saved} />}>
      <div className="grid grid-cols-2 gap-3">
        <Stepper label="Completed" value={done} set={setDone} min={0} max={total} />
        <Stepper label="Given so far" value={total} set={(v) => { setTotal(v); if (done > v) setDone(v); }} min={0} max={60} />
      </div>
      <div className="mt-3 flex items-center justify-between gap-3">
        <span className="text-[12px] text-faint">{total > 0 ? `${total - done} pending · ${pct((done / total) * 100)}` : "No assignments yet"}</span>
        <Button size="sm" variant="secondary" disabled={!valid || !dirty} loading={save.isPending} onClick={() => save.mutate()}>
          Save
        </Button>
      </div>
    </Section>
  );
}

/* ---------------- study time ---------------- */
function StudySection({ data, compact }: { data: SubjectData; compact: boolean }) {
  const subjectId = data.subject.id;
  const after = useAfterDataChange();
  const toast = useToast();
  const [saved, markSaved] = useSaved();
  const [estimate, setEstimate] = useState(data.self_reported_weekly_hours ?? 3);
  const [minutes, setMinutes] = useState("60");
  const [topicId, setTopicId] = useState<string>("");
  const { data: logs = [], refetch } = useQuery({ queryKey: ["academic", "study", subjectId], queryFn: () => academicApi.studyLogs(subjectId), enabled: !compact });
  const saveEstimate = useMutation({
    mutationFn: () => academicApi.updateDetails(subjectId, { self_reported_weekly_hours: estimate }),
    onSuccess: (r) => {
      after("Weekly estimate saved", r);
      markSaved();
    },
  });
  const log = useMutation({
    mutationFn: () => academicApi.logStudy(subjectId, { minutes: Number(minutes), topic_id: topicId ? Number(topicId) : null }),
    onSuccess: (r) => {
      after(`Logged ${hours(Number(minutes))}`, r.recalculation);
      refetch();
    },
    onError: (err) => toast.error("Couldn't log the session", err instanceof ApiError ? err.message : undefined),
  });
  const remove = useMutation({ mutationFn: academicApi.deleteStudyLog, onSuccess: (r) => { after("Session removed", r); refetch(); }, onError: (err) => toast.error("Can't delete", err instanceof ApiError ? err.message : undefined) });
  const measured = data.features.study_hours_per_week;
  const sourceText: Record<string, string> = {
    log: "measured from your study log (last 14 days)",
    "log+estimate": "from your study log, blended with your estimate for earlier days",
    estimate: "from your weekly estimate",
  };
  return (
    <Section
      icon={<Clock3 className="size-4" />}
      title="Study time"
      hint={measured !== null && measured !== undefined && data.study_source ? `Model sees ${measured.toFixed(1)} h/week — ${sourceText[data.study_source] ?? ""}.` : "Your typical self-study for this subject, outside lectures."}
      status={<SavedTick show={saved} />}
    >
      <Slider label="Typical weekly self-study" value={estimate} min={0} max={15} step={0.5} onChange={setEstimate} format={(v) => `${v} h/week`} />
      <div className="mt-3 flex justify-end">
        <Button size="sm" variant="secondary" disabled={estimate === data.self_reported_weekly_hours} loading={saveEstimate.isPending} onClick={() => saveEstimate.mutate()}>
          Save estimate
        </Button>
      </div>
      {!compact && (
        <div className="mt-4 border-t border-line pt-4">
          <p className="mb-2 text-[13px] font-medium text-ink">Log a session</p>
          <div className="grid gap-3 sm:grid-cols-[1fr_1.4fr_auto] sm:items-end">
            <SelectField label="Duration" value={minutes} onChange={(e) => setMinutes(e.target.value)} options={[30, 45, 60, 90, 120, 180].map((m) => ({ value: m, label: hours(m) }))} />
            <SelectField label="Topic (optional)" value={topicId} onChange={(e) => setTopicId(e.target.value)} options={[{ value: "", label: "General" }, ...data.topics.map((t) => ({ value: t.id, label: t.name }))]} />
            <Button size="md" loading={log.isPending} onClick={() => log.mutate()} icon={!log.isPending && <Plus className="size-4" />}>
              Log today
            </Button>
          </div>
          {logs.length > 0 && (
            <ul className="mt-3 max-h-48 space-y-1 overflow-y-auto pr-1 text-[12px] scrollbar-thin">
              {logs.slice(0, 20).map((l) => (
                <li key={l.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-1 hover:bg-surface-2">
                  <span className="text-faint">{shortDate(l.studied_on)}</span>
                  <span className="min-w-0 flex-1 truncate text-muted">{l.source === "plan_task" ? `Plan · ${l.note}` : l.note || "Session"}</span>
                  <span className="numeric text-ink">{hours(l.minutes)}</span>
                  {l.source !== "plan_task" && (
                    <button aria-label="Delete session" className="rounded p-1 text-faint hover:text-ember" onClick={() => remove.mutate(l.id)}>
                      <Trash2 className="size-3" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Section>
  );
}

/* ---------------- prerequisite ---------------- */
function PrerequisiteSection({ data }: { data: SubjectData }) {
  const after = useAfterDataChange();
  const [saved, markSaved] = useSaved();
  const [value, setValue] = useState(data.prerequisite_pct !== null ? String(data.prerequisite_pct) : "");
  const n = Number(value);
  const valid = value === "" || (n >= 0 && n <= 100);
  const save = useMutation({
    mutationFn: () => academicApi.updateDetails(data.subject.id, { prerequisite_pct: value === "" ? null : n }),
    onSuccess: (r) => {
      after("Saved", r);
      markSaved();
    },
  });
  if (data.source === "college") {
    return (
      <Section icon={<FlaskConical className="size-4" />} title="Prerequisite subject" hint="Your result in the earlier subject this one builds on, from your marksheet." status={<CollegeTag />}>
        <p className="numeric text-[15px] text-ink">{data.prerequisite_pct !== null ? `${data.prerequisite_pct}%` : "No prerequisite for this subject"}</p>
      </Section>
    );
  }

  return (
    <Section icon={<FlaskConical className="size-4" />} title="Prerequisite subject (optional)" hint="Your exam percentage in the subject this one builds on, if any." status={<SavedTick show={saved} />}>
      <div className="flex items-end gap-3">
        <TextField
          label="Exam percentage"
          type="number"
          suffix="%"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          error={!valid ? "Between 0 and 100." : undefined}
          containerClassName="flex-1"
          tooltip="For example, Data Structures for DBMS. Leave empty if there's no prerequisite — the model handles missing values."
        />
        <Button size="md" variant="secondary" disabled={!valid || value === String(data.prerequisite_pct ?? "")} loading={save.isPending} onClick={() => save.mutate()}>
          Save
        </Button>
      </div>
    </Section>
  );
}

/* ---------------- topics ---------------- */
const CONFIDENCE = [
  { value: 1, label: "Lost", tone: "ember" as const },
  { value: 2, label: "Shaky", tone: "ember" as const },
  { value: 3, label: "Okay", tone: "amber" as const },
  { value: 4, label: "Good", tone: "signal" as const },
  { value: 5, label: "Strong", tone: "signal" as const },
];

export function TopicsSection({ data }: { data: SubjectData }) {
  const after = useAfterDataChange();
  const [local, setLocal] = useState<Record<number, number | null>>(() => Object.fromEntries(data.topics.map((t) => [t.id, t.confidence])));
  const rate = useMutation({ mutationFn: ({ id, value }: { id: number; value: number }) => academicApi.rateTopic(id, value), onSuccess: () => after("Topic confidence saved") });
  return (
    <Section
      icon={<Layers className="size-4" />}
      title="Topic confidence"
      hint={
        data.source === "college"
          ? "Pre-filled from your graded assignments and quizzes on each unit. Change any level to your own view — weak topics are prioritised in your study plan."
          : "How confident do you feel about each unit? Weak topics are prioritised in your study plan."
      }
    >
      <ul className="space-y-3">
        {data.topics.map((t) => (
          <li key={t.id} className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <span className="text-[13px] text-ink">
              <span className="numeric mr-2 text-faint">U{t.unit_no}</span>
              {t.name}
              <span className="ml-2 text-[11px] text-faint">{t.weightage_pct}%</span>
              {t.confidence_source === "college" && (
                <span className="ml-2 font-mono text-[10px] uppercase tracking-widest text-ice" title="Estimated from your graded assignments and quizzes on this unit. Tap a level to set your own.">
                  from your scores
                </span>
              )}
            </span>
            <ChipGroup
              label={`Confidence in ${t.name}`}
              options={CONFIDENCE}
              selected={local[t.id] ? [local[t.id] as number] : []}
              onToggle={(value) => {
                setLocal((l) => ({ ...l, [t.id]: value }));
                rate.mutate({ id: t.id, value });
              }}
            />
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function SubjectEditor({ data, compact = false }: { data: SubjectData; compact?: boolean }) {
  const key = useMemo(() => `${data.subject.id}`, [data.subject.id]);
  return (
    <div className="space-y-4" key={key}>
      <MarksSection data={data} compact={compact} />
      <div className="grid gap-4 lg:grid-cols-2">
        <AttendanceSection data={data} compact={compact} />
        <AssignmentsSection data={data} />
      </div>
      <StudySection data={data} compact={compact} />
      {!compact && <TopicsSection data={data} />}
      <PrerequisiteSection data={data} />
    </div>
  );
}
