import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Area, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { RiskBar } from "@/charts/RiskBar";
import { PageHeader } from "@/components/PageHeader";
import { MetricTile } from "@/components/domain/MetricTile";
import { RiskPill } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, PageSkeleton, Skeleton } from "@/components/ui/States";
import { useChartColors } from "@/hooks/useChartColors";
import { facultyApi } from "@/services/endpoints";
import type { DistributionPoint, TrendPoint } from "@/services/types";
import { num, pct, relativeTime, shortDate } from "@/utils/format";
import { FacultyFilters } from "./FacultyFilters";
import { useFacultyScope } from "./useFacultyScope";

function ClassTrend({ points }: { points: TrendPoint[] }) {
  const c = useChartColors();
  const data = points.map((p) => ({ week: p.week_ending, score: p.average_predicted_score, high: p.risk_distribution.high, medium: p.risk_distribution.medium, low: p.risk_distribution.low }));
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 0, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={c.line} vertical={false} />
          <XAxis dataKey="week" tickFormatter={(v: string) => shortDate(v)} tick={{ fill: c.faint, fontSize: 11 }} axisLine={{ stroke: c.lineStrong }} tickLine={false} />
          <YAxis yAxisId="count" tick={{ fill: c.faint, fontSize: 11 }} axisLine={false} tickLine={false} allowDecimals={false} />
          <YAxis yAxisId="score" orientation="right" domain={[30, 90]} tick={{ fill: c.faint, fontSize: 11 }} axisLine={false} tickLine={false} />
          <Area yAxisId="count" type="monotone" dataKey="low" stackId="r" stroke="none" fill={c.signalLine} fillOpacity={0.18} name="Low risk" />
          <Area yAxisId="count" type="monotone" dataKey="medium" stackId="r" stroke="none" fill={c.amber} fillOpacity={0.3} name="Medium risk" />
          <Area yAxisId="count" type="monotone" dataKey="high" stackId="r" stroke="none" fill={c.ember} fillOpacity={0.45} name="High risk" />
          <Line yAxisId="score" type="monotone" dataKey="score" stroke={c.ink} strokeWidth={2} dot={{ r: 2.5, fill: c.surface, stroke: c.ink }} name="Avg predicted" />
          <Tooltip
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="eyebrow mb-1">Week ending {shortDate(String(payload[0].payload.week))}</p>
                  <p className="numeric text-ink">Avg predicted {num(payload[0].payload.score, 1)}</p>
                  <p className="numeric text-ember">High {payload[0].payload.high}</p>
                  <p className="numeric text-amber">Medium {payload[0].payload.medium}</p>
                  <p className="numeric text-signal-line">Low {payload[0].payload.low}</p>
                </div>
              ) : null
            }
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function EngagementTrend({ points }: { points: TrendPoint[] }) {
  const c = useChartColors();
  const data = points.map((p) => ({
    week: p.week_ending,
    attendance: p.average_attendance,
    assignments: p.average_assignment_completion,
    internal: p.average_internal,
  }));
  const series = [
    { key: "attendance", label: "Attendance %", color: c.signalLine },
    { key: "assignments", label: "Assignments done %", color: c.ice },
    { key: "internal", label: "Internal marks %", color: c.amber },
  ];
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={c.line} vertical={false} />
          <XAxis dataKey="week" tickFormatter={(v: string) => shortDate(v)} tick={{ fill: c.faint, fontSize: 11 }} axisLine={{ stroke: c.lineStrong }} tickLine={false} />
          <YAxis domain={[30, 100]} tick={{ fill: c.faint, fontSize: 11 }} axisLine={false} tickLine={false} />
          <ReferenceLine y={75} stroke={c.faint} strokeDasharray="4 4" />
          {series.map((s) => (
            <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} dot={false} />
          ))}
          <Legend iconType="plainline" wrapperStyle={{ fontSize: 11, color: c.muted }} />
          <Tooltip
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="eyebrow mb-1">Week ending {shortDate(String(payload[0].payload.week))}</p>
                  {series.map((s) => (
                    <p key={s.key} className="numeric" style={{ color: s.color }}>
                      {s.label}: {pct(payload[0].payload[s.key] as number | null)}
                    </p>
                  ))}
                </div>
              ) : null
            }
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function AttendanceScatter({ points }: { points: DistributionPoint[] }) {
  const c = useChartColors();
  const groups = (["low", "medium", "high"] as const).map((risk) => ({ risk, data: points.filter((p) => p.risk_level === risk) }));
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={c.line} />
          <XAxis type="number" dataKey="attendance" name="Attendance" unit="%" domain={[30, 100]} tick={{ fill: c.faint, fontSize: 11 }} axisLine={{ stroke: c.lineStrong }} tickLine={false} />
          <YAxis type="number" dataKey="predicted_score" name="Predicted" domain={[0, 100]} tick={{ fill: c.faint, fontSize: 11 }} axisLine={false} tickLine={false} />
          <ZAxis range={[28, 28]} />
          <ReferenceLine x={75} stroke={c.amber} strokeDasharray="4 4" label={{ value: "75%", fill: c.amber, fontSize: 10, position: "insideTopRight" }} />
          <ReferenceLine y={40} stroke={c.ember} strokeDasharray="4 4" label={{ value: "PASS", fill: c.ember, fontSize: 10, position: "insideBottomRight" }} />
          {groups.map((g) => (
            <Scatter key={g.risk} name={`${g.risk} risk`} data={g.data} fill={c.risk[g.risk]} fillOpacity={0.75} />
          ))}
          <Tooltip
            cursor={{ strokeDasharray: "3 3" }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="numeric text-ink">Attendance {pct(payload[0].payload.attendance)}</p>
                  <p className="numeric text-ink">Predicted {num(payload[0].payload.predicted_score)}</p>
                  <p className="text-faint">{payload[0].payload.risk_level} risk · anonymised</p>
                </div>
              ) : null
            }
          />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function FacultyOverviewPage() {
  const scope = useFacultyScope();
  const enabled = !!scope.classId;
  const filters = { subject_id: scope.subjectId, risk: scope.risk };
  const overview = useQuery({ queryKey: ["faculty", "overview", scope.classId, filters], queryFn: () => facultyApi.overview(scope.classId!, filters), enabled });
  const trends = useQuery({ queryKey: ["faculty", "trends", scope.classId, scope.weeks, scope.subjectId], queryFn: () => facultyApi.trends(scope.classId!, scope.weeks, scope.subjectId), enabled });
  const distribution = useQuery({ queryKey: ["faculty", "distribution", scope.classId, scope.subjectId], queryFn: () => facultyApi.distribution(scope.classId!, scope.subjectId), enabled });
  const subjects = useQuery({ queryKey: ["faculty", "subjects", scope.classId, scope.risk], queryFn: () => facultyApi.subjects(scope.classId!, scope.risk), enabled });
  const attention = useQuery({ queryKey: ["faculty", "attention", scope.classId, filters, 1, 5], queryFn: () => facultyApi.attention(scope.classId!, { ...filters, page: 1, page_size: 5 }), enabled });

  if (scope.classes.isLoading) return <PageSkeleton />;
  if (scope.classes.error) return <ErrorState error={scope.classes.error} onRetry={() => scope.classes.refetch()} />;
  if (!scope.classes.data?.length) {
    return <EmptyState icon={<Users className="size-5" />} title="No classes assigned yet" description="An administrator links faculty to classes. Once you're assigned, class analytics appear here." />;
  }
  const o = overview.data;
  return (
    <div>
      <PageHeader
        eyebrow={scope.current ? `${scope.current.name} · ${scope.current.academic_year}` : "Class analytics"}
        title={
          <>
            The class at a <em>glance</em>.
          </>
        }
        description="Aggregates from each student's latest prediction. Individual details appear only for students who have chosen to share them."
      />
      <FacultyFilters scope={scope} showWeeks />
      {overview.isLoading || !o ? (
        <Skeleton className="h-40" />
      ) : (
        <>
          <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <MetricTile label="Students" value={String(o.students_in_view)} unit={`of ${o.total_students}`} note={`${o.students_with_prediction} with a prediction${o.last_updated ? ` · latest ${relativeTime(o.last_updated)}` : ""}`} />
            <MetricTile label="Avg predicted" value={num(o.average_predicted_score, 1)} unit="/100" fill={(o.average_predicted_score ?? 0) / 100} threshold={0.4} note="Pass mark shown as the tick" />
            <MetricTile label="Avg attendance" value={num(o.average_attendance, 0)} unit="%" fill={(o.average_attendance ?? 0) / 100} threshold={0.75} warn={(o.average_attendance ?? 100) < 75} note="75% reference" />
            <MetricTile label="Assignments" value={num(o.average_assignment_completion, 0)} unit="% done" fill={(o.average_assignment_completion ?? 0) / 100} note={`Internal avg ${pct(o.average_internal)}`} />
          </div>
          <div className="grid gap-5 xl:grid-cols-12">
            <Card className="xl:col-span-4">
              <CardHeader eyebrow="Risk distribution" title={scope.subjectId ? "Subject risk" : "Overall risk"} description="Counts of students in view by risk level." />
              <p className="numeric mb-4 text-[44px] font-medium leading-none text-ember">
                {o.risk_distribution.high}
                <span className="ml-2 text-[14px] font-normal text-muted">high risk</span>
              </p>
              <RiskBar distribution={o.risk_distribution} height={16} />
            </Card>
            <Card className="xl:col-span-8">
              <CardHeader eyebrow="Trends" title={`Average prediction and risk mix · last ${scope.weeks} weeks`} />
              {trends.data?.length ? <ClassTrend points={trends.data} /> : <Skeleton className="h-72" />}
            </Card>
            <Card className="xl:col-span-12">
              <CardHeader
                eyebrow="Engagement trends"
                title="Attendance, assignment completion and internal marks over time"
                description="Class averages from each week's latest predictions — early signs of disengagement show up here before results do."
              />
              {trends.data?.length ? <EngagementTrend points={trends.data} /> : <Skeleton className="h-64" />}
            </Card>
            <Card className="xl:col-span-7">
              <CardHeader eyebrow="Attendance vs performance" title="Each dot is one student-subject (anonymised)" description="Where students sit relative to the 75% attendance line and the pass mark." />
              {distribution.data ? <AttendanceScatter points={distribution.data} /> : <Skeleton className="h-72" />}
            </Card>
            <Card className="xl:col-span-5">
              <CardHeader eyebrow="Weakest subjects" title="Lowest average predicted score" action={<Link to={`/faculty/subjects?class=${scope.classId}`} className="text-[13px] text-signal-line hover:underline">All subjects →</Link>} />
              <ul className="space-y-3">
                {subjects.data?.slice(0, 4).map((s) => (
                  <li key={s.subject_id}>
                    <div className="mb-1.5 flex items-baseline justify-between gap-2">
                      <span className="truncate text-[14px] text-ink">{s.name}</span>
                      <span className="numeric text-[13px] text-muted">
                        {num(s.average_predicted_score, 1)} · <span className="text-ember">{s.risk_distribution.high} high</span>
                      </span>
                    </div>
                    <RiskBar distribution={s.risk_distribution} showLegend={false} height={8} />
                  </li>
                ))}
              </ul>
            </Card>
            <Card className="xl:col-span-12">
              <CardHeader
                eyebrow="Requires attention"
                title={attention.data ? `${attention.data.total} student${attention.data.total === 1 ? "" : "s"} flagged` : "Students requiring attention"}
                description="Flagged for high overall risk, any high-risk subject, a sharp 14-day drop or low average attendance."
                action={<Link to={`/faculty/students?class=${scope.classId}`} className="inline-flex items-center gap-1 text-[13px] text-signal-line hover:underline">Full list <ArrowRight className="size-3.5" /></Link>}
              />
              <ul className="divide-y divide-line">
                {attention.data?.items.map((s) => (
                  <li key={s.student_id} className="flex flex-wrap items-center gap-3 py-3">
                    <span className="numeric w-14 text-[12px] text-faint">{s.roll_number}</span>
                    <span className="min-w-[140px] flex-1 font-medium text-ink">{s.name}</span>
                    <RiskPill level={s.risk_level} size="sm" />
                    <span className="numeric w-12 text-right text-ink">{s.predicted_score.toFixed(0)}</span>
                    <span className="hidden min-w-0 flex-[2] truncate text-[13px] text-muted md:block">{s.reasons.join(" · ")}</span>
                  </li>
                ))}
                {attention.data && !attention.data.items.length && <li className="py-3 text-sm text-muted">No students currently meet the attention criteria.</li>}
              </ul>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
