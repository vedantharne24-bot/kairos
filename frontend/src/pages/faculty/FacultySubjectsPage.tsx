import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BookOpen, CalendarDays } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { RiskBar } from "@/charts/RiskBar";
import { PageHeader } from "@/components/PageHeader";
import { Tag } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, PageSkeleton, Skeleton } from "@/components/ui/States";
import { useChartColors } from "@/hooks/useChartColors";
import { facultyApi } from "@/services/endpoints";
import type { SubjectAnalytics } from "@/services/types";
import { CATEGORY_LABEL, fullDate, num, pct, prob } from "@/utils/format";
import { FacultyFilters } from "./FacultyFilters";
import { useFacultyScope } from "./useFacultyScope";

function AverageBars({ subjects }: { subjects: SubjectAnalytics[] }) {
  const c = useChartColors();
  const data = subjects.map((s) => ({ code: s.code, score: s.average_predicted_score ?? 0, high: s.high_risk_share }));
  const color = (high: number) => (high >= 0.25 ? c.ember : high >= 0.1 ? c.amber : c.signalLine);
  return (
    <div style={{ height: Math.max(220, data.length * 46) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 40, left: 10, bottom: 4 }}>
          <CartesianGrid stroke={c.line} horizontal={false} />
          <XAxis type="number" domain={[0, 100]} tick={{ fill: c.faint, fontSize: 11 }} axisLine={{ stroke: c.lineStrong }} tickLine={false} />
          <YAxis type="category" dataKey="code" tick={{ fill: c.ink, fontSize: 12, fontFamily: "JetBrains Mono Variable" }} axisLine={false} tickLine={false} width={56} />
          <ReferenceLine x={40} stroke={c.ember} strokeDasharray="4 4" />
          <Tooltip
            cursor={{ fill: c.surface2 }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="numeric text-ink">{payload[0].payload.code}: avg {num(payload[0].payload.score, 1)}</p>
                  <p className="numeric text-muted">{prob(payload[0].payload.high)} of students high risk</p>
                </div>
              ) : null
            }
          />
          <Bar dataKey="score" radius={[0, 6, 6, 0]} maxBarSize={22} isAnimationActive>
            {data.map((d) => (
              <Cell key={d.code} fill={color(d.high)} />
            ))}
            <LabelList dataKey="score" position="right" formatter={(v: unknown) => Number(v).toFixed(1)} style={{ fill: c.ink, fontSize: 11, fontFamily: "JetBrains Mono Variable" }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function FacultySubjectsPage() {
  const scope = useFacultyScope();
  const subjects = useQuery({
    queryKey: ["faculty", "subjects", scope.classId, scope.risk],
    queryFn: () => facultyApi.subjects(scope.classId!, scope.risk),
    enabled: !!scope.classId,
  });
  if (scope.classes.isLoading) return <PageSkeleton />;
  if (scope.classes.error) return <ErrorState error={scope.classes.error} onRetry={() => scope.classes.refetch()} />;
  if (!scope.classes.data?.length) return <EmptyState icon={<BookOpen className="size-5" />} title="No classes assigned yet" />;
  const data = subjects.data ?? [];
  return (
    <div>
      <PageHeader
        eyebrow="Subject analytics"
        title={
          <>
            Where the class is <em>struggling</em>.
          </>
        }
        description="Weakest subjects first. Colour reflects the share of students at high risk (≥25% ember, ≥10% amber)."
      />
      <FacultyFilters scope={scope} showSubject={false} />
      {subjects.isLoading ? (
        <Skeleton className="h-96" />
      ) : subjects.error ? (
        <ErrorState error={subjects.error} onRetry={() => subjects.refetch()} />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[1fr_1.2fr]">
          <Card>
            <CardHeader eyebrow="Average predicted score" title="By subject" description="Dashed line: pass mark (40)." />
            <AverageBars subjects={data} />
          </Card>
          <div className="grid gap-4 sm:grid-cols-2">
            {data.map((s, i) => (
              <motion.div key={s.subject_id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
                <Card className="h-full">
                  <div className="mb-3 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-mono text-[10px] uppercase tracking-widest text-faint">{s.code}</p>
                      <h3 className="truncate text-[15px] font-semibold text-ink">{s.name}</h3>
                    </div>
                    <Tag>{CATEGORY_LABEL[s.category]}</Tag>
                  </div>
                  <p className="mb-3">
                    <span className="numeric text-3xl font-medium text-ink">{num(s.average_predicted_score, 1)}</span>
                    <span className="numeric text-[12px] text-faint"> avg · {s.students} students</span>
                  </p>
                  <RiskBar distribution={s.risk_distribution} height={8} />
                  <dl className="mt-4 grid grid-cols-2 gap-x-3 gap-y-2 border-t border-line pt-3 text-[12px]">
                    <div>
                      <dt className="text-faint">Attendance</dt>
                      <dd className={(s.average_attendance ?? 100) < 75 ? "numeric text-ember" : "numeric text-ink"}>{pct(s.average_attendance)}</dd>
                    </div>
                    <div>
                      <dt className="text-faint">Internal</dt>
                      <dd className="numeric text-ink">{pct(s.average_internal)}</dd>
                    </div>
                    <div>
                      <dt className="text-faint">Assignments</dt>
                      <dd className="numeric text-ink">{pct(s.average_assignment_completion)}</dd>
                    </div>
                    <div>
                      <dt className="text-faint">Study</dt>
                      <dd className="numeric text-ink">{num(s.average_study_hours, 1)} h/wk</dd>
                    </div>
                  </dl>
                  {s.exam_date && (
                    <p className="mt-3 flex items-center gap-1 text-[11px] text-faint">
                      <CalendarDays className="size-3" /> Exam {fullDate(s.exam_date)}
                    </p>
                  )}
                </Card>
              </motion.div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
