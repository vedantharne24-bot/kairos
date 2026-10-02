import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, Printer } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Delta, RiskPill } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { reportApi } from "@/services/endpoints";
import { cn } from "@/utils/cn";
import { fullDate, hours, num, pct, prob, shortDate } from "@/utils/format";

export default function ReportDetailPage() {
  const { reportId } = useParams();
  const toast = useToast();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["reports", reportId], queryFn: () => reportApi.get(Number(reportId)) });
  const pdf = useMutation({
    mutationFn: () => reportApi.pdf(Number(reportId), data!.week_start),
    onError: (err) => toast.error("Couldn't download the PDF", err instanceof ApiError ? err.message : undefined),
  });
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  const c = data.content;
  const p = c.prediction;

  return (
    <article>
      <div className="no-print mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link to="/app/reports" className="inline-flex items-center gap-1.5 text-[13px] text-muted hover:text-ink">
          <ArrowLeft className="size-4" /> All reports
        </Link>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" icon={<Printer className="size-3.5" />} onClick={() => window.print()}>
            Print
          </Button>
          <Button size="sm" icon={<Download className="size-3.5" />} loading={pdf.isPending} onClick={() => pdf.mutate()}>
            Download PDF
          </Button>
        </div>
      </div>

      <header className="mb-6">
        <p className="eyebrow mb-2">Weekly performance report</p>
        <h1 className="display text-[44px] leading-[1.02] text-ink sm:text-[56px]">
          {fullDate(c.period.start)} – {fullDate(c.period.end)}
        </h1>
        <p className="mt-2 text-[13px] text-faint">Generated {fullDate(data.generated_at)} from prediction #{p.id}</p>
      </header>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card bracketed className="lg:col-span-1">
          <p className="eyebrow">Predicted overall</p>
          <p className="mt-2">
            <span className="numeric text-[64px] font-medium leading-none tracking-tight text-ink">{p.overall_score.toFixed(0)}</span>
            <span className="numeric text-faint">/100</span>
          </p>
          <p className="numeric mt-1 text-[13px] text-muted">likely {p.interval_low.toFixed(0)}–{p.interval_high.toFixed(0)}</p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <RiskPill level={p.risk_level} />
            {p.previous_risk_level && p.previous_risk_level !== p.risk_level && <span className="text-[12px] text-muted">was {p.previous_risk_level}</span>}
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-line pt-4 text-[13px]">
            <div>
              <dt className="eyebrow text-[9.5px]">vs last week</dt>
              <dd className="mt-1">
                <Delta value={p.change} suffix=" marks" />
              </dd>
            </div>
            <div>
              <dt className="eyebrow text-[9.5px]">Pass all</dt>
              <dd className="numeric mt-1 text-ink">{prob(p.pass_probability)}</dd>
            </div>
          </dl>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader eyebrow="Highlights" title="This week at a glance" />
          <ul className="space-y-2.5">
            {c.highlights.map((h, i) => (
              <li key={i} className="flex gap-3 text-[15px] leading-relaxed text-ink">
                <span className="numeric mt-0.5 text-[12px] text-signal-line">{String(i + 1).padStart(2, "0")}</span>
                {h}
              </li>
            ))}
          </ul>
          <div className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-4">
            <div>
              <p className="eyebrow text-[9.5px]">Attendance avg</p>
              <p className={cn("numeric mt-1 text-xl", (c.attendance_avg ?? 100) < c.attendance_threshold ? "text-ember" : "text-ink")}>{pct(c.attendance_avg)}</p>
            </div>
            <div>
              <p className="eyebrow text-[9.5px]">Assignments</p>
              <p className="numeric mt-1 text-xl text-ink">{pct(c.assignment_completion_avg)}</p>
            </div>
            <div>
              <p className="eyebrow text-[9.5px]">Logged study</p>
              <p className="numeric mt-1 text-xl text-ink">{hours(c.study.logged_minutes)}</p>
            </div>
            <div>
              <p className="eyebrow text-[9.5px]">Plan done</p>
              <p className="numeric mt-1 text-xl text-ink">{c.study.plan_completion_pct === null ? "—" : `${c.study.plan_completion_pct.toFixed(0)}%`}</p>
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-3" padded={false}>
          <div className="p-5 pb-0 sm:p-6 sm:pb-0">
            <CardHeader eyebrow="Subjects" title="Performance by subject" />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-line-strong text-faint">
                  {["Subject", "Predicted", "Change", "Risk", "Pass", "Attendance", "Internal", "Assignments", "Study h/wk"].map((h) => (
                    <th key={h} scope="col" className="px-4 py-2.5 font-mono text-[10px] font-normal uppercase tracking-widest first:pl-6">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.subjects.map((s) => (
                  <tr key={s.subject_id} className="border-b border-line last:border-0">
                    <th scope="row" className="px-4 py-3 pl-6 font-medium text-ink">{s.name}</th>
                    <td className="numeric px-4 py-3 text-ink">{s.predicted_score.toFixed(0)}</td>
                    <td className="px-4 py-3"><Delta value={s.change} /></td>
                    <td className="px-4 py-3"><RiskPill level={s.risk_level} size="sm" suffix="" /></td>
                    <td className="numeric px-4 py-3 text-muted">{prob(s.pass_probability)}</td>
                    <td className={cn("numeric px-4 py-3", (s.attendance_pct ?? 100) < c.attendance_threshold ? "text-ember" : "text-muted")}>{pct(s.attendance_pct)}</td>
                    <td className="numeric px-4 py-3 text-muted">{pct(s.internal_pct)}</td>
                    <td className="numeric px-4 py-3 text-muted">{pct(s.assignment_completion_pct)}</td>
                    <td className="numeric px-4 py-3 text-muted">{num(s.study_hours_per_week, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader eyebrow="Strong & weak" title="Where you stand" />
          <p className="eyebrow mb-1.5 text-signal-line">Strong</p>
          <p className="mb-4 text-[14px] text-ink">{c.strong_subjects.join(", ") || "None at your target yet"}</p>
          <p className="eyebrow mb-1.5 text-ember">Needs work</p>
          <p className="text-[14px] text-ink">{c.weak_subjects.join(", ") || "None"}</p>
        </Card>
        <Card>
          <CardHeader eyebrow="Next best actions" title="Carry into next week" />
          <ol className="space-y-2">
            {c.recommendations.map((r, i) => (
              <li key={i} className="flex gap-2 text-[13px] text-ink">
                <span className="numeric text-faint">{i + 1}.</span>
                <span>
                  {r.title}
                  {r.estimated_impact ? <span className="numeric ml-1 text-signal-line">≈ +{r.estimated_impact.toFixed(1)}</span> : null}
                </span>
              </li>
            ))}
          </ol>
        </Card>
        <Card>
          <CardHeader eyebrow="Alerts & badges" title={`${c.alerts.total} alert${c.alerts.total === 1 ? "" : "s"} this week`} />
          <ul className="space-y-1.5 text-[13px]">
            {c.alerts.items.map((a, i) => (
              <li key={i} className="flex justify-between gap-2">
                <span className="truncate text-ink">{a.title}</span>
                <span className="shrink-0 text-faint">{shortDate(a.created_at)}</span>
              </li>
            ))}
          </ul>
          {c.achievements.length > 0 && <p className="mt-3 text-[13px] text-signal-line">Earned: {c.achievements.map((a) => a.title).join(", ")}</p>}
        </Card>
      </div>
      <p className="mt-6 text-center text-[12px] text-faint">{c.disclaimer}</p>
    </article>
  );
}
