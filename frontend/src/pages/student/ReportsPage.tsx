import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowUpRight, FilePlus2, FileText } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/PageHeader";
import { Delta, RiskPill } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { reportApi } from "@/services/endpoints";
import { relativeTime, shortDate } from "@/utils/format";

export default function ReportsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { data = [], isLoading, error, refetch } = useQuery({ queryKey: ["reports"], queryFn: reportApi.list });
  const generate = useMutation({
    mutationFn: reportApi.generate,
    onSuccess: (report) => {
      queryClient.invalidateQueries({ queryKey: ["reports"] });
      toast.success("Report generated from your latest data");
      navigate(`/app/reports/${report.id}`);
    },
    onError: (err) => toast.error("Couldn't generate the report", err instanceof ApiError ? err.message : undefined),
  });

  if (isLoading) return <PageSkeleton />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  return (
    <div>
      <PageHeader
        eyebrow="Weekly performance reports"
        title={
          <>
            Your week, in <em>one page</em>.
          </>
        }
        description="A dated snapshot of your predictions, risk changes, attendance, assignments, study time and next actions. A new one is created automatically each week; generate one any time to refresh this week's."
        actions={
          <Button icon={<FilePlus2 className="size-4" />} loading={generate.isPending} onClick={() => generate.mutate()}>
            Generate this week's
          </Button>
        }
      />
      {data.length === 0 ? (
        <EmptyState icon={<FileText className="size-5" />} title="No reports yet" description="Your first weekly report is generated automatically after your first prediction." />
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((r, i) => (
            <motion.li key={r.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}>
              <Link to={`/app/reports/${r.id}`} className="card group block p-5 transition-all hover:-translate-y-0.5 hover:shadow-[var(--shadow-lift)]">
                <div className="flex items-start justify-between">
                  <div>
                    <p className="eyebrow">Week of</p>
                    <p className="display text-[26px] leading-tight text-ink">
                      {shortDate(r.week_start)} – {shortDate(r.week_end)}
                    </p>
                  </div>
                  <ArrowUpRight className="size-5 text-faint transition-colors group-hover:text-signal-line" />
                </div>
                <div className="mt-5 flex items-end justify-between">
                  <p>
                    <span className="numeric text-3xl font-medium text-ink">{r.overall_score?.toFixed(0) ?? "—"}</span>
                    <span className="numeric text-faint">/100</span>
                    <span className="ml-2 text-[13px]">
                      <Delta value={r.change} />
                    </span>
                  </p>
                  {r.risk_level && <RiskPill level={r.risk_level} size="sm" />}
                </div>
                <p className="mt-3 text-[11px] text-faint">Generated {relativeTime(r.generated_at)}</p>
              </Link>
            </motion.li>
          ))}
        </ul>
      )}
    </div>
  );
}
