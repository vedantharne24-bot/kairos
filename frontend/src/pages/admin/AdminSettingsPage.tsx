import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { TextField } from "@/components/ui/Field";
import { ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { adminApi } from "@/services/endpoints";

export default function AdminSettingsPage() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["admin", "settings"], queryFn: adminApi.settings });
  const overview = useQuery({ queryKey: ["admin", "overview"], queryFn: adminApi.overview });
  const [values, setValues] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  useEffect(() => {
    if (data) setValues(Object.fromEntries(data.map((s) => [s.key, String(s.value)])));
  }, [data]);
  const changed = useMemo(() => (data ?? []).filter((s) => values[s.key] !== undefined && Number(values[s.key]) !== s.value), [data, values]);
  const save = useMutation({
    mutationFn: () => adminApi.updateSettings(Object.fromEntries(changed.map((s) => [s.key, Number(values[s.key])]))),
    onSuccess: (next) => {
      queryClient.setQueryData(["admin", "settings"], next);
      setErrors({});
      toast.success("Thresholds updated", "New values apply to the next prediction and alert evaluation.");
    },
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Some values are invalid", err instanceof ApiError ? err.message : undefined);
    },
  });

  if (isLoading) return <PageSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  const groups = [...new Set(data.map((s) => s.group))];
  return (
    <div>
      <PageHeader
        eyebrow="Administration"
        title={
          <>
            Decision <em>thresholds</em>.
          </>
        }
        description="Risk levels, early-warning rules, recalculation sensitivity and report cadence. Nothing is buried in code — every threshold the engines use is here."
        actions={
          <Button icon={<Save className="size-4" />} disabled={!changed.length} loading={save.isPending} onClick={() => save.mutate()}>
            Save {changed.length ? `(${changed.length})` : ""}
          </Button>
        }
      />
      {overview.data && (
        <div className="mb-6 flex flex-wrap gap-6 rounded-2xl border border-line bg-surface px-5 py-4 text-[13px] text-muted">
          {Object.entries(overview.data.users_by_role).map(([role, count]) => (
            <span key={role}>
              <span className="numeric text-lg text-ink">{count}</span> {role}s
            </span>
          ))}
          <span>
            <span className="numeric text-lg text-ink">{overview.data.students_onboarded}</span> onboarded
          </span>
          <span>
            <span className="numeric text-lg text-ink">{overview.data.predictions}</span> predictions
          </span>
          <span className={overview.data.model_loaded ? "text-signal-line" : "text-ember"}>{overview.data.model_loaded ? "● model loaded" : "● model missing"}</span>
        </div>
      )}
      <div className="space-y-5">
        {groups.map((group) => (
          <Card key={group}>
            <CardHeader eyebrow="Group" title={group} />
            <div className="grid gap-x-6 gap-y-5 md:grid-cols-2">
              {data
                .filter((s) => s.group === group)
                .map((s) => (
                  <div key={s.key}>
                    <TextField
                      label={s.label}
                      type="number"
                      step={s.is_integer ? 1 : 0.01}
                      min={s.minimum}
                      max={s.maximum}
                      value={values[s.key] ?? ""}
                      error={errors[s.key]}
                      onChange={(e) => setValues((v) => ({ ...v, [s.key]: e.target.value }))}
                      hint={`${s.description} Range ${s.minimum}–${s.maximum}.`}
                      trailing={
                        Number(values[s.key]) !== s.default ? (
                          <button className="flex items-center gap-1 text-[11px] text-faint hover:text-ink" onClick={() => setValues((v) => ({ ...v, [s.key]: String(s.default) }))}>
                            <RotateCcw className="size-3" /> default {s.default}
                          </button>
                        ) : undefined
                      }
                    />
                  </div>
                ))}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
