import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, BarChart3, BookOpenCheck, CalendarDays, Clock3, Database, FileText, RefreshCw, ScanSearch, UserCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ScoreGauge } from "@/charts/ScoreGauge";
import { ChartLegend, SubjectBars } from "@/charts/SubjectBars";
import { TrendChart } from "@/charts/TrendChart";
import { AlertRow } from "@/components/domain/AlertRow";
import { MetricTile } from "@/components/domain/MetricTile";
import { RecommendationCard } from "@/components/domain/RecommendationCard";
import { TaskItem } from "@/components/domain/TaskItem";
import { Delta, RiskPill } from "@/components/ui/Badge";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ProgressRing } from "@/components/ui/Progress";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { useTaskMutation } from "@/hooks/useTaskMutation";
import { ApiError } from "@/services/api";
import { predictionApi, studentApi } from "@/services/endpoints";
import type { Dashboard, SubjectPrediction } from "@/services/types";
import { fullDate, greeting, prob, relativeTime } from "@/utils/format";

function average(subjects: SubjectPrediction[], pick: (s: SubjectPrediction) => number | null) {
  const values = subjects.map(pick).filter((v): v is number => v !== null && v !== undefined);
  return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
}

function MetricsStrip({ dashboard }: { dashboard: Dashboard }) {
  const subjects = dashboard.prediction?.subjects ?? [];
  const attendance = average(subjects, (s) => s.metrics.attendance_pct);
  const internal = average(subjects, (s) => s.metrics.internal_pct);
  const assignments = average(subjects, (s) => s.metrics.assignment_completion_pct);
  const study = subjects.reduce((sum, s) => sum + (s.metrics.study_hours_per_week ?? 0), 0);
  const pending = subjects.reduce((sum, s) => sum + Math.max(0, (s.metrics.assignments_total ?? 0) - (s.metrics.assignments_completed ?? 0)), 0);
  const lowAttendance = subjects.filter((s) => (s.metrics.attendance_pct ?? 100) < 75).map((s) => s.subject.code);
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <MetricTile icon={<UserCheck className="size-3" />} label="Attendance" value={attendance?.toFixed(0) ?? "—"} unit="% avg" fill={(attendance ?? 0) / 100} threshold={0.75} warn={lowAttendance.length > 0} note={lowAttendance.length ? `Below 75% in ${lowAttendance.join(", ")}` : "Above 75% everywhere"} />
      <MetricTile icon={<BarChart3 className="size-3" />} label="Internal marks" value={internal?.toFixed(0) ?? "—"} unit="% avg" fill={(internal ?? 0) / 100} note="Unit tests, mid-sem & quizzes" />
      <MetricTile icon={<BookOpenCheck className="size-3" />} label="Assignments" value={assignments?.toFixed(0) ?? "—"} unit="% done" fill={(assignments ?? 0) / 100} warn={pending > 0 && (assignments ?? 100) < 70} note={pending ? `${pending} pending across subjects` : "All caught up"} />
      <MetricTile icon={<Clock3 className="size-3" />} label="Self-study" value={study.toFixed(1)} unit="h/week" fill={Math.min(1, study / dashboard.student.weekly_hours_available)} note={`Across all subjects · your budget is ${dashboard.student.weekly_hours_available} h/week`} />
    </div>
  );
}

export default function OverviewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["dashboard"], queryFn: studentApi.dashboard });
  const taskMutation = useTaskMutation();
  const recalc = useMutation({
    mutationFn: predictionApi.recalculate,
    onSuccess: (p) => {
      for (const key of ["dashboard", "prediction", "history", "recommendations", "alerts", "plan"]) queryClient.invalidateQueries({ queryKey: [key] });
      toast.push({ tone: "signal", title: "Prediction refreshed", description: `${p.overall.score.toFixed(0)}/100 · ${p.overall.risk_level} risk` });
    },
    onError: (err) => toast.error("Couldn't recalculate", err instanceof ApiError ? err.message : undefined),
  });

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const p = data.prediction;
  const nextExam = data.upcoming_exams[0];
  const header = (
    <div className="mb-7 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div>
        <p className="eyebrow mb-2">
          {data.student.class_section?.code} · semester {data.student.class_section?.semester} · {fullDate(data.today)}
        </p>
        <h1 className="display text-[42px] leading-[1.02] text-ink sm:text-[52px]">
          {greeting()}, <em>{data.student.first_name}</em>.
        </h1>
        <p className="mt-2 text-[15px] text-muted">
          {nextExam ? (
            <>
              Your first exam, <span className="text-ink">{nextExam.subject}</span>, is in{" "}
              <span className="highlight numeric text-ink">{nextExam.days_left} days</span>. Here's where you stand.
            </>
          ) : (
            "Here's where you stand."
          )}
        </p>
      </div>
      {p && (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" icon={<RefreshCw className="size-4" />} loading={recalc.isPending} onClick={() => recalc.mutate()}>
            Recalculate
          </Button>
          <ButtonLink to="/app/insight" icon={<ScanSearch className="size-4" />}>
            Why this prediction?
          </ButtonLink>
        </div>
      )}
    </div>
  );

  if (!p) {
    return (
      <>
        {header}
        <EmptyState
          icon={<Database className="size-5" />}
          title="Your academic profile is ready."
          description="Add your academic data — internal marks, attendance, assignments and study time — to generate your first prediction."
          action={<ButtonLink to="/app/data" icon={<ArrowRight className="size-4" />}>Add academic data</ButtonLink>}
        />
      </>
    );
  }

  const focus = p.subjects.find((s) => p.weak_subject_ids[0] === s.subject.id) ?? p.subjects[0];
  const focusRec = data.recommendations.find((r) => r.subject_id === focus.subject.id);

  return (
    <div>
      {header}
      <div className="mb-5">
        <MetricsStrip dashboard={data} />
      </div>

      <div className="grid gap-5 xl:grid-cols-12">
        {/* Prediction */}
        <Card bracketed className="xl:col-span-5" aria-labelledby="pred-title">
          <CardHeader index="01" eyebrow="Overall prediction" title={<span id="pred-title">Credit-weighted across {p.subjects.length} subjects</span>} />
          <ScoreGauge score={p.overall.score} low={p.overall.interval_low} high={p.overall.interval_high} risk={p.overall.risk_level} target={p.overall.target_score} size={330} />
          <dl className="mt-4 grid grid-cols-3 divide-x divide-line rounded-2xl border border-line">
            <div className="px-3 py-3 text-center">
              <dt className="eyebrow text-[9.5px]">Pass all</dt>
              <dd className="numeric mt-1 text-lg text-ink">{prob(p.overall.pass_probability)}</dd>
            </div>
            <div className="px-3 py-3 text-center">
              <dt className="eyebrow text-[9.5px]">Risk</dt>
              <dd className="mt-1.5 flex justify-center">
                <RiskPill level={p.overall.risk_level} size="sm" suffix="" />
              </dd>
            </div>
            <div className="px-3 py-3 text-center">
              <dt className="eyebrow text-[9.5px]">vs previous</dt>
              <dd className="mt-1 text-lg">
                <Delta value={p.change?.delta} />
              </dd>
            </div>
          </dl>
          <p className="mt-3 text-center text-[11px] leading-relaxed text-faint">
            Reliability <span className="text-muted">{p.overall.reliability}</span> · updated {relativeTime(p.created_at)} · {p.model_version}
            <br />
            AI-generated estimate based on available academic data.
          </p>
        </Card>

        <div className="grid gap-5 xl:col-span-7">
          {/* Needs attention */}
          <Card className="relative overflow-hidden">
            <div className="pointer-events-none absolute -right-16 -top-16 size-56 rounded-full bg-[radial-gradient(circle,var(--k-ember-soft),transparent_70%)]" aria-hidden />
            <CardHeader index="02" eyebrow="Needs attention first" title={<span className="display text-[30px] font-normal">{focus.subject.name}</span>} action={<RiskPill level={focus.risk_level} />} />
            <div className="grid gap-5 sm:grid-cols-[auto_1fr]">
              <div className="flex items-center gap-4 sm:flex-col sm:items-start">
                <p>
                  <span className="numeric text-[44px] font-medium leading-none tracking-tight text-ink">{focus.predicted_score.toFixed(0)}</span>
                  <span className="numeric text-faint">/100</span>
                </p>
                <p className="text-[12px] text-muted">
                  likely {focus.interval_low.toFixed(0)}–{focus.interval_high.toFixed(0)}
                  <br />
                  pass {prob(focus.pass_probability)} · <Delta value={focus.change} />
                </p>
              </div>
              <ul className="space-y-1.5">
                {focus.flags.slice(0, 4).map((f) => (
                  <li key={f.code} className="flex gap-2 text-[13px]">
                    <span className={f.severity === "critical" ? "text-ember" : f.severity === "warning" ? "text-amber" : "text-faint"}>●</span>
                    <span>
                      <span className="text-ink">{f.label}</span> <span className="text-muted">— {f.detail}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
              {focusRec && <p className="mr-auto text-[13px] text-muted">Next: <span className="text-ink">{focusRec.title}</span></p>}
              <ButtonLink to={`/app/insight?subject=${focus.subject.id}`} size="sm" variant="secondary">
                See why
              </ButtonLink>
              <ButtonLink to={`/app/data?subject=${focus.subject.id}`} size="sm" variant="ghost">
                Update data
              </ButtonLink>
            </div>
          </Card>

          {/* Next actions */}
          <Card>
            <CardHeader index="03" eyebrow="Your next best actions" title="Ranked by impact and urgency" action={<Link to="/app/insight#actions" className="text-[13px] text-signal-line hover:underline">All actions →</Link>} />
            {data.recommendations.length ? (
              <div className="grid gap-3 md:grid-cols-2">
                {data.recommendations.slice(0, 4).map((r, i) => (
                  <RecommendationCard key={r.id} rec={r} index={i} compact />
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">Nothing urgent — keep your routine going.</p>
            )}
          </Card>
        </div>

        {/* Subjects */}
        <Card className="xl:col-span-7">
          <CardHeader
            index="04"
            eyebrow="Subject performance"
            title="Predicted score by subject (priority order)"
            action={<ChartLegend items={[{ label: "pass mark", color: "var(--k-ember)" }, { label: "your target", color: "var(--k-ice)" }, { label: "likely range", color: "var(--k-faint)", dashed: true }]} />}
          />
          <SubjectBars subjects={p.subjects} target={p.overall.target_score} onSelect={(s) => navigate(`/app/insight?subject=${s.subject.id}`)} />
        </Card>

        {/* Trend */}
        <Card className="xl:col-span-5">
          <CardHeader index="05" eyebrow="Trajectory" title="How your prediction has moved" description={`${data.history.length} recalculations this semester`} />
          <TrendChart history={data.history} target={p.overall.target_score} height={260} />
        </Card>

        {/* Today */}
        <Card className="xl:col-span-5">
          <CardHeader
            index="06"
            eyebrow="Today's plan"
            title={data.plan?.today.length ? `${data.plan.today.length} session${data.plan.today.length > 1 ? "s" : ""} planned` : "Nothing scheduled today"}
            action={
              data.plan && (
                <ProgressRing value={data.plan.progress.completion_pct / 100} size={46} stroke={4} label={`Week ${data.plan.progress.completion_pct}% complete`}>
                  <span className="numeric text-[10px] text-ink">{data.plan.progress.completion_pct.toFixed(0)}%</span>
                </ProgressRing>
              )
            }
          />
          {data.plan?.is_stale && (
            <p className="mb-3 rounded-xl border border-amber/30 bg-amber-soft px-3 py-2 text-[12px] text-amber">Your priorities changed since this plan was made. <Link to="/app/plan" className="underline">Refresh it</Link></p>
          )}
          <div className="divide-y divide-line">
            {data.plan?.today.map((t) => (
              <TaskItem key={t.id} task={t} compact busy={taskMutation.isPending} onToggle={() => taskMutation.mutate({ task: t, changes: { status: t.status === "completed" ? "pending" : "completed" } })} />
            ))}
          </div>
          {!data.plan?.today.length && <p className="text-[13px] text-muted">Rest day — or pull a session forward from later in the week.</p>}
          <Link to="/app/plan" className="mt-3 inline-flex items-center gap-1 text-[13px] text-signal-line hover:underline">
            <CalendarDays className="size-3.5" /> Open the week plan
          </Link>
        </Card>

        {/* Alerts */}
        <Card className="xl:col-span-4">
          <CardHeader index="07" eyebrow="Early warnings" title={data.alerts.unread ? `${data.alerts.unread} unread` : "All caught up"} action={<Link to="/app/alerts" className="text-[13px] text-signal-line hover:underline">All →</Link>} />
          <div className="space-y-1">
            {data.alerts.latest.length ? data.alerts.latest.map((a) => <AlertRow key={a.id} alert={a} compact />) : <p className="text-[13px] text-muted">No warnings. Kairos will tell you early if something slips.</p>}
          </div>
        </Card>

        {/* Exams + report */}
        <div className="grid gap-5 xl:col-span-3">
          <Card>
            <CardHeader eyebrow="Upcoming exams" title="Countdown" />
            <ol className="space-y-2.5">
              {data.upcoming_exams.slice(0, 5).map((e) => (
                <li key={e.subject_id} className="flex items-center justify-between gap-2 text-[13px]">
                  <span className="truncate text-ink">{e.code}</span>
                  <span className="numeric text-muted">
                    {e.days_left}d <span className="text-faint">· {fullDate(e.exam_date).split(" ").slice(0, 2).join(" ")}</span>
                  </span>
                </li>
              ))}
              {!data.upcoming_exams.length && <li className="text-[13px] text-muted">No upcoming exams scheduled.</li>}
            </ol>
          </Card>
          {data.report && (
            <motion.div whileHover={{ y: -2 }}>
              <Link to={`/app/reports/${data.report.id}`} className="card block p-5">
                <p className="eyebrow mb-2 flex items-center gap-1.5">
                  <FileText className="size-3" /> Weekly report
                </p>
                <p className="text-[13px] leading-relaxed text-ink">{data.report.highlights[0]}</p>
                <span className="mt-2 inline-block text-[12px] text-signal-line">Read the full report →</span>
              </Link>
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
}
