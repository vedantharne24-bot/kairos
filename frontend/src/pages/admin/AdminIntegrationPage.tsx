import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CheckCircle2, CircleAlert, DatabaseZap, RefreshCw, Webhook } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { MetricTile } from "@/components/domain/MetricTile";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { adminApi } from "@/services/endpoints";
import { cn } from "@/utils/cn";
import { relativeTime } from "@/utils/format";

const TRIGGER_LABEL: Record<string, string> = { schedule: "Scheduled poll", webhook: "College webhook", manual: "Manual", link: "Account linked", seed: "Seed" };
const KIND_LABEL: Record<string, string> = { changes: "Change feed", full: "Full re-import", student: "Student", faculty: "Faculty", catalog: "Catalog" };

export default function AdminIntegrationPage() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["admin", "integration"], queryFn: adminApi.integration, refetchInterval: 15_000 });
  const sync = useMutation({
    mutationFn: adminApi.integrationSync,
    onSuccess: (r) => {
      queryClient.setQueryData(["admin", "integration"], r.integration);
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      if (r.result.error) toast.error("Sync failed", r.result.error);
      else if (r.result.skipped) toast.success("A sync is already running", "It will finish on its own.");
      else toast.success("Sync complete", `${r.result.students} student${r.result.students === 1 ? "" : "s"} updated · ${r.result.recalculated} prediction${r.result.recalculated === 1 ? "" : "s"} recalculated.`);
    },
    onError: (err) => toast.error("Sync failed", err instanceof ApiError ? err.message : undefined),
  });

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  return (
    <div>
      <PageHeader
        eyebrow="Administration"
        title={
          <>
            College <em>sync</em>.
          </>
        }
        description="Attendance, marks, assignments, results, exam dates and faculty timetables flow in from the college ERP. Teachers record them once, in the college system — Kairos keeps itself up to date."
        actions={
          data.enabled && (
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" loading={sync.isPending && sync.variables === "changes"} icon={<RefreshCw className="size-4" />} onClick={() => sync.mutate("changes")}>
                Sync changes now
              </Button>
              <Button variant="ghost" loading={sync.isPending && sync.variables === "full"} icon={<DatabaseZap className="size-4" />} onClick={() => sync.mutate("full")}>
                Full re-import
              </Button>
            </div>
          )
        }
      />
      {!data.enabled ? (
        <EmptyState
          icon={<Building2 className="size-5" />}
          title="No college system connected"
          description="Set COLLEGE_API_URL and COLLEGE_API_KEY in backend/.env (see docs/DEPLOYMENT.md). Until then Kairos runs stand-alone and students enter their data themselves."
        />
      ) : (
        <>
          <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricTile label="Students linked" value={`${data.students.linked} / ${data.students.total}`} />
            <MetricTile label="Faculty linked" value={String(data.faculty_linked)} />
            <MetricTile label="Change feed position" value={`#${data.cursor}`} />
            <MetricTile label="Last checked" value={data.last_check ? relativeTime(`${data.last_check}Z`) : "—"} />
          </div>
          <Card className="mb-5">
            <CardHeader eyebrow="Connection" title={data.api_url ?? ""} />
            <ul className="grid gap-3 text-[13px] sm:grid-cols-3">
              <li className="flex items-start gap-2">
                <Webhook className="mt-0.5 size-4 text-signal-line" />
                <span>
                  <span className="block text-ink">Webhooks {data.webhooks ? "verified" : "off"}</span>
                  <span className="text-faint">{data.webhooks ? "The college pings Kairos the moment something changes (HMAC-signed)." : "Set COLLEGE_WEBHOOK_SECRET to accept change notifications."}</span>
                </span>
              </li>
              <li className="flex items-start gap-2">
                <RefreshCw className="mt-0.5 size-4 text-signal-line" />
                <span>
                  <span className="block text-ink">{data.poll_seconds > 0 ? `Polls every ${data.poll_seconds} s` : "Polling off"}</span>
                  <span className="text-faint">A safety net: a missed webhook only delays an update until the next poll.</span>
                </span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 size-4 text-signal-line" />
                <span>
                  <span className="block text-ink">Read-only, by consent</span>
                  <span className="text-faint">Students and faculty link with their PRN / staff ID and a code sent to their college email.</span>
                </span>
              </li>
            </ul>
          </Card>
          <Card>
            <CardHeader eyebrow="Audit trail" title="Recent syncs" description="Idle polls (nothing changed) are not listed." />
            {data.runs.length === 0 ? (
              <p className="text-[13px] text-muted">No syncs yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-line-strong text-faint">
                      {["When", "What", "Trigger", "Changes", "Students", "Recalculated", "Result"].map((h) => (
                        <th key={h} scope="col" className="pb-2 pr-3 font-mono text-[10px] font-normal uppercase tracking-widest">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.runs.map((r) => (
                      <tr key={r.id} className="border-b border-line last:border-0">
                        <td className="py-2 pr-3 text-muted">{relativeTime(r.started_at)}</td>
                        <td className="py-2 pr-3 text-ink">{KIND_LABEL[r.kind] ?? r.kind}</td>
                        <td className="py-2 pr-3 text-muted">{TRIGGER_LABEL[r.trigger] ?? r.trigger}</td>
                        <td className="numeric py-2 pr-3">{r.events || "—"}</td>
                        <td className="numeric py-2 pr-3">{r.students}</td>
                        <td className="numeric py-2 pr-3">{r.recalculated}</td>
                        <td className={cn("py-2", r.status === "error" ? "text-ember" : "text-signal-line")}>
                          <span className="flex items-center gap-1.5">
                            {r.status === "error" ? <CircleAlert className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
                            <span className="truncate">{r.message || (r.status === "error" ? "Failed" : "OK")}</span>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
