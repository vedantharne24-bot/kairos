import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { BellOff, CheckCheck, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { AlertRow } from "@/components/domain/AlertRow";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Segmented } from "@/components/ui/Controls";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { alertApi } from "@/services/endpoints";

type Filter = "all" | "unread" | "critical" | "warning" | "info";

export default function AlertsPage() {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<Filter>("all");
  const { data = [], isLoading, error, refetch } = useQuery({ queryKey: ["alerts", "list"], queryFn: () => alertApi.list(false) });
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["alerts"] });
    queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const toggle = useMutation({ mutationFn: ({ id, read }: { id: number; read: boolean }) => alertApi.markRead(id, read), onSuccess: invalidate });
  const readAll = useMutation({ mutationFn: alertApi.readAll, onSuccess: invalidate });

  if (isLoading) return <PageSkeleton />;
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;

  const unread = data.filter((a) => !a.is_read).length;
  const visible = data.filter((a) => (filter === "all" ? true : filter === "unread" ? !a.is_read : a.severity === filter));
  return (
    <div>
      <PageHeader
        eyebrow={`Early warnings · ${unread} unread`}
        title={
          <>
            Heads-up, <em>early</em>.
          </>
        }
        description="Alerts fire when your data or predictions cross a threshold — falling attendance, a drop in a subject's prediction, a subject turning high-risk, study activity slipping or an exam approaching."
        actions={
          <Button variant="secondary" icon={<CheckCheck className="size-4" />} disabled={!unread} loading={readAll.isPending} onClick={() => readAll.mutate()}>
            Mark all read
          </Button>
        }
      />
      <div className="mb-5 overflow-x-auto pb-1">
        <Segmented
          label="Filter alerts"
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: `All (${data.length})` },
            { value: "unread", label: `Unread (${unread})` },
            { value: "critical", label: "Critical" },
            { value: "warning", label: "Warning" },
            { value: "info", label: "Info" },
          ]}
        />
      </div>
      <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
        <Card padded={false} className="p-2 sm:p-3">
          {visible.length ? (
            <ul className="divide-y divide-line">
              <AnimatePresence initial={false}>
                {visible.map((a) => (
                  <motion.li key={a.id} layout initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="py-1">
                    <AlertRow alert={a} onToggleRead={() => toggle.mutate({ id: a.id, read: !a.is_read })} />
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          ) : (
            <EmptyState icon={<BellOff className="size-5" />} title="Nothing here" description={filter === "all" ? "No alerts yet — Kairos will warn you early if something slips." : "No alerts match this filter."} className="border-0" />
          )}
        </Card>
        <Card className="h-fit">
          <p className="eyebrow mb-3 flex items-center gap-2">
            <ShieldCheck className="size-3.5 text-signal-line" /> No spam, by design
          </p>
          <ul className="space-y-2.5 text-[13px] leading-relaxed text-muted">
            <li>The same warning isn't repeated within its cool-down period (7 days by default) unless it gets more serious.</li>
            <li>At most a handful of new alerts per recalculation, most severe first.</li>
            <li>Warnings and critical alerts also go to your email (and WhatsApp, if enabled) — the badges show each delivery's status.</li>
            <li>Thresholds are set by your institution's administrator.</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
