import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Award, Copy, Lock, Share2, Target } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TrendChart } from "@/charts/TrendChart";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ChipGroup } from "@/components/ui/Controls";
import { ProgressBar } from "@/components/ui/Progress";
import { ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { useChartColors } from "@/hooks/useChartColors";
import { ApiError } from "@/services/api";
import { studentApi } from "@/services/endpoints";
import type { Progress } from "@/services/types";
import { cn } from "@/utils/cn";
import { fullDate, shortDate } from "@/utils/format";

function StudyBars({ data }: { data: Progress["study_minutes_by_week"] }) {
  const c = useChartColors();
  const rows = data.map((d) => ({ week: d.week_start, hours: Math.round((d.minutes / 60) * 10) / 10 }));
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <CartesianGrid stroke={c.line} vertical={false} />
          <XAxis dataKey="week" tickFormatter={(v: string) => shortDate(v)} tick={{ fill: c.faint, fontSize: 11 }} axisLine={{ stroke: c.lineStrong }} tickLine={false} />
          <YAxis tick={{ fill: c.faint, fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip
            cursor={{ fill: c.surface2 }}
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px] shadow-[var(--shadow-lift)]">
                  <p className="eyebrow">Week of {shortDate(String(payload[0].payload.week))}</p>
                  <p className="numeric text-ink">{payload[0].value} h logged</p>
                </div>
              ) : null
            }
          />
          <Bar dataKey="hours" fill={c.signalLine} radius={[6, 6, 2, 2]} maxBarSize={36} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function ExamOutcome({ outcome }: { outcome: Progress["exam_outcomes"][number] }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [value, setValue] = useState(outcome.actual_score != null ? String(outcome.actual_score) : "");
  const save = useMutation({
    mutationFn: () => studentApi.recordResult(outcome.subject_id, Number(value)),
    onSuccess: (r) => {
      toast.success("Result saved", r.message);
      queryClient.invalidateQueries({ queryKey: ["progress"] });
    },
    onError: (err) => toast.error("Couldn't save", err instanceof ApiError ? err.message : undefined),
  });
  const diff = outcome.actual_score != null && outcome.predicted_score != null ? outcome.actual_score - outcome.predicted_score : null;
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border border-line px-3 py-2.5">
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[14px] text-ink">{outcome.subject}</span>
        <span className="text-[11px] text-faint">{outcome.exam_date ? `Exam ${fullDate(outcome.exam_date)}` : "No exam date"}</span>
      </span>
      <span className="numeric text-[13px] text-muted">predicted {outcome.predicted_score?.toFixed(0) ?? "—"}</span>
      {outcome.exam_passed ? (
        <span className="flex items-center gap-2">
          <input
            aria-label={`Actual score for ${outcome.subject}`}
            className="field numeric w-20 py-1.5"
            type="number"
            min={0}
            max={100}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <Button size="sm" variant="secondary" disabled={value === "" || Number(value) < 0 || Number(value) > 100} loading={save.isPending} onClick={() => save.mutate()}>
            Save
          </Button>
          {diff !== null && <span className={cn("numeric text-[12px]", Math.abs(diff) <= 9 ? "text-signal-line" : "text-amber")}>{diff >= 0 ? "+" : ""}{diff.toFixed(0)} vs prediction</span>}
        </span>
      ) : (
        <span className="flex items-center gap-1 text-[12px] text-faint">
          <Lock className="size-3" /> after the exam
        </span>
      )}
    </li>
  );
}

function Referral() {
  const toast = useToast();
  const { data } = useQuery({ queryKey: ["profile"], queryFn: studentApi.profile });
  if (!data) return null;
  const link = `${window.location.origin}/register?ref=${data.referral_code}`;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      toast.success("Invite link copied");
    } catch {
      toast.error("Couldn't copy", link);
    }
  };
  const share = async () => {
    if (navigator.share) {
      try {
        await navigator.share({ title: "Kairos", text: "I'm using Kairos to see where I stand before exams — join with my link:", url: link });
      } catch {
        /* user cancelled */
      }
    } else copy();
  };
  return (
    <Card className="relative overflow-hidden">
      <div className="pointer-events-none absolute -right-20 -top-20 size-60 rounded-full bg-[radial-gradient(circle,var(--k-signal-soft),transparent_70%)]" aria-hidden />
      <CardHeader eyebrow="Study circle" title="Invite classmates" description="Your invite shares only a sign-up link — never your marks or predictions." />
      <div className="flex items-center gap-2 rounded-xl border border-line bg-surface-2 p-1.5 pl-3">
        <code className="min-w-0 flex-1 truncate font-mono text-[12px] text-muted">{link}</code>
        <Button size="sm" variant="secondary" icon={<Copy className="size-3.5" />} onClick={copy}>Copy</Button>
        <Button size="sm" icon={<Share2 className="size-3.5" />} onClick={share}>Share</Button>
      </div>
      <p className="mt-3 text-[13px] text-muted">
        <span className="numeric text-ink">{data.referrals}</span> classmate{data.referrals === 1 ? " has" : "s have"} joined with your link.
      </p>
    </Card>
  );
}

export default function ProgressPage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["progress"], queryFn: studentApi.progress });
  const [subjects, setSubjects] = useState<string[]>([]);
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  const codes = [...new Set(data.history.flatMap((h) => h.subjects.map((s) => s.code)))];
  const first = data.history[0];
  const last = data.history.at(-1);

  return (
    <div>
      <PageHeader
        eyebrow="Progress"
        title={
          <>
            How far you've <em>come</em>.
          </>
        }
        description={
          first && last
            ? `From ${first.overall_score.toFixed(0)} on ${shortDate(first.created_at)} to ${last.overall_score.toFixed(0)} today — across ${data.history.length} recalculations.`
            : "Your prediction history will build up here."
        }
      />
      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader
            eyebrow="Prediction history"
            title="Overall trajectory"
            description="Add subjects to compare their individual lines."
            action={<Target className="size-4 text-faint" />}
          />
          <div className="mb-4">
            <ChipGroup label="Compare subjects" options={codes.map((c) => ({ value: c, label: c }))} selected={subjects} onToggle={(c) => setSubjects((cur) => (cur.includes(c) ? cur.filter((x) => x !== c) : [...cur, c]))} />
          </div>
          <TrendChart history={data.history} subjectCodes={subjects} height={300} />
        </Card>
        <Card>
          <CardHeader eyebrow="Achievements" title={`${data.achievements.length} of ${data.achievements.length + data.locked_achievements.length} earned`} action={<Award className="size-4 text-signal-line" />} />
          <ul className="grid grid-cols-1 gap-2">
            {data.achievements.map((a, i) => (
              <motion.li key={a.code} initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.05 }} className="flex items-start gap-3 rounded-xl border border-signal-line/30 bg-signal-soft/50 p-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-signal text-signal-ink">
                  <Award className="size-4" />
                </span>
                <span>
                  <span className="block text-[14px] font-medium text-ink">{a.title}</span>
                  <span className="block text-[12px] text-muted">{a.description}</span>
                  {a.awarded_at && <span className="text-[11px] text-faint">{shortDate(a.awarded_at)}</span>}
                </span>
              </motion.li>
            ))}
            {data.locked_achievements.map((a) => (
              <li key={a.code} className="flex items-start gap-3 rounded-xl border border-dashed border-line p-3 opacity-70">
                <span className="grid size-8 shrink-0 place-items-center rounded-full bg-surface-3 text-faint">
                  <Lock className="size-3.5" />
                </span>
                <span>
                  <span className="block text-[14px] text-muted">{a.title}</span>
                  <span className="block text-[12px] text-faint">{a.description}</span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader eyebrow="Study activity" title="Hours logged per week" description="From your study log, including completed plan sessions." />
          {data.study_minutes_by_week.length ? <StudyBars data={data.study_minutes_by_week} /> : <p className="text-sm text-muted">No sessions logged yet.</p>}
        </Card>
        <Card>
          <CardHeader eyebrow="Plan follow-through" title="Weekly plans" />
          <ul className="space-y-3">
            {data.plans.map((p) => (
              <li key={p.id}>
                <div className="mb-1 flex justify-between text-[12px]">
                  <span className="text-ink">
                    {shortDate(p.week_start)} – {shortDate(p.week_end)} {p.status === "active" && <span className="text-signal-line">· current</span>}
                  </span>
                  <span className="numeric text-muted">{p.completion_pct.toFixed(0)}%</span>
                </div>
                <ProgressBar value={p.completion_pct / 100} label={`Plan ${p.week_start}`} />
              </li>
            ))}
            {!data.plans.length && <li className="text-sm text-muted">No plans yet.</li>}
          </ul>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader
            eyebrow="Future exam tracking"
            title="Predicted vs actual"
            description="After each exam, record your real score. It shows how accurate Kairos was for you — and, with your institution's approval, pseudonymised results can help train better future models."
          />
          <ul className="space-y-2">
            {data.exam_outcomes.map((o) => (
              <ExamOutcome key={o.subject_id} outcome={o} />
            ))}
          </ul>
        </Card>
        <Referral />
      </div>
    </div>
  );
}
