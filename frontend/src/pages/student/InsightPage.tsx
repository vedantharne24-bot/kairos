import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Info, Loader2, RefreshCw, RotateCcw, Sparkles, Wand2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ScoreGauge } from "@/charts/ScoreGauge";
import { Waterfall, type WaterfallStep } from "@/charts/Waterfall";
import { RecommendationCard } from "@/components/domain/RecommendationCard";
import { PageHeader } from "@/components/PageHeader";
import { Delta, RiskPill } from "@/components/ui/Badge";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { Segmented, Slider } from "@/components/ui/Controls";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { FIRST_REVEAL_KEY } from "@/context/AuthContext";
import { useToast } from "@/context/ToastContext";
import { useDebounced } from "@/hooks/useDebounced";
import { ApiError } from "@/services/api";
import { predictionApi, recommendationApi } from "@/services/endpoints";
import type { Factor, Prediction, SubjectPrediction } from "@/services/types";
import { cn } from "@/utils/cn";
import { prob, relativeTime, shortDate } from "@/utils/format";

const RELIABILITY_TONE: Record<Prediction["overall"]["reliability"], string> = {
  high: "text-signal-line",
  moderate: "text-amber",
  low: "text-ember",
};

/* ---------- first-prediction reveal ---------- */
function Reveal({ prediction, onDone }: { prediction: Prediction; onDone: () => void }) {
  useEffect(() => {
    const id = window.setTimeout(onDone, 4200);
    return () => window.clearTimeout(id);
  }, [onDone]);
  return (
    <motion.div className="fixed inset-0 z-[90] grid place-items-center bg-bg" initial={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.6 } }} role="dialog" aria-label="Your first prediction">
      <div className="graph-paper graph-fade absolute inset-0" aria-hidden />
      <div className="relative w-full max-w-md px-6 text-center">
        <motion.p initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="eyebrow mb-4">
          Your first prediction
        </motion.p>
        <ScoreGauge score={prediction.overall.score} low={prediction.overall.interval_low} high={prediction.overall.interval_high} risk={prediction.overall.risk_level} target={prediction.overall.target_score} size={360} />
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1.8 }} className="display mt-4 text-[26px] leading-tight text-ink">
          Now let's see <em>why</em> — and what you can change.
        </motion.p>
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 2.2 }}>
          <Button className="mt-6" onClick={onDone} icon={<ArrowRight className="size-4" />}>
            Show me
          </Button>
        </motion.div>
      </div>
    </motion.div>
  );
}

/* ---------- 01 trajectory stats ---------- */
function Stat({ label, children, help }: { label: string; children: React.ReactNode; help: string }) {
  return (
    <div className="border-b border-line py-4 last:border-0">
      <p className="eyebrow mb-1.5">{label}</p>
      <div className="flex items-center gap-3">{children}</div>
      <p className="mt-1.5 text-[12.5px] leading-relaxed text-muted">{help}</p>
    </div>
  );
}

/* ---------- 02 factors ---------- */
function FactorList({ factors, activeKey, onSelect }: { factors: (Factor | { feature: string; label: string; contribution: number; direction: string; sentence: string; display_value?: string })[]; activeKey: string | null; onSelect: (key: string) => void }) {
  const groups = [
    { key: "positive", title: "Supporting you", tone: "text-signal-line" },
    { key: "negative", title: "Holding you back", tone: "text-ember" },
    { key: "neutral", title: "Little effect right now", tone: "text-faint" },
  ];
  return (
    <div className="space-y-5">
      {groups.map((g) => {
        const items = factors.filter((f) => f.direction === g.key);
        if (!items.length) return null;
        return (
          <div key={g.key}>
            <p className={cn("eyebrow mb-2", g.tone)}>{g.title}</p>
            <ul className="space-y-1.5">
              {items.map((f) => (
                <li key={f.feature}>
                  <button
                    onClick={() => onSelect(f.feature)}
                    className={cn(
                      "w-full rounded-xl border px-3.5 py-2.5 text-left transition-colors",
                      activeKey === f.feature ? "border-line-strong bg-surface-2" : "border-transparent hover:bg-surface-2/60",
                    )}
                  >
                    <span className="flex items-center justify-between gap-3">
                      <span className="text-[14px] font-medium text-ink">
                        {f.label}
                        {"display_value" in f && f.display_value && <span className="ml-2 font-normal text-faint">{f.display_value}</span>}
                      </span>
                      <span className={cn("numeric shrink-0 text-[13px]", f.contribution > 0 ? "text-signal-line" : f.contribution < 0 ? "text-ember" : "text-faint")}>
                        {f.contribution > 0 ? "+" : f.contribution < 0 ? "−" : ""}
                        {Math.abs(f.contribution).toFixed(1)}
                      </span>
                    </span>
                    <span className="mt-1 block text-[13px] leading-relaxed text-muted">{f.sentence}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

/* ---------- 03 what-if ---------- */
function WhatIf({ subject }: { subject: SubjectPrediction }) {
  const m = subject.metrics;
  const initial = useMemo(
    () => ({
      study_hours_per_week: Math.round((m.study_hours_per_week ?? 3) * 2) / 2,
      attendance_pct: Math.round(m.attendance_pct ?? 80),
      assignment_completion_pct: Math.round(m.assignment_completion_pct ?? 80),
      internal_pct: Math.round(m.internal_pct ?? 60),
    }),
    [m],
  );
  const [values, setValues] = useState(initial);
  useEffect(() => setValues(initial), [initial]);
  const debounced = useDebounced(values, 300);
  const changed = (Object.keys(initial) as (keyof typeof initial)[]).some((k) => debounced[k] !== initial[k]);
  const { data, isFetching, error } = useQuery({
    queryKey: ["what-if", subject.subject.id, debounced],
    queryFn: () => predictionApi.whatIf({ subject_id: subject.subject.id, ...debounced }),
    enabled: changed,
    placeholderData: (prev) => prev,
  });
  const set = (key: keyof typeof initial) => (v: number) => setValues((cur) => ({ ...cur, [key]: v }));
  const projectedAttendance =
    m.lectures_attended !== null && m.lectures_held !== null && m.remaining_lectures
      ? Math.round(((m.lectures_attended + m.remaining_lectures) / (m.lectures_held + m.remaining_lectures)) * 100)
      : null;
  const scenario = changed ? data?.scenario : null;
  const delta = changed && data ? data.delta : 0;

  return (
    <div className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
      <div className="space-y-6">
        <Slider label="Self-study per week" value={values.study_hours_per_week} min={0} max={15} step={0.5} onChange={set("study_hours_per_week")} format={(v) => `${v} h`} marker={{ value: initial.study_hours_per_week, label: "now" }} />
        <Slider
          label="Attendance"
          value={values.attendance_pct}
          min={30}
          max={100}
          onChange={set("attendance_pct")}
          format={(v) => `${v}%`}
          marker={{ value: initial.attendance_pct, label: "now" }}
          hint={projectedAttendance ? `Attending all ~${m.remaining_lectures} remaining lectures would reach about ${projectedAttendance}%.` : undefined}
        />
        <Slider label="Assignments completed" value={values.assignment_completion_pct} min={0} max={100} step={5} onChange={set("assignment_completion_pct")} format={(v) => `${v}%`} marker={{ value: initial.assignment_completion_pct, label: "now" }} />
        <Slider label="Internal marks (incl. upcoming tests)" value={values.internal_pct} min={0} max={100} onChange={set("internal_pct")} format={(v) => `${v}%`} marker={{ value: initial.internal_pct, label: "now" }} />
        <Button variant="ghost" size="sm" icon={<RotateCcw className="size-3.5" />} onClick={() => setValues(initial)} disabled={!changed}>
          Reset to my current data
        </Button>
      </div>
      <div className="relative rounded-[22px] border border-line bg-surface-2/60 p-6">
        <div className="graph-paper absolute inset-0 rounded-[22px] opacity-60" aria-hidden />
        <div className="relative">
          <p className="eyebrow mb-4 flex items-center gap-2">
            Simulated outcome {isFetching && <Loader2 className="size-3 animate-spin" />}
          </p>
          <div className="flex items-end gap-6">
            <div>
              <p className="text-[12px] text-muted">Now</p>
              <p className="numeric text-[34px] leading-none text-faint">{subject.predicted_score.toFixed(0)}</p>
            </div>
            <ArrowRight className="mb-2 size-5 text-faint" />
            <div>
              <p className="text-[12px] text-muted">With these changes</p>
              <AnimatePresence mode="popLayout">
                <motion.p key={scenario?.predicted_score ?? "none"} initial={{ y: 10, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="numeric text-[56px] font-medium leading-none tracking-tight text-ink">
                  {(scenario?.predicted_score ?? subject.predicted_score).toFixed(0)}
                </motion.p>
              </AnimatePresence>
            </div>
            <div className="mb-1.5">
              <Delta value={delta} className="text-lg" />
            </div>
          </div>
          <dl className="mt-6 grid grid-cols-2 gap-4 border-t border-line pt-4">
            <div>
              <dt className="eyebrow text-[10px]">Pass probability</dt>
              <dd className="numeric mt-1 text-ink">
                {prob(subject.pass_probability)} → <span className="font-semibold">{prob(scenario?.pass_probability ?? subject.pass_probability)}</span>
              </dd>
            </div>
            <div>
              <dt className="eyebrow text-[10px]">Risk</dt>
              <dd className="mt-1 flex items-center gap-1.5">
                <RiskPill level={subject.risk_level} size="sm" suffix="" /> → <RiskPill level={scenario?.risk_level ?? subject.risk_level} size="sm" suffix="" />
              </dd>
            </div>
          </dl>
          {error && <p className="mt-3 text-[12px] text-ember">{error instanceof ApiError ? error.message : "Simulation failed."}</p>}
          <p className="mt-5 flex gap-2 text-[12px] leading-relaxed text-faint">
            <Info className="mt-0.5 size-3.5 shrink-0" />
            {data?.note ?? "Move a slider to ask the model. Nothing is saved; your real prediction only changes when your real data does."}
          </p>
        </div>
      </div>
    </div>
  );
}

export default function InsightPage() {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { data: prediction, isLoading, error, refetch } = useQuery({ queryKey: ["prediction", "latest"], queryFn: predictionApi.latest, retry: false });
  const { data: recs = [] } = useQuery({ queryKey: ["recommendations", "active"], queryFn: () => recommendationApi.list("active") });
  const { data: pastRecs = [] } = useQuery({ queryKey: ["recommendations", "all"], queryFn: () => recommendationApi.list("all") });
  const [showReveal, setShowReveal] = useState(params.get("reveal") === "1");
  const [activeFactor, setActiveFactor] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const recalc = useMutation({
    mutationFn: predictionApi.recalculate,
    onSuccess: () => {
      for (const key of ["dashboard", "prediction", "history", "recommendations", "alerts", "plan"]) queryClient.invalidateQueries({ queryKey: [key] });
      toast.push({ tone: "signal", title: "Prediction recalculated from your latest data" });
    },
    onError: (err) => toast.error("Couldn't recalculate", err instanceof ApiError ? err.message : undefined),
  });

  const scopeId = params.get("subject");
  const subject = prediction?.subjects.find((s) => String(s.subject.id) === scopeId) ?? null;
  const focusSubject = subject ?? prediction?.subjects.find((s) => s.subject.id === prediction.weak_subject_ids[0]) ?? prediction?.subjects[0] ?? null;

  useEffect(() => setActiveFactor(null), [scopeId]);

  if (isLoading) return <PageSkeleton />;
  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        icon={<Sparkles className="size-5" />}
        title="No prediction yet"
        description="Add your academic data to generate your first prediction."
        action={<ButtonLink to="/app/data">Add academic data</ButtonLink>}
      />
    );
  }
  if (error || !prediction) return <ErrorState error={error} onRetry={() => refetch()} />;

  const o = prediction.overall;
  const scopeOptions = [{ value: "all", label: "All subjects" }, ...prediction.subjects.map((s) => ({ value: String(s.subject.id), label: s.subject.code }))];

  const waterfall: { base: number; steps: WaterfallStep[]; total: number } | null = subject
    ? subject.explanation
      ? {
          base: subject.explanation.base_value,
          total: subject.predicted_score,
          steps: subject.explanation.factors.map((f) => ({ key: f.feature, label: f.label, value: f.contribution, detail: f.display_value })),
        }
      : null
    : o.base_value !== null
      ? { base: o.base_value, total: o.score, steps: prediction.factors.map((f) => ({ key: f.feature, label: f.label, value: f.contribution, detail: f.most_affected_subject ? `most in ${f.most_affected_subject}` : undefined })) }
      : null;
  const factorItems = subject ? subject.explanation?.factors ?? [] : prediction.factors;
  const visibleRecs = subject ? recs.filter((r) => r.subject_id === subject.subject.id) : recs;
  const history = pastRecs.filter((r) => r.status !== "active");

  return (
    <div>
      <AnimatePresence>
        {showReveal && (
          <Reveal
            prediction={prediction}
            onDone={() => {
              setShowReveal(false);
              setParams({}, { replace: true });
              try {
                sessionStorage.removeItem(FIRST_REVEAL_KEY);
              } catch {
                /* ignore */
              }
            }}
          />
        )}
      </AnimatePresence>

      <PageHeader
        eyebrow={`Prediction #${prediction.id} · ${prediction.model_version} · updated ${relativeTime(prediction.created_at)}`}
        title={
          <>
            What the model <em>sees</em>.
          </>
        }
        description={prediction.summary}
        actions={
          <Button variant="secondary" icon={<RefreshCw className="size-4" />} loading={recalc.isPending} onClick={() => recalc.mutate()}>
            Recalculate
          </Button>
        }
      />

      <div className="scrollbar-thin -mx-1 mb-6 overflow-x-auto px-1 pb-1">
        <Segmented
          label="Prediction scope"
          value={scopeId ?? "all"}
          onChange={(v) => setParams(v === "all" ? {} : { subject: v }, { replace: true })}
          options={scopeOptions}
        />
      </div>

      {/* 01 trajectory */}
      <Card bracketed className="mb-5">
        <CardHeader index="01" eyebrow="Your current trajectory" title={subject ? subject.subject.name : "Overall — credit-weighted average of your subjects"} action={<RiskPill level={subject?.risk_level ?? o.risk_level} size="lg" />} />
        <div className="grid items-center gap-8 lg:grid-cols-[minmax(0,420px)_1fr]">
          <ScoreGauge
            key={subject?.subject.id ?? "all"}
            score={subject?.predicted_score ?? o.score}
            low={subject?.interval_low ?? o.interval_low}
            high={subject?.interval_high ?? o.interval_high}
            risk={subject?.risk_level ?? o.risk_level}
            target={o.target_score}
            size={420}
          />
          <div>
            <Stat
              label={subject ? "Pass probability" : "Probability of clearing every subject"}
              help={
                subject
                  ? "Calibrated estimate from a pass/fail model blended with the expected-marks model's error distribution."
                  : "Combines each subject's pass probability, treating subjects as independent — a conservative estimate."
              }
            >
              <span className="numeric text-[40px] font-medium leading-none tracking-tight text-ink">{prob(subject?.pass_probability ?? o.pass_probability)}</span>
            </Stat>
            <Stat label="Likely range" help="In testing, the actual score fell inside this band about 80% of the time. It is an estimate, not a guarantee.">
              <span className="numeric text-2xl text-ink">
                {(subject?.interval_low ?? o.interval_low).toFixed(0)} – {(subject?.interval_high ?? o.interval_high).toFixed(0)}
              </span>
              <span className="text-[13px] text-faint">marks</span>
            </Stat>
            <Stat label="Since the previous prediction" help={prediction.change ? `Compared with ${shortDate(prediction.change.previous_created_at)}.` : "This is your first prediction."}>
              <Delta value={subject ? subject.change : prediction.change?.delta} className="text-2xl" suffix=" marks" />
            </Stat>
            <Stat
              label="Reliability"
              help={`${Math.round((subject?.data_completeness ?? o.data_completeness) * 100)}% of the key inputs are present. Missing inputs are filled with typical values, which makes the estimate less personal.`}
            >
              <span className={cn("text-xl capitalize", RELIABILITY_TONE[o.reliability])}>{o.reliability}</span>
            </Stat>
          </div>
        </div>
        {subject && subject.flags.length > 0 && (
          <div className="mt-6 border-t border-line pt-5">
            <p className="eyebrow mb-3">Why this subject is flagged</p>
            <ul className="grid gap-2 sm:grid-cols-2">
              {subject.flags.map((f) => (
                <li key={f.code} className="rounded-xl border border-line bg-surface-2/60 px-3.5 py-2.5">
                  <p className={cn("text-[13px] font-medium", f.severity === "critical" ? "text-ember" : f.severity === "warning" ? "text-amber" : "text-ink")}>{f.label}</p>
                  <p className="text-[12.5px] text-muted">{f.detail}</p>
                </li>
              ))}
            </ul>
          </div>
        )}
      </Card>

      {/* 02 factors */}
      <Card className="mb-5">
        <CardHeader
          index="02"
          eyebrow="What's influencing your prediction?"
          title={subject ? `Factors behind your ${subject.subject.code} prediction` : "Factors across your subjects (credit-weighted)"}
          description="Starting from a typical student in the reference data, each input adds or removes marks. These are exact Shapley contributions — they describe what the model associates with higher or lower scores, not proven causes."
        />
        {waterfall ? (
          <div className="grid gap-8 xl:grid-cols-[1.25fr_1fr]">
            <Waterfall base={waterfall.base} steps={waterfall.steps} total={waterfall.total} activeKey={activeFactor} onSelect={(k) => setActiveFactor(k === activeFactor ? null : k)} />
            <FactorList factors={factorItems} activeKey={activeFactor} onSelect={(k) => setActiveFactor(k === activeFactor ? null : k)} />
          </div>
        ) : (
          <p className="text-sm text-muted">Explanations are being prepared for this prediction. Recalculate to generate them now.</p>
        )}
      </Card>

      {/* 03 what-if */}
      {focusSubject && (
        <Card className="mb-5">
          <CardHeader
            index="03"
            eyebrow="What if…"
            title={
              <span className="flex flex-wrap items-center gap-2">
                <Wand2 className="size-4 text-signal-line" /> Simulate changes for {focusSubject.subject.name}
              </span>
            }
            description={subject ? undefined : "Showing the subject that needs attention first — pick another subject above to simulate it."}
          />
          <WhatIf subject={focusSubject} />
        </Card>
      )}

      {/* 04 breakdown */}
      {!subject && (
        <Card className="mb-5">
          <CardHeader index="04" eyebrow="Subject breakdown" title="Every subject, in priority order" description="Priority blends fail risk, your gap to target, exam proximity, fixable gaps and credits." />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {prediction.subjects.map((s) => (
              <button
                key={s.subject.id}
                onClick={() => setParams({ subject: String(s.subject.id) })}
                className="group rounded-2xl border border-line bg-surface p-4 text-left transition-all hover:-translate-y-0.5 hover:border-line-strong hover:shadow-[var(--shadow-card)]"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="numeric text-[10px] uppercase tracking-widest text-faint">#{s.priority_rank} priority · {s.subject.code}</p>
                    <p className="truncate font-medium text-ink">{s.subject.name}</p>
                  </div>
                  <RiskPill level={s.risk_level} size="sm" suffix="" />
                </div>
                <div className="mt-3 flex items-end justify-between">
                  <p>
                    <span className="numeric text-3xl font-medium tracking-tight text-ink">{s.predicted_score.toFixed(0)}</span>
                    <span className="numeric text-[12px] text-faint"> ({s.interval_low.toFixed(0)}–{s.interval_high.toFixed(0)})</span>
                  </p>
                  <span className="text-right text-[12px] text-muted">
                    pass {prob(s.pass_probability)}
                    <br />
                    <Delta value={s.change} />
                  </span>
                </div>
                <ul className="mt-3 space-y-0.5">
                  {s.flags.slice(0, 2).map((f) => (
                    <li key={f.code} className="truncate text-[12px] text-muted">
                      · {f.label}
                    </li>
                  ))}
                  {!s.flags.length && <li className="text-[12px] text-signal-line">· On track</li>}
                </ul>
                <span className="mt-3 inline-flex items-center gap-1 text-[12px] text-signal-line opacity-0 transition-opacity group-hover:opacity-100">
                  Explain this subject <ArrowRight className="size-3" />
                </span>
              </button>
            ))}
          </div>
        </Card>
      )}

      {/* 05 actions */}
      <Card id="actions" className="scroll-mt-24">
        <CardHeader
          index={subject ? "04" : "05"}
          eyebrow="Your next best actions"
          title={subject ? `What to do about ${subject.subject.name}` : "Personalised, ranked by expected impact and urgency"}
          description="Where an action changes a model input, the impact is the model's own estimate for your data. Topic revision and practice aren't model inputs, so they carry no number."
        />
        {visibleRecs.length ? (
          <div className="grid gap-3 lg:grid-cols-2">
            {visibleRecs.map((r, i) => (
              <RecommendationCard key={r.id} rec={r} index={i} />
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted">No active actions here — you're on track. Keep updating your data so Kairos can warn you early.</p>
        )}
        {history.length > 0 && (
          <div className="mt-6 border-t border-line pt-4">
            <button onClick={() => setHistoryOpen(!historyOpen)} className="text-[13px] text-muted hover:text-ink">
              {historyOpen ? "Hide" : "Show"} completed & dismissed ({history.length})
            </button>
            {historyOpen && (
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                {history.map((r) => (
                  <RecommendationCard key={r.id} rec={r} compact />
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      <p className="mt-6 text-center text-[12px] text-faint">
        {prediction.disclaimer}{" "}
        <Link to="/model" className="underline underline-offset-2 hover:text-ink">
          How the model works
        </Link>
      </p>
    </div>
  );
}
