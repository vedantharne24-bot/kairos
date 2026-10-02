import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, EyeOff, Search, ShieldCheck, Users } from "lucide-react";
import { useState } from "react";
import { Sparkline } from "@/charts/RiskBar";
import { PageHeader } from "@/components/PageHeader";
import { Delta, RiskPill } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Sheet } from "@/components/ui/Overlay";
import { EmptyState, ErrorState, PageSkeleton, Skeleton } from "@/components/ui/States";
import { useDebounced } from "@/hooks/useDebounced";
import { ApiError } from "@/services/api";
import { facultyApi } from "@/services/endpoints";
import type { AttentionItem } from "@/services/types";
import { pct, prob, relativeTime } from "@/utils/format";
import { FacultyFilters } from "./FacultyFilters";
import { useFacultyScope } from "./useFacultyScope";

function StudentSheet({ student, onClose }: { student: AttentionItem | null; onClose: () => void }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["faculty", "student", student?.student_id],
    queryFn: () => facultyApi.student(student!.student_id),
    enabled: !!student,
    retry: false,
  });
  const denied = error instanceof ApiError && error.status === 403;
  return (
    <Sheet open={!!student} onClose={onClose} title={student?.name ?? ""} subtitle={student && `Roll ${student.roll_number} · predicted ${student.predicted_score.toFixed(0)}`}>
      {isLoading && <Skeleton className="h-80" />}
      {denied && (
        <EmptyState
          icon={<EyeOff className="size-5" />}
          title="Details not shared"
          description="This student has chosen not to share detailed predictions with faculty. You can still see them in the class attention list and aggregates."
        />
      )}
      {error && !denied && <ErrorState error={error} />}
      {data && (
        <div className="space-y-5">
          <p className="flex items-center gap-2 rounded-xl border border-ice/30 bg-ice-soft px-3 py-2 text-[12px] text-ice">
            <ShieldCheck className="size-4 shrink-0" /> {data.privacy_note}
          </p>
          {data.latest && (
            <div className="flex items-center justify-between rounded-2xl border border-line p-4">
              <div>
                <p className="eyebrow">Overall</p>
                <p className="numeric text-4xl font-medium text-ink">{data.latest.overall_score.toFixed(0)}</p>
                <p className="text-[12px] text-muted">pass all {prob(data.latest.pass_probability)} · updated {relativeTime(data.latest.created_at)}</p>
              </div>
              <div className="text-right">
                <RiskPill level={data.latest.risk_level} />
                <div className="mt-3">
                  <Sparkline values={data.history.map((h) => h.overall_score)} width={120} height={34} />
                </div>
              </div>
            </div>
          )}
          <ul className="space-y-3">
            {data.latest?.subjects.map((s) => (
              <li key={s.code} className="rounded-2xl border border-line p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-ink">{s.name}</span>
                  <span className="flex items-center gap-2">
                    <span className="numeric text-ink">{s.predicted_score.toFixed(0)}</span>
                    <RiskPill level={s.risk_level} size="sm" suffix="" />
                  </span>
                </div>
                <p className="mt-1 text-[12px] text-faint">
                  Attendance {pct(s.attendance_pct)} · Internal {pct(s.internal_pct)} · Assignments {pct(s.assignment_completion_pct)}
                </p>
                {s.flags.length > 0 && (
                  <ul className="mt-2 space-y-0.5">
                    {s.flags.map((f, i) => (
                      <li key={i} className="text-[12px] text-muted">
                        · <span className="text-ink">{f.label}</span> — {f.detail}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Sheet>
  );
}

export default function FacultyStudentsPage() {
  const scope = useFacultyScope();
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<AttentionItem | null>(null);
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim(), 300);
  const filters = { subject_id: scope.subjectId, risk: scope.risk };
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["faculty", "attention", scope.classId, filters, page, 15, q],
    queryFn: () => facultyApi.attention(scope.classId!, { ...filters, page, page_size: 15, q: q || undefined }),
    enabled: !!scope.classId,
  });
  if (scope.classes.isLoading) return <PageSkeleton />;
  if (!scope.classes.data?.length) return <EmptyState icon={<Users className="size-5" />} title="No classes assigned yet" />;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  return (
    <div>
      <PageHeader
        eyebrow="Students requiring attention"
        title={
          <>
            Who needs a <em>conversation</em>.
          </>
        }
        description="Only what's needed to act: name, roll number, risk and reasons. Contact details, study plans and personal notes are never shown to faculty."
      />
      <FacultyFilters scope={scope} />
      <div className="relative mb-4 max-w-sm">
        <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
        <input
          type="search"
          aria-label="Search students by name or roll number"
          placeholder="Search by name or roll number"
          className="field pl-10"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
        />
      </div>
      {isLoading ? (
        <Skeleton className="h-96" />
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data?.items.length ? (
        <EmptyState
          icon={<Users className="size-5" />}
          title={q ? "No matching students" : "No students flagged"}
          description={q ? `Nobody matching “${q}” currently meets the attention criteria in this view.` : "Nobody in this view currently meets the attention criteria."}
        />
      ) : (
        <Card padded={false}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-line-strong text-faint">
                  {["Roll", "Student", "Risk", "Predicted", "14-day change", "Attendance", "Weakest subject", "Why flagged", ""].map((h) => (
                    <th key={h} scope="col" className="px-4 py-3 font-mono text-[10px] font-normal uppercase tracking-widest first:pl-6">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((s) => (
                  <tr key={s.student_id} className="border-b border-line transition-colors last:border-0 hover:bg-surface-2/60">
                    <td className="numeric px-4 py-3 pl-6 text-faint">{s.roll_number}</td>
                    <th scope="row" className="px-4 py-3 font-medium text-ink">{s.name}</th>
                    <td className="px-4 py-3"><RiskPill level={s.risk_level} size="sm" suffix="" /></td>
                    <td className="numeric px-4 py-3 text-ink">{s.predicted_score.toFixed(0)}</td>
                    <td className="px-4 py-3"><Delta value={s.change_14d} /></td>
                    <td className={(s.attendance_avg ?? 100) < 75 ? "numeric px-4 py-3 text-ember" : "numeric px-4 py-3 text-muted"}>{pct(s.attendance_avg)}</td>
                    <td className="px-4 py-3 text-muted">
                      {s.weakest_subject.code} <span className="numeric text-ink">{s.weakest_subject.predicted_score.toFixed(0)}</span>
                    </td>
                    <td className="max-w-[260px] px-4 py-3 text-[12px] text-muted">{s.reasons.join(" · ")}</td>
                    <td className="px-4 py-3 pr-6 text-right">
                      <Button size="sm" variant="secondary" onClick={() => setOpen(s)} aria-label={`View details for ${s.name}`}>
                        {s.details_shared ? "Details" : <span className="flex items-center gap-1"><EyeOff className="size-3" /> Private</span>}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-line px-6 py-3 text-[13px] text-muted">
            <span>
              {data.total} student{data.total === 1 ? "" : "s"} · page {page} of {pages}
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)} icon={<ChevronLeft className="size-3.5" />}>
                Prev
              </Button>
              <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Next <ChevronRight className="size-3.5" />
              </Button>
            </div>
          </div>
        </Card>
      )}
      <StudentSheet student={open} onClose={() => setOpen(null)} />
    </div>
  );
}
