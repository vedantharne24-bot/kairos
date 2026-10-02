import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu } from "lucide-react";
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/PageHeader";
import { Tag } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { adminApi } from "@/services/endpoints";
import { fullDate, num } from "@/utils/format";

export default function AdminModelsPage() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["admin", "models"], queryFn: adminApi.models });
  const activate = useMutation({
    mutationFn: adminApi.activate,
    onSuccess: (r) => {
      queryClient.invalidateQueries({ queryKey: ["admin"] });
      toast.success(`Activated ${r.active}`, "New predictions will use this model.");
    },
    onError: (err) => toast.error("Couldn't activate", err instanceof ApiError ? err.message : undefined),
  });
  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  return (
    <div>
      <PageHeader
        eyebrow="Administration"
        title={
          <>
            Model <em>registry</em>.
          </>
        }
        description="Every trained artifact found in the model directory, with its held-out test metrics. Train a new version with python -m kairos_ml.training.train, then activate it here."
      />
      {!data.length ? (
        <EmptyState icon={<Cpu className="size-5" />} title="No models registered" description="Run the training pipeline to create the first model version." />
      ) : (
        <div className="space-y-4">
          {data.map((m) => (
            <Card key={m.id} bracketed={m.is_active}>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="flex items-center gap-2 font-mono text-[15px] text-ink">
                    {m.version} {m.is_active && <CheckCircle2 className="size-4 text-signal-line" aria-label="Active" />}
                  </p>
                  <p className="mt-1 text-[13px] text-muted">
                    {m.regression_algorithm} (marks) · {m.classification_algorithm} (pass/fail) · trained {fullDate(m.trained_at)}
                  </p>
                  <div className="mt-2 flex gap-2">
                    <Tag>{m.dataset_version}</Tag>
                    {m.is_synthetic_data && <Tag tone="ice">synthetic data</Tag>}
                  </div>
                </div>
                {m.is_active ? (
                  <Tag tone="signal">Active</Tag>
                ) : (
                  <Button size="sm" variant="secondary" loading={activate.isPending} onClick={() => activate.mutate(m.id)}>
                    Activate
                  </Button>
                )}
              </div>
              <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  ["MAE", num(m.metrics.regression?.mae, 2), "marks"],
                  ["RMSE", num(m.metrics.regression?.rmse, 2), "marks"],
                  ["R²", num(m.metrics.regression?.r2, 3), ""],
                  ["ROC-AUC", num(m.metrics.classification?.roc_auc, 3), ""],
                  ["Fail recall", num(m.metrics.classification?.fail_recall, 3), ""],
                  ["Range coverage", m.metrics.interval ? `${(m.metrics.interval.test_coverage * 100).toFixed(1)}%` : "—", ""],
                ].map(([label, value, unit]) => (
                  <div key={label}>
                    <dt className="eyebrow text-[9.5px]">{label}</dt>
                    <dd className="numeric mt-1 text-lg text-ink">
                      {value} <span className="text-[11px] text-faint">{unit}</span>
                    </dd>
                  </div>
                ))}
              </dl>
            </Card>
          ))}
          <p className="text-center text-[13px] text-muted">
            Full evaluation details are published on the <Link to="/model" className="text-signal-line hover:underline">model card</Link>.
          </p>
        </div>
      )}
    </div>
  );
}
