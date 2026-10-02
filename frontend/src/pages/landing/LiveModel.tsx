import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Cpu, Loader2 } from "lucide-react";
import { useState } from "react";
import { ScoreGauge } from "@/charts/ScoreGauge";
import { RiskPill } from "@/components/ui/Badge";
import { Segmented, Slider } from "@/components/ui/Controls";
import { ErrorState } from "@/components/ui/States";
import { useDebounced } from "@/hooks/useDebounced";
import { mlApi } from "@/services/endpoints";
import { cn } from "@/utils/cn";
import { prob } from "@/utils/format";

interface Inputs {
  internal_pct: number;
  attendance_pct: number;
  assignment_completion_pct: number;
  study_hours_per_week: number;
  previous_sem_pct: number;
  subject_category: "theory" | "programming" | "mathematical";
}

const PRESETS: { key: string; label: string; inputs: Inputs }[] = [
  { key: "struggling", label: "Slipping", inputs: { internal_pct: 48, attendance_pct: 66, assignment_completion_pct: 50, study_hours_per_week: 1.5, previous_sem_pct: 62, subject_category: "theory" } },
  { key: "steady", label: "Steady", inputs: { internal_pct: 64, attendance_pct: 82, assignment_completion_pct: 80, study_hours_per_week: 3, previous_sem_pct: 66, subject_category: "theory" } },
  { key: "strong", label: "Strong", inputs: { internal_pct: 84, attendance_pct: 93, assignment_completion_pct: 100, study_hours_per_week: 5, previous_sem_pct: 78, subject_category: "theory" } },
];

export function LiveModel() {
  const [inputs, setInputs] = useState<Inputs>(PRESETS[1].inputs);
  const [preset, setPreset] = useState("steady");
  const debounced = useDebounced(inputs, 280);
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["demo-predict", debounced],
    queryFn: ({ signal }) => mlApi.demoPredict({ ...debounced }, signal),
    placeholderData: (previous) => previous,
    staleTime: 60_000,
  });

  const set = (key: keyof Inputs) => (value: number) => {
    setPreset("custom");
    setInputs((current) => ({ ...current, [key]: value }));
  };
  const factors = (data?.factors ?? []).filter((f) => f.feature !== "missing_inputs").slice(0, 5);
  const maxAbs = Math.max(1, ...factors.map((f) => Math.abs(f.contribution)));

  return (
    <div className="card bracketed grid overflow-hidden lg:grid-cols-[1fr_1.05fr]">
      <div className="border-b border-line p-6 sm:p-8 lg:border-b-0 lg:border-r">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <p className="eyebrow">Hypothetical inputs</p>
          <Segmented
            label="Example profiles"
            size="sm"
            value={preset}
            onChange={(key) => {
              const found = PRESETS.find((p) => p.key === key);
              if (found) {
                setPreset(key);
                setInputs(found.inputs);
              }
            }}
            options={[...PRESETS.map((p) => ({ value: p.key, label: p.label })), ...(preset === "custom" ? [{ value: "custom", label: "Custom" }] : [])]}
          />
        </div>
        <div className="space-y-6">
          <Slider label="Internal marks" value={inputs.internal_pct} min={0} max={100} onChange={set("internal_pct")} format={(v) => `${v}%`} />
          <Slider label="Attendance" value={inputs.attendance_pct} min={30} max={100} onChange={set("attendance_pct")} format={(v) => `${v}%`} marker={{ value: 75, label: "75%" }} />
          <Slider label="Assignments completed" value={inputs.assignment_completion_pct} min={0} max={100} step={5} onChange={set("assignment_completion_pct")} format={(v) => `${v}%`} />
          <Slider label="Self-study for this subject" value={inputs.study_hours_per_week} min={0} max={12} step={0.5} onChange={set("study_hours_per_week")} format={(v) => `${v} h/week`} />
          <Slider label="Previous semester" value={inputs.previous_sem_pct} min={35} max={95} onChange={set("previous_sem_pct")} format={(v) => `${v}%`} />
          <div className="flex items-center justify-between gap-3">
            <span className="text-[13px] font-medium text-ink">Subject type</span>
            <Segmented
              label="Subject type"
              size="sm"
              value={inputs.subject_category}
              onChange={(value) => {
                setPreset("custom");
                setInputs((c) => ({ ...c, subject_category: value }));
              }}
              options={[
                { value: "theory", label: "Theory" },
                { value: "programming", label: "Programming" },
                { value: "mathematical", label: "Maths" },
              ]}
            />
          </div>
        </div>
      </div>

      <div className="relative p-6 sm:p-8">
        <div className="mb-2 flex items-center justify-between">
          <p className="eyebrow flex items-center gap-2">
            <Cpu className="size-3.5 text-signal-line" /> Live model output
          </p>
          <span className={cn("flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-faint transition-opacity", isFetching ? "opacity-100" : "opacity-0")}>
            <Loader2 className="size-3 animate-spin" /> running
          </span>
        </div>
        {error && !data ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : data ? (
          <div className="grid gap-6 sm:grid-cols-[minmax(0,240px)_1fr] sm:items-center lg:grid-cols-1 xl:grid-cols-[minmax(0,250px)_1fr]">
            <div>
              <ScoreGauge score={data.predicted_score} low={data.interval_low} high={data.interval_high} risk={data.risk_level} size={250} compact />
              <div className="mt-2 flex items-center justify-center gap-3">
                <RiskPill level={data.risk_level} />
                <span className="numeric text-[13px] text-muted">
                  pass <span className="text-ink">{prob(data.pass_probability)}</span>
                </span>
              </div>
            </div>
            <div>
              <p className="mb-3 text-[13px] font-medium text-ink">What's driving it</p>
              <ul className="space-y-2.5">
                {factors.map((f) => (
                  <li key={f.feature}>
                    <div className="mb-1 flex items-baseline justify-between gap-2 text-[12px]">
                      <span className="text-muted">{f.label}</span>
                      <span className={cn("numeric", f.contribution >= 0 ? "text-signal-line" : "text-ember")}>
                        {f.contribution >= 0 ? "+" : "−"}
                        {Math.abs(f.contribution).toFixed(1)}
                      </span>
                    </div>
                    <div className="relative h-1.5 rounded-full bg-surface-3">
                      <span className="absolute inset-y-0 left-1/2 w-px bg-line-strong" />
                      <motion.span
                        className={cn("absolute inset-y-0 rounded-full", f.contribution >= 0 ? "bg-signal-line" : "bg-ember")}
                        initial={false}
                        animate={{
                          left: f.contribution >= 0 ? "50%" : `${50 - (Math.abs(f.contribution) / maxAbs) * 50}%`,
                          width: `${(Math.abs(f.contribution) / maxAbs) * 50}%`,
                        }}
                        transition={{ type: "spring", stiffness: 220, damping: 28 }}
                      />
                    </div>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-[11px] leading-relaxed text-faint">
                Real model ({data.model_version}) via <span className="font-mono">POST /ml/demo-predict</span>. Contributions are exact SHAP values in marks,
                relative to a typical student (baseline {data.base_value?.toFixed(1)}). Nothing you enter here is stored.
              </p>
            </div>
          </div>
        ) : (
          <div className="grid h-72 place-items-center">
            <Loader2 className="size-6 animate-spin text-faint" />
          </div>
        )}
      </div>
    </div>
  );
}
