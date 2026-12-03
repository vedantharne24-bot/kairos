import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BookPlus, CalendarDays, Check, Eye, GraduationCap, PencilLine, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { SubjectEditor } from "@/components/academic/SubjectEditor";
import { CollegeSyncBar, CollegeTag } from "@/components/college/College";
import { PageHeader } from "@/components/PageHeader";
import { Tag } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Segmented } from "@/components/ui/Controls";
import { TextField } from "@/components/ui/Field";
import { Modal, Sheet } from "@/components/ui/Overlay";
import { ProgressRing } from "@/components/ui/Progress";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { useAfterDataChange } from "@/hooks/useRecalcToast";
import { ApiError } from "@/services/api";
import { academicApi, studentApi } from "@/services/endpoints";
import type { SubjectData } from "@/services/types";
import { cn } from "@/utils/cn";
import { CATEGORY_LABEL, fullDate, pct } from "@/utils/format";

function MissingHints({ data }: { data: SubjectData }) {
  const missing = [
    !data.assessments.length && "internal marks",
    !data.attendance && "attendance",
    !data.assignments && "assignments",
    data.features.study_hours_per_week == null && "study time",
  ].filter(Boolean) as string[];
  if (!missing.length) return <p className="flex items-center gap-1 text-[12px] text-signal-line"><Check className="size-3.5" /> Complete</p>;
  return <p className="text-[12px] text-amber">Missing: {missing.join(", ")}</p>;
}

function SubjectCard({ data, onOpen, index }: { data: SubjectData; onOpen: () => void; index: number }) {
  const f = data.features;
  const rows = [
    { label: "Internal", value: pct(f.internal_pct ?? null), warn: (f.internal_pct ?? 100) < 50 },
    { label: "Attendance", value: data.attendance ? `${data.attendance.attended}/${data.attendance.held} · ${pct(f.attendance_pct ?? null)}` : "—", warn: (f.attendance_pct ?? 100) < 75 },
    { label: "Assignments", value: data.assignments ? `${data.assignments.completed}/${data.assignments.total}` : "—", warn: !!data.assignments && data.assignments.completed < data.assignments.total },
    { label: "Study", value: f.study_hours_per_week != null ? `${f.study_hours_per_week.toFixed(1)} h/wk` : "—", warn: false },
  ];
  return (
    <motion.button
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.04 }}
      onClick={onOpen}
      className="card group flex flex-col p-5 text-left transition-all hover:-translate-y-0.5 hover:border-line-strong hover:shadow-[var(--shadow-lift)]"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-mono text-[10px] uppercase tracking-widest text-faint">
            {data.subject.code} · {CATEGORY_LABEL[data.subject.category]} · {data.subject.credits} cr
          </p>
          <h3 className="mt-1 text-[17px] font-semibold leading-snug text-ink">{data.subject.name}</h3>
        </div>
        <ProgressRing value={data.completeness} size={44} stroke={4} label={`${Math.round(data.completeness * 100)}% complete`}>
          <span className="numeric text-[10px] text-ink">{Math.round(data.completeness * 100)}</span>
        </ProgressRing>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2.5">
        {rows.map((r) => (
          <div key={r.label}>
            <dt className="eyebrow text-[9.5px]">{r.label}</dt>
            <dd className={cn("numeric text-[14px]", r.warn ? "text-ember" : "text-ink")}>{r.value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex items-center justify-between border-t border-line pt-3">
        <MissingHints data={data} />
        <span className="flex items-center gap-1 text-[12px] text-muted group-hover:text-signal-line">
          {data.source === "college" ? (
            <>
              <Eye className="size-3.5" /> Details
            </>
          ) : (
            <>
              <PencilLine className="size-3.5" /> Edit
            </>
          )}
        </span>
      </div>
      {data.exam_date && (
        <p className="mt-2 flex items-center gap-1 text-[11px] text-faint">
          <CalendarDays className="size-3" /> Exam {fullDate(data.exam_date)}
        </p>
      )}
    </motion.button>
  );
}

function PreviousPerformanceCard() {
  const toast = useToast();
  const after = useAfterDataChange();
  const queryClient = useQueryClient();
  const { data: profile } = useQuery({ queryKey: ["profile"], queryFn: studentApi.profile });
  const [semester, setSemester] = useState("");
  const [mode, setMode] = useState<"sgpa" | "percentage">("sgpa");
  const [value, setValue] = useState("");
  const [backlogs, setBacklogs] = useState("0");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: () =>
      studentApi.savePreviousPerformance({
        semester: Number(semester),
        sgpa: mode === "sgpa" ? Number(value) : null,
        percentage: mode === "percentage" ? Number(value) : null,
        backlogs: Number(backlogs),
      }),
    onSuccess: (r) => {
      after("Previous result saved", r.recalculation);
      queryClient.invalidateQueries({ queryKey: ["profile"] });
      setValue("");
      setSemester("");
    },
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Couldn't save", err instanceof ApiError ? err.message : undefined);
    },
  });
  const remove = useMutation({
    mutationFn: studentApi.deletePreviousPerformance,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile"] });
      after("Removed");
    },
  });
  if (profile?.college.linked) {
    return (
      <Card>
        <CardHeader
          eyebrow="Previous performance"
          title="Earlier semesters"
          description="Declared results from your college record. Your most recent semester is a model input (SGPA converted with (SGPA − 0.75) × 10)."
          action={<CollegeTag />}
        />
        <ul className="space-y-1.5">
          {profile.previous_performance.map((p) => (
            <li key={p.id} className="flex items-center justify-between rounded-xl border border-line px-3 py-2 text-[13px]">
              <span className="text-ink">Semester {p.semester}</span>
              <span className="numeric text-muted">
                {p.sgpa != null ? `SGPA ${p.sgpa}` : `${p.percentage}%`} · {p.backlogs} backlog{p.backlogs === 1 ? "" : "s"}
              </span>
            </li>
          ))}
          {!profile.previous_performance.length && <li className="text-[13px] text-muted">No results declared yet.</li>}
        </ul>
      </Card>
    );
  }

  const submit = () => {
    const e: Record<string, string> = {};
    const s = Number(semester);
    const v = Number(value);
    if (!s || s < 1 || (profile?.semester && s >= profile.semester)) e.semester = "Enter an earlier semester.";
    if (value === "" || (mode === "sgpa" ? v < 0 || v > 10 : v < 0 || v > 100)) e.value = mode === "sgpa" ? "0–10" : "0–100";
    setErrors(e);
    if (!Object.keys(e).length) save.mutate();
  };
  return (
    <Card>
      <CardHeader eyebrow="Previous performance" title="Earlier semesters" description="Your most recent semester's result is a model input (SGPA converted with (SGPA − 0.75) × 10)." />
      <ul className="mb-4 space-y-1.5">
        {profile?.previous_performance.map((p) => (
          <li key={p.id} className="flex items-center justify-between rounded-xl border border-line px-3 py-2 text-[13px]">
            <span className="text-ink">Semester {p.semester}</span>
            <span className="numeric text-muted">
              {p.sgpa != null ? `SGPA ${p.sgpa}` : `${p.percentage}%`} · {p.backlogs} backlog{p.backlogs === 1 ? "" : "s"}
            </span>
            <button aria-label={`Delete semester ${p.semester}`} onClick={() => remove.mutate(p.id)} className="rounded p-1 text-faint hover:text-ember">
              <Trash2 className="size-3.5" />
            </button>
          </li>
        ))}
        {!profile?.previous_performance.length && <li className="text-[13px] text-muted">No earlier results yet.</li>}
      </ul>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-[0.8fr_1fr_0.8fr]">
        <TextField label="Semester" type="number" value={semester} onChange={(e) => setSemester(e.target.value)} error={errors.semester} />
        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[13px] font-medium text-ink">Result</span>
            <Segmented size="sm" label="Format" value={mode} onChange={setMode} options={[{ value: "sgpa", label: "SGPA" }, { value: "percentage", label: "%" }]} />
          </div>
          <TextField label={<span className="sr-only">Result value</span>} type="number" value={value} onChange={(e) => setValue(e.target.value)} error={errors.value} />
        </div>
        <TextField label="Backlogs" type="number" min={0} value={backlogs} onChange={(e) => setBacklogs(e.target.value)} />
      </div>
      <div className="mt-3 flex justify-end">
        <Button size="sm" variant="secondary" icon={<Plus className="size-3.5" />} loading={save.isPending} onClick={submit}>
          Save result
        </Button>
      </div>
    </Card>
  );
}

function ManageSubjects({ open, onClose }: { open: boolean; onClose: () => void }) {
  const after = useAfterDataChange();
  const toast = useToast();
  const { data = [], refetch } = useQuery({ queryKey: ["academic", "available"], queryFn: academicApi.available, enabled: open });
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => academicApi.setEnrolment(id, active),
    onSuccess: (r) => {
      after("Subjects updated", r);
      refetch();
    },
    onError: (err) => toast.error("Couldn't update", err instanceof ApiError ? err.message : undefined),
  });
  return (
    <Modal open={open} onClose={onClose} title="Your subjects" description="Electives can be added or removed. Core subjects come from your class curriculum.">
      <ul className="space-y-2">
        {data.map((s) => (
          <li key={s.subject_id} className="flex items-center justify-between gap-3 rounded-xl border border-line px-3 py-2.5">
            <span className="min-w-0">
              <span className="block truncate text-[14px] text-ink">{s.name}</span>
              <span className="mt-0.5 flex gap-1.5">{s.is_elective ? <Tag tone="ice">Elective</Tag> : <Tag>Core</Tag>}</span>
            </span>
            <Button size="sm" variant={s.enrolled ? "secondary" : "primary"} disabled={toggle.isPending} onClick={() => toggle.mutate({ id: s.subject_id, active: !s.enrolled })}>
              {s.enrolled ? "Remove" : "Add"}
            </Button>
          </li>
        ))}
      </ul>
    </Modal>
  );
}

export default function DataPage() {
  const [params, setParams] = useSearchParams();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["academic", "subjects"], queryFn: academicApi.subjects });
  const { data: profile } = useQuery({ queryKey: ["profile"], queryFn: studentApi.profile });
  const linked = !!profile?.college.linked;
  const [manage, setManage] = useState(false);
  const openId = params.get("subject");
  const open = data?.find((s) => String(s.subject.id) === openId) ?? null;

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const overall = data.length ? data.reduce((s, d) => s + d.completeness, 0) / data.length : 0;
  return (
    <div>
      <PageHeader
        eyebrow={`Your inputs · ${Math.round(overall * 100)}% complete`}
        title={
          <>
            Everything the model <em>knows</em> about you.
          </>
        }
        description={
          linked
            ? "Marks, attendance, assignments and results arrive from your college's systems on their own. When something changes meaningfully — a new unit test, a few missed lectures, a graded assignment — your prediction recalculates automatically."
            : "Keep this current. When something changes meaningfully — a new unit test, a few missed lectures, a finished assignment — your prediction recalculates automatically."
        }
        actions={
          !linked && (
            <Button variant="secondary" icon={<BookPlus className="size-4" />} onClick={() => setManage(true)}>
              Manage subjects
            </Button>
          )
        }
      />
      {linked && profile && <CollegeSyncBar syncedAt={profile.college.synced_at} prn={profile.college.prn} className="mb-5" />}
      {data.length === 0 ? (
        <EmptyState icon={<GraduationCap className="size-5" />} title="No subjects yet" description="Add subjects from your class curriculum to begin." action={<Button onClick={() => setManage(true)}>Add subjects</Button>} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((s, i) => (
            <SubjectCard key={s.subject.id} data={s} index={i} onOpen={() => setParams({ subject: String(s.subject.id) })} />
          ))}
        </div>
      )}
      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <PreviousPerformanceCard />
        <Card className="relative overflow-hidden">
          <div className="graph-paper absolute inset-0 opacity-50" aria-hidden />
          <div className="relative">
            <CardHeader eyebrow="How your data is used" title="Model inputs, in plain terms" />
            <ul className="space-y-2.5 text-[13px] leading-relaxed text-muted">
              <li><span className="text-ink">Internal marks</span> — total of unit tests, mid-sem and quizzes as a percentage; the change from your first to latest test is the trend.</li>
              <li><span className="text-ink">Attendance & assignments</span> — your latest cumulative counts{linked ? ", straight from the college register and Assignment Portal" : ""}.</li>
              <li><span className="text-ink">Study time</span> — measured from your log over the last 14 days, blended with your weekly estimate for days before you started logging.</li>
              <li><span className="text-ink">Topic confidence</span> — not a model input; it shapes your study plan and recommendations{linked ? ". Pre-filled from your graded work on each unit until you rate it yourself" : ""}.</li>
            </ul>
          </div>
        </Card>
      </div>

      <Sheet
        open={!!open}
        onClose={() => setParams({})}
        title={open?.subject.name ?? ""}
        subtitle={open && <span>{open.subject.code} · {CATEGORY_LABEL[open.subject.category]} · {open.exam_date ? `exam ${fullDate(open.exam_date)}` : "no exam date"}</span>}
        width="max-w-2xl"
      >
        {open && <SubjectEditor data={open} />}
      </Sheet>
      <ManageSubjects open={manage} onClose={() => setManage(false)} />
    </div>
  );
}
