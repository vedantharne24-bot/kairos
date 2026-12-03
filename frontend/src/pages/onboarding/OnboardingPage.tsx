import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, ArrowRight, Bell, BookOpen, Building2, CalendarClock, Check, Cpu, Database, GraduationCap, Lock, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { SubjectEditor } from "@/components/academic/SubjectEditor";
import { CollegeLinkForm, CollegeTag, useCollegeStatus } from "@/components/college/College";
import { Logo } from "@/components/brand/Logo";
import { Tag } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { ChipGroup, Segmented, Slider, Switch } from "@/components/ui/Controls";
import { SelectField, TextField } from "@/components/ui/Field";
import { ProgressRing } from "@/components/ui/Progress";
import { ErrorState, Skeleton } from "@/components/ui/States";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { FIRST_REVEAL_KEY, useAuth } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { academicApi, metaApi, studentApi } from "@/services/endpoints";
import type { Profile, SubjectData } from "@/services/types";
import { cn } from "@/utils/cn";
import { CATEGORY_LABEL, fullDate, pct } from "@/utils/format";

const STEPS = [
  { key: "profile", label: "Profile", icon: GraduationCap },
  { key: "subjects", label: "Subjects", icon: BookOpen },
  { key: "data", label: "Academic data", icon: Cpu },
  { key: "preferences", label: "Preferences", icon: CalendarClock },
  { key: "review", label: "Review", icon: Sparkles },
];

/** When the institution's college ERP is connected, records are imported instead of typed in. */
const COLLEGE_STEPS = [
  { key: "college", label: "College record", icon: Building2 },
  { key: "imported", label: "Your records", icon: Database },
  { key: "preferences", label: "Preferences", icon: CalendarClock },
  { key: "review", label: "Review", icon: Sparkles },
];

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

function StepNav({ step, onBack, onNext, nextLabel = "Continue", loading, disabled }: { step: number; onBack: () => void; onNext: () => void; nextLabel?: string; loading?: boolean; disabled?: boolean }) {
  return (
    <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-6">
      <Button variant="ghost" onClick={onBack} disabled={step === 0} icon={<ArrowLeft className="size-4" />}>
        Back
      </Button>
      <Button onClick={onNext} loading={loading} disabled={disabled} icon={!loading && <ArrowRight className="size-4" />} className="flex-row-reverse">
        {nextLabel}
      </Button>
    </div>
  );
}

/* -------- Step 1: profile -------- */
function ProfileStep({ profile, onDone }: { profile: Profile; onDone: () => void }) {
  const toast = useToast();
  const { data: classes, isLoading } = useQuery({ queryKey: ["meta", "classes"], queryFn: metaApi.classes });
  const previous = profile.previous_performance.at(-1);
  const [classId, setClassId] = useState<string>(profile.class_section ? String(profile.class_section.id) : "");
  const [roll, setRoll] = useState(profile.roll_number ?? "");
  const [mode, setMode] = useState<"sgpa" | "percentage">(previous?.percentage != null && previous.sgpa == null ? "percentage" : "sgpa");
  const [prevValue, setPrevValue] = useState(previous ? String(previous.sgpa ?? previous.percentage ?? "") : "");
  const [target, setTarget] = useState(profile.target_score);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const selected = classes?.find((c) => String(c.id) === classId);

  const save = useMutation({
    mutationFn: async () => {
      await studentApi.joinClass(Number(classId), roll.trim());
      if (prevValue !== "" && selected && selected.semester > 1) {
        const v = Number(prevValue);
        await studentApi.savePreviousPerformance({
          semester: selected.semester - 1,
          sgpa: mode === "sgpa" ? v : null,
          percentage: mode === "percentage" ? v : null,
        });
      }
      await studentApi.updateProfile({ target_score: target, onboarding_step: 1 });
    },
    onSuccess: onDone,
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Couldn't save your profile", err instanceof ApiError ? err.message : undefined);
    },
  });

  const next = () => {
    const e: Record<string, string> = {};
    if (!classId) e.class = "Choose your class.";
    if (!/^[A-Za-z0-9\-/]{1,20}$/.test(roll.trim())) e.roll_number = "Use letters, numbers, - or / (max 20).";
    if (prevValue !== "") {
      const v = Number(prevValue);
      if (mode === "sgpa" && !(v >= 0 && v <= 10)) e.previous = "SGPA is between 0 and 10.";
      if (mode === "percentage" && !(v >= 0 && v <= 100)) e.previous = "Percentage is between 0 and 100.";
    }
    setErrors(e);
    if (!Object.keys(e).length) save.mutate();
  };

  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">Let's set up your academic profile.</h2>
      <p className="mt-2 text-muted">Your class determines your subjects and exam dates — no need to type them in.</p>
      <div className="mt-8 grid gap-5 sm:grid-cols-2">
        {isLoading ? (
          <Skeleton className="h-16 sm:col-span-2" />
        ) : (
          <SelectField
            label="Class"
            value={classId}
            placeholder="Select your class"
            error={errors.class}
            onChange={(e) => setClassId(e.target.value)}
            options={(classes ?? []).map((c) => ({ value: c.id, label: `${c.code} — ${c.name} (Sem ${c.semester})` }))}
            className="sm:col-span-2"
          />
        )}
        {selected && (
          <p className="-mt-3 text-[12px] text-faint sm:col-span-2">
            {selected.institution} · {selected.program} · {selected.academic_year}
          </p>
        )}
        <TextField label="Roll number" value={roll} onChange={(e) => setRoll(e.target.value)} error={errors.roll_number} placeholder="e.g. TA-21" />
        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[13px] font-medium text-ink">Previous semester result</span>
            <Segmented size="sm" label="Result format" value={mode} onChange={setMode} options={[{ value: "sgpa", label: "SGPA" }, { value: "percentage", label: "%" }]} />
          </div>
          <TextField
            label={<span className="sr-only">Previous semester {mode}</span>}
            type="number"
            inputMode="decimal"
            value={prevValue}
            onChange={(e) => setPrevValue(e.target.value)}
            error={errors.previous}
            suffix={mode === "sgpa" ? "/ 10" : "%"}
            placeholder={mode === "sgpa" ? "8.1" : "73.5"}
            hint="Optional, but it improves the prediction."
          />
        </div>
        <div className="sm:col-span-2">
          <Slider
            label="Your target score per subject"
            value={target}
            min={40}
            max={100}
            onChange={setTarget}
            format={(v) => `${v}/100`}
            hint="Kairos measures your gap to this target when ranking what to work on first."
          />
        </div>
      </div>
      <StepNav step={0} onBack={() => undefined} onNext={next} loading={save.isPending} />
    </div>
  );
}

/* -------- Step 2: subjects -------- */
function SubjectsStep({ onBack, onDone }: { onBack: () => void; onDone: () => void }) {
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["academic", "available"], queryFn: academicApi.available });
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => academicApi.setEnrolment(id, active),
    onSuccess: () => {
      refetch();
      queryClient.invalidateQueries({ queryKey: ["academic"] });
    },
  });
  const enrolled = (data ?? []).filter((s) => s.enrolled).length;
  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">These are your subjects this semester.</h2>
      <p className="mt-2 text-muted">Core subjects are added automatically. Choose any electives you've taken.</p>
      <div className="mt-8 space-y-2">
        {isLoading && <Skeleton className="h-64" />}
        {error && <ErrorState error={error} onRetry={() => refetch()} />}
        {data?.map((s) => (
          <label
            key={s.subject_id}
            className={cn(
              "flex cursor-pointer items-center gap-4 rounded-2xl border p-4 transition-colors",
              s.enrolled ? "border-signal-line/40 bg-signal-soft/50" : "border-line bg-surface hover:border-line-strong",
            )}
          >
            <input
              type="checkbox"
              className="size-4 accent-[var(--k-signal-line)]"
              checked={s.enrolled}
              disabled={!s.is_elective || toggle.isPending}
              onChange={(e) => toggle.mutate({ id: s.subject_id, active: e.target.checked })}
            />
            <span className="min-w-0 flex-1">
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-ink">{s.name}</span>
                {s.is_elective ? <Tag tone="ice">Elective</Tag> : <Tag>Core</Tag>}
                {s.has_lab && <Tag>Lab</Tag>}
              </span>
              <span className="mt-0.5 block text-[12px] text-faint">
                {s.code} · {CATEGORY_LABEL[s.category]} · {s.credits} credits
              </span>
            </span>
            {s.exam_date && (
              <span className="hidden text-right sm:block">
                <span className="eyebrow block text-[9px]">Exam</span>
                <span className="numeric text-[13px] text-ink">{fullDate(s.exam_date)}</span>
              </span>
            )}
          </label>
        ))}
      </div>
      <StepNav step={1} onBack={onBack} onNext={onDone} disabled={enrolled === 0} nextLabel={`Continue with ${enrolled} subject${enrolled === 1 ? "" : "s"}`} />
    </div>
  );
}

/* -------- Step 3: academic data -------- */
function DataStep({ onBack, onDone }: { onBack: () => void; onDone: () => void }) {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["academic", "subjects"], queryFn: academicApi.subjects });
  const [active, setActive] = useState(0);
  const subjects: SubjectData[] = data ?? [];
  const current = subjects[active];
  const filled = subjects.filter((s) => s.completeness >= 0.5).length;
  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">Add what you know so far.</h2>
      <p className="mt-2 text-muted">
        Marks, attendance, assignments and study time for each subject. Partial data is fine — the model fills gaps with typical values and
        tells you how reliable the result is.
      </p>
      {isLoading && <Skeleton className="mt-8 h-96" />}
      {error && <ErrorState error={error} onRetry={() => refetch()} className="mt-8" />}
      {current && (
        <div className="mt-8 grid gap-5 lg:grid-cols-[240px_1fr]">
          <nav aria-label="Subjects" className="flex gap-2 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible">
            {subjects.map((s, i) => (
              <button
                key={s.subject.id}
                onClick={() => setActive(i)}
                className={cn(
                  "flex shrink-0 items-center gap-3 rounded-2xl border px-3 py-2.5 text-left transition-colors",
                  i === active ? "border-signal-line/50 bg-surface shadow-[var(--shadow-card)]" : "border-line hover:bg-surface-2",
                )}
              >
                <ProgressRing value={s.completeness} size={34} stroke={3.5} label={`${Math.round(s.completeness * 100)}% complete`}>
                  {s.completeness === 1 ? <Check className="size-3.5 text-signal-line" /> : <span className="numeric text-[9px] text-muted">{Math.round(s.completeness * 100)}</span>}
                </ProgressRing>
                <span className="min-w-0">
                  <span className="block max-w-[160px] truncate text-[13px] font-medium text-ink">{s.subject.name}</span>
                  <span className="block font-mono text-[10px] uppercase tracking-widest text-faint">{s.subject.code}</span>
                </span>
              </button>
            ))}
          </nav>
          <div>
            <div className="mb-4 flex items-center justify-between">
              <p className="eyebrow">
                Subject {active + 1} of {subjects.length}
              </p>
              {active < subjects.length - 1 && (
                <button className="text-[13px] font-medium text-signal-line hover:underline" onClick={() => setActive(active + 1)}>
                  Next subject →
                </button>
              )}
            </div>
            <SubjectEditor data={current} compact />
          </div>
        </div>
      )}
      <StepNav step={2} onBack={onBack} onNext={onDone} disabled={filled === 0} nextLabel={filled === 0 ? "Add data for at least one subject" : "Continue"} />
    </div>
  );
}

/* -------- College flow, step 1: link the college record -------- */
function CollegeStep({ profile, institution, onDone }: { profile: Profile; institution: string | null; onDone: () => void }) {
  const name = institution ?? "your college";
  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">Connect your college record.</h2>
      <p className="mt-2 max-w-2xl text-muted">
        {name} already keeps your attendance, marks, assignments and results. Link once with your name and PRN — Kairos imports everything and keeps it up to
        date automatically. There's nothing to type in.
      </p>
      <div className="mt-8">
        <CollegeLinkForm role="student" defaultName={profile.full_name} institution={institution} onLinked={() => onDone()} />
      </div>
      <p className="mt-8 border-t border-line pt-4 text-[12px] text-faint">
        Kairos works from {name}'s records. If yours can't be found, ask the college office to check your PRN and name.
      </p>
    </div>
  );
}

/* -------- College flow, step 2: what was imported -------- */
function ImportedStep({ profile, onDone }: { profile: Profile; onDone: () => void }) {
  const toast = useToast();
  const { data: subjects = [], isLoading } = useQuery({ queryKey: ["academic", "subjects"], queryFn: academicApi.subjects });
  const [target, setTarget] = useState(profile.target_score);
  const previous = profile.previous_performance.at(-1);
  const save = useMutation({
    mutationFn: () => studentApi.updateProfile({ target_score: target, onboarding_step: 3 }),
    onSuccess: onDone,
    onError: (err) => toast.error("Couldn't save", err instanceof ApiError ? err.message : undefined),
  });
  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">Here's what your college shared.</h2>
      <p className="mt-2 text-muted">
        {profile.class_section?.name} · roll {profile.roll_number} · PRN <span className="font-mono">{profile.college.prn}</span>
        {previous && <> · semester {previous.semester} SGPA {previous.sgpa ?? "—"}</>}
      </p>
      {isLoading ? (
        <Skeleton className="mt-8 h-64" />
      ) : (
        <ul className="mt-8 grid gap-3 sm:grid-cols-2">
          {subjects.map((s) => (
            <li key={s.subject.id} className="rounded-2xl border border-line bg-surface p-4">
              <div className="flex items-start justify-between gap-2">
                <span className="min-w-0">
                  <span className="block truncate text-[14px] font-medium text-ink">{s.subject.name}</span>
                  <span className="block text-[11px] text-faint">{s.exam_date ? `Exam ${fullDate(s.exam_date)}` : s.subject.code}</span>
                </span>
                <CollegeTag label="Synced" />
              </div>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-[12px]">
                <div>
                  <dt className="eyebrow text-[9px]">Attendance</dt>
                  <dd className={cn("numeric", (s.features.attendance_pct ?? 100) < 75 ? "text-ember" : "text-ink")}>
                    {s.attendance ? `${s.attendance.attended}/${s.attendance.held}` : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="eyebrow text-[9px]">Internal</dt>
                  <dd className="numeric text-ink">{pct(s.features.internal_pct ?? null)}</dd>
                </div>
                <div>
                  <dt className="eyebrow text-[9px]">Assignments</dt>
                  <dd className="numeric text-ink">{s.assignments ? `${s.assignments.completed}/${s.assignments.total}` : "—"}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-[12px] text-faint">Wrong somewhere? Ask your teacher to correct it in the college system — Kairos picks the change up automatically.</p>
      <div className="mt-6">
        <Slider
          label="Your target score per subject"
          value={target}
          min={40}
          max={100}
          onChange={setTarget}
          format={(v) => `${v}/100`}
          hint="Kairos measures your gap to this target when ranking what to work on first."
        />
      </div>
      <StepNav step={0} onBack={() => undefined} onNext={() => save.mutate()} loading={save.isPending} nextLabel="Looks right — continue" />
    </div>
  );
}

/* -------- Step 4: preferences -------- */
function PreferencesStep({ profile, onBack, onDone }: { profile: Profile; onBack: () => void; onDone: () => void }) {
  const toast = useToast();
  const [hoursAvail, setHours] = useState(profile.weekly_study_hours_available);
  const [days, setDays] = useState<string[]>(profile.study_days);
  const [session, setSession] = useState(String(profile.session_minutes));
  const [email, setEmail] = useState(profile.notify_email);
  const [whatsapp, setWhatsapp] = useState(profile.notify_whatsapp);
  const [phone, setPhone] = useState(profile.phone ?? "");
  const [share, setShare] = useState(profile.share_with_faculty);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: () =>
      studentApi.updateProfile({
        weekly_study_hours_available: hoursAvail,
        study_days: days,
        session_minutes: Number(session),
        notify_email: email,
        notify_whatsapp: whatsapp,
        phone: whatsapp ? phone : profile.phone,
        share_with_faculty: share,
        onboarding_step: 4,
      }),
    onSuccess: onDone,
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Couldn't save preferences", err instanceof ApiError ? err.message : undefined);
    },
  });
  const next = () => {
    const e: Record<string, string> = {};
    if (!days.length) e.days = "Pick at least one study day.";
    if (whatsapp && !/^\+?[0-9]{10,15}$/.test(phone)) e.phone = "Enter a 10–15 digit number.";
    setErrors(e);
    if (!Object.keys(e).length) save.mutate();
  };
  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">How do you like to study?</h2>
      <p className="mt-2 text-muted">Your study plan is built around this — you can change it any time.</p>
      <div className="mt-8 space-y-7">
        <Slider label="Time available for self-study each week" value={hoursAvail} min={2} max={40} step={1} onChange={setHours} format={(v) => `${v} h/week`} />
        <div>
          <p className="mb-2 text-[13px] font-medium text-ink">Study days</p>
          <ChipGroup
            label="Study days"
            options={DAYS.map((d) => ({ value: d, label: d[0].toUpperCase() + d.slice(1) }))}
            selected={days}
            onToggle={(d) => setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]))}
          />
          {errors.days && <p className="mt-1.5 text-[12px] text-ember">{errors.days}</p>}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-[13px] font-medium text-ink">Preferred session length</span>
          <Segmented label="Session length" value={session} onChange={setSession} options={["45", "60", "90"].map((v) => ({ value: v, label: `${v} min` }))} />
        </div>
        <div className="space-y-4 rounded-2xl border border-line p-4">
          <p className="eyebrow flex items-center gap-2">
            <Bell className="size-3.5" /> Early warnings
          </p>
          <Switch checked={email} onChange={setEmail} label="Email alerts" description="Warnings when risk rises, attendance dips or a prediction drops." />
          <Switch checked={whatsapp} onChange={setWhatsapp} label="WhatsApp-style alerts" description="Requires a WhatsApp Business provider to be configured by your institution." />
          {whatsapp && <TextField label="Mobile number" value={phone} onChange={(e) => setPhone(e.target.value)} error={errors.phone} placeholder="+919876543210" />}
        </div>
        <div className="rounded-2xl border border-line p-4">
          <p className="eyebrow mb-3 flex items-center gap-2">
            <Lock className="size-3.5" /> Privacy
          </p>
          <Switch
            checked={share}
            onChange={setShare}
            label="Share my detailed predictions with my faculty mentor"
            description="Teachers always see anonymous class-level statistics. With this on, they can also open your subject-level details (each access is logged)."
          />
        </div>
      </div>
      <StepNav step={3} onBack={onBack} onNext={next} loading={save.isPending} />
    </div>
  );
}

/* -------- Step 5: review & generate -------- */
const PIPELINE = ["Reading your academic records", "Building model features", "Running the prediction model", "Explaining every factor (SHAP)", "Ranking your next best actions"];

function ReviewStep({ onBack, college = false }: { onBack: () => void; college?: boolean }) {
  const { markOnboarded } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { data: subjects = [] } = useQuery({ queryKey: ["academic", "subjects"], queryFn: academicApi.subjects });
  const [phase, setPhase] = useState(-1);
  const generate = useMutation({
    mutationFn: studentApi.completeOnboarding,
    onError: (err) => {
      setPhase(-1);
      toast.error("Couldn't generate your prediction", err instanceof ApiError ? err.message : undefined);
    },
  });

  useEffect(() => {
    if (phase < 0 || phase >= PIPELINE.length) return;
    const id = window.setTimeout(() => setPhase((p) => p + 1), 520);
    return () => window.clearTimeout(id);
  }, [phase]);

  useEffect(() => {
    if (generate.isSuccess && phase >= PIPELINE.length) {
      queryClient.invalidateQueries();
      // The onboarding route guard redirects finished students; this flag sends them to the first-prediction reveal.
      try {
        sessionStorage.setItem(FIRST_REVEAL_KEY, "1");
      } catch {
        /* storage unavailable: they land on the dashboard instead */
      }
      markOnboarded();
    }
  }, [generate.isSuccess, phase, queryClient, markOnboarded]);

  const start = () => {
    setPhase(0);
    generate.mutate();
  };
  const missing = subjects.filter((s) => s.completeness < 1);

  if (phase >= 0) {
    return (
      <div className="flex min-h-[420px] flex-col items-center justify-center text-center" role="status" aria-live="polite">
        <div className="relative mb-10 size-28">
          <span className="absolute inset-0 animate-[pulse-ring_1.6s_ease-out_infinite] rounded-full border border-signal-line" />
          <span className="absolute inset-3 animate-spin rounded-full border-2 border-transparent border-t-signal-line [animation-duration:1.4s]" />
          <span className="absolute inset-8 rounded-full bg-signal shadow-[0_0_40px_var(--k-signal)]" />
        </div>
        <ol className="w-full max-w-sm space-y-2 text-left">
          {PIPELINE.map((label, i) => (
            <motion.li key={label} initial={{ opacity: 0, x: -8 }} animate={{ opacity: i <= phase ? 1 : 0.3, x: 0 }} className="flex items-center gap-3 text-[14px]">
              <span className={cn("grid size-5 place-items-center rounded-full border", i < phase || (generate.isSuccess && i <= phase) ? "border-signal-line bg-signal text-signal-ink" : "border-line-strong")}>
                {(i < phase || (generate.isSuccess && i <= phase)) && <Check className="size-3" />}
              </span>
              <span className={i <= phase ? "text-ink" : "text-faint"}>{label}</span>
            </motion.li>
          ))}
        </ol>
      </div>
    );
  }

  return (
    <div>
      <h2 className="display text-[36px] leading-tight text-ink">Ready for your first prediction.</h2>
      <p className="mt-2 text-muted">Here's what the model will work with. You can keep adding data later — predictions update automatically when it meaningfully changes.</p>
      <ul className="mt-8 grid gap-3 sm:grid-cols-2">
        {subjects.map((s) => (
          <li key={s.subject.id} className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-3.5">
            <ProgressRing value={s.completeness} size={40} stroke={4}>
              <span className="numeric text-[10px] text-muted">{Math.round(s.completeness * 100)}</span>
            </ProgressRing>
            <span className="min-w-0">
              <span className="block truncate text-[14px] font-medium text-ink">{s.subject.name}</span>
              <span className="block text-[12px] text-faint">
                {s.assessments.length} assessments · {s.attendance ? `${s.attendance.attended}/${s.attendance.held} lectures` : "no attendance"} ·{" "}
                {s.assignments ? `${s.assignments.completed}/${s.assignments.total} assignments` : "no assignments"}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {missing.length > 0 && (
        <p className="mt-4 rounded-xl border border-amber/30 bg-amber-soft px-4 py-3 text-[13px] text-amber">
          {college
            ? "Your self-study time isn't known yet — it's the one thing your college can't see. Kairos learns it as you complete study-plan sessions (or add an estimate on Academic data). Until then the prediction is marked with lower reliability."
            : `${missing.length} subject${missing.length > 1 ? "s have" : " has"} incomplete data. You'll get a prediction anyway, marked with lower reliability.`}
        </p>
      )}
      <div className="mt-8 flex items-center justify-between gap-3 border-t border-line pt-6">
        <Button variant="ghost" onClick={onBack} icon={<ArrowLeft className="size-4" />}>
          Back
        </Button>
        <Button size="lg" onClick={start} icon={<Sparkles className="size-4" />}>
          Generate my prediction
        </Button>
      </div>
    </div>
  );
}

export default function OnboardingPage() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const { data: profile, isLoading, error, refetch } = useQuery({ queryKey: ["profile"], queryFn: studentApi.profile });
  const { data: college } = useCollegeStatus();
  const [step, setStep] = useState<number | null>(null);
  const collegeMode = !!profile?.college.enabled;
  const steps = collegeMode ? COLLEGE_STEPS : STEPS;

  useEffect(() => {
    if (profile && step === null) {
      if (profile.college.enabled) {
        setStep(!profile.college.linked ? 0 : profile.onboarding_step >= 4 ? 3 : 1);
      } else {
        setStep(profile.class_section ? Math.min(Math.max(profile.onboarding_step, 1), 4) : 0);
      }
    }
  }, [profile, step]);

  const go = (next: number) => {
    setStep(next);
    refetch();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <div className="relative min-h-dvh">
      <div className="graph-paper graph-fade pointer-events-none fixed inset-0" aria-hidden />
      <header className="relative mx-auto flex max-w-5xl items-center justify-between px-5 py-5 sm:px-8">
        <Logo />
        <div className="flex items-center gap-2">
          <ThemeToggle />
          <button className="rounded-full px-3 py-1.5 text-[13px] text-muted hover:text-ink" onClick={async () => { await logout(); navigate("/"); }}>
            Sign out
          </button>
        </div>
      </header>
      <main className="relative mx-auto max-w-5xl px-5 pb-20 sm:px-8">
        <p className="eyebrow mb-4">Onboarding · step {(step ?? 0) + 1} of {steps.length}</p>
        <ol className="mb-8 grid gap-2" style={{ gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))` }} aria-label="Onboarding progress">
          {steps.map((s, i) => (
            <li key={s.key} aria-current={i === step ? "step" : undefined}>
              <div className="h-1 overflow-hidden rounded-full bg-surface-3">
                <motion.div className="h-full bg-signal-line" initial={false} animate={{ width: step !== null && i <= step ? "100%" : "0%" }} transition={{ duration: 0.5 }} />
              </div>
              <p className={cn("mt-2 hidden items-center gap-1.5 text-[12px] sm:flex", step !== null && i <= step ? "text-ink" : "text-faint")}>
                <s.icon className="size-3.5" /> {s.label}
              </p>
            </li>
          ))}
        </ol>
        <div className="card p-6 sm:p-10">
          {isLoading || step === null ? (
            error ? <ErrorState error={error} onRetry={() => refetch()} /> : <Skeleton className="h-96" />
          ) : (
            <AnimatePresence mode="wait">
              <motion.div key={`${collegeMode}-${step}`} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}>
                {collegeMode ? (
                  <>
                    {step === 0 && profile && (
                      <CollegeStep profile={profile} institution={college?.institution ?? null} onDone={() => go(1)} />
                    )}
                    {step === 1 && profile && <ImportedStep profile={profile} onDone={() => go(2)} />}
                    {step === 2 && profile && <PreferencesStep profile={profile} onBack={() => go(1)} onDone={() => go(3)} />}
                    {step === 3 && <ReviewStep onBack={() => go(2)} college />}
                  </>
                ) : (
                  <>
                {step === 0 && profile && <ProfileStep profile={profile} onDone={() => go(1)} />}
                {step === 1 && <SubjectsStep onBack={() => go(0)} onDone={() => { studentApi.updateProfile({ onboarding_step: 2 }); go(2); }} />}
                {step === 2 && <DataStep onBack={() => go(1)} onDone={() => { studentApi.updateProfile({ onboarding_step: 3 }); go(3); }} />}
                {step === 3 && profile && <PreferencesStep profile={profile} onBack={() => go(2)} onDone={() => go(4)} />}
                {step === 4 && <ReviewStep onBack={() => go(3)} />}
                  </>
                )}
              </motion.div>
            </AnimatePresence>
          )}
        </div>
        <p className="mt-6 flex items-center justify-center gap-1.5 text-center text-[12px] text-faint">
          <Lock className="size-3" /> Your data is visible only to you{profile?.share_with_faculty ? " and, with your consent, your faculty mentor" : ""}.
        </p>
      </main>
    </div>
  );
}
