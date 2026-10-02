import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { Logo } from "@/components/brand/Logo";
import { Reveal } from "@/components/Reveal";
import { ButtonLink } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, PageSkeleton } from "@/components/ui/States";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { useAuth, homePathFor } from "@/context/AuthContext";
import { useChartColors } from "@/hooks/useChartColors";
import { mlApi } from "@/services/endpoints";
import type { CvRow, ModelCard } from "@/services/types";
import { cn } from "@/utils/cn";
import { fullDate, num } from "@/utils/format";

const LABELS: Record<string, string> = {
  internal_pct: "Internal marks",
  internal_trend: "Internal trend",
  attendance_pct: "Attendance",
  assignment_completion_pct: "Assignments",
  study_hours_per_week: "Study hours",
  previous_sem_pct: "Previous semester",
  prerequisite_pct: "Prerequisite",
  lab_pct: "Practical / lab",
  subject_category: "Subject type",
};

function Metric({ label, value, help }: { label: string; value: ReactNode; help: string }) {
  return (
    <div className="card p-5">
      <p className="eyebrow">{label}</p>
      <p className="numeric mt-2 text-[32px] font-medium leading-none tracking-tight text-ink">{value}</p>
      <p className="mt-2 text-[12.5px] leading-relaxed text-muted">{help}</p>
    </div>
  );
}

function CvTable({ rows, selected, columns }: { rows: CvRow[]; selected: string; columns: { key: string; label: string; digits: number; lowerBetter: boolean }[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-left text-[13px]">
        <thead>
          <tr className="border-b border-line-strong text-faint">
            <th className="py-2 pr-4 font-mono text-[10px] font-normal uppercase tracking-widest">Model</th>
            {columns.map((c) => (
              <th key={c.key} className="py-2 pr-4 font-mono text-[10px] font-normal uppercase tracking-widest">
                {c.label} {c.lowerBetter ? "↓" : "↑"}
              </th>
            ))}
            <th className="py-2 font-mono text-[10px] font-normal uppercase tracking-widest">Fit (s)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name} className={cn("border-b border-line last:border-0", r.name === selected && "bg-signal-soft")}>
              <td className="py-2.5 pr-4 font-mono text-[12px] text-ink">
                {r.name}
                {r.name === selected && <span className="ml-2 text-signal-line">selected</span>}
                {r.baseline && <span className="ml-2 text-faint">baseline</span>}
              </td>
              {columns.map((c) => (
                <td key={c.key} className="numeric py-2.5 pr-4 text-ink">
                  {num(r[c.key] as number, c.digits)}
                </td>
              ))}
              <td className="numeric py-2.5 text-faint">{num(r.seconds as number, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Calibration({ card }: { card: ModelCard }) {
  const c = useChartColors();
  const data = card.classification.calibration_bins.map((b) => ({ x: b.mean_predicted, y: b.observed_pass_rate, n: b.count }));
  return (
    <div className="h-64">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid stroke={c.line} />
          <XAxis type="number" dataKey="x" domain={[0, 1]} tick={{ fill: c.faint, fontSize: 11 }} name="Predicted" />
          <YAxis type="number" dataKey="y" domain={[0, 1]} tick={{ fill: c.faint, fontSize: 11 }} name="Observed" />
          <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke={c.faint} strokeDasharray="4 4" />
          <Scatter data={data} fill={c.signalLine} line={{ stroke: c.signalLine }} />
          <Tooltip
            content={({ active, payload }) =>
              active && payload?.length ? (
                <div className="rounded-xl border border-line-strong bg-surface px-3 py-2 text-[12px]">
                  <p className="numeric">predicted {num(payload[0].payload.x, 2)} · observed {num(payload[0].payload.y, 2)}</p>
                  <p className="text-faint">{payload[0].payload.n} test rows</p>
                </div>
              ) : null
            }
          />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}

function PartialDependence({ card }: { card: ModelCard }) {
  const c = useChartColors();
  const units: Record<string, string> = { attendance_pct: "%", study_hours_per_week: " h", assignment_completion_pct: "%", internal_pct: "%" };
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {Object.entries(card.explainability.partial_dependence).map(([feature, curve]) => (
        <div key={feature} className="rounded-2xl border border-line p-3">
          <p className="mb-1 text-[13px] font-medium text-ink">{LABELS[feature]}</p>
          <div className="h-40">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={curve} margin={{ top: 6, right: 8, left: -24, bottom: 0 }}>
                <CartesianGrid stroke={c.line} vertical={false} />
                <XAxis dataKey="value" tick={{ fill: c.faint, fontSize: 10 }} tickFormatter={(v: number) => `${v}${units[feature] ?? ""}`} />
                <YAxis domain={["auto", "auto"]} tick={{ fill: c.faint, fontSize: 10 }} />
                {feature === "attendance_pct" && <ReferenceLine x={75} stroke={c.amber} strokeDasharray="3 3" />}
                <Line type="monotone" dataKey="predicted" stroke={c.signalLine} strokeWidth={2} dot={false} />
                <Tooltip content={({ active, payload }) => (active && payload?.length ? <div className="rounded-lg border border-line-strong bg-surface px-2 py-1 text-[11px]"><span className="numeric">{payload[0].payload.value}{units[feature]} → {num(payload[0].payload.predicted, 1)}</span></div> : null)} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      ))}
    </div>
  );
}

export default function ModelCardPage() {
  const { user } = useAuth();
  const { data: card, isLoading, error, refetch } = useQuery({ queryKey: ["model-card"], queryFn: mlApi.modelCard, staleTime: Infinity });
  const shell = (children: ReactNode) => (
    <div className="relative min-h-dvh">
      <div className="graph-paper graph-fade pointer-events-none fixed inset-0" aria-hidden />
      <header className="sticky top-0 z-30 border-b border-line bg-bg/75 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link to="/" aria-label="Kairos home"><Logo /></Link>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <ButtonLink to={user ? homePathFor(user) : "/"} size="sm" variant="secondary" icon={<ArrowLeft className="size-3.5" />}>
              {user ? "Back to app" : "Home"}
            </ButtonLink>
          </div>
        </div>
      </header>
      <main className="relative mx-auto max-w-6xl px-4 py-10 sm:px-6">{children}</main>
    </div>
  );
  if (isLoading) return shell(<PageSkeleton />);
  if (error || !card) return shell(<ErrorState error={error} onRetry={() => refetch()} />);

  const r = card.regression.test;
  const rb = card.regression.test_baseline_mean;
  const k = card.classification.test;
  const cm = k.confusion_matrix;
  const maxImp = Math.max(...card.explainability.global_importance.map((g) => g.mean_abs_contribution));

  return shell(
    <>
      <Reveal>
        <p className="eyebrow mb-3">Model card · {card.version} · trained {fullDate(card.trained_at)}</p>
        <h1 className="display text-[48px] leading-[1.02] text-ink sm:text-[64px]">
          How the prediction <em>works</em> — and how well.
        </h1>
        <p className="mt-4 max-w-3xl text-[16px] leading-relaxed text-muted">
          Two models work together: a <strong className="text-ink">{card.regression.selected.replaceAll("_", " ")}</strong> regressor estimates your end-semester marks
          for each subject, and a calibrated <strong className="text-ink">{card.classification.selected.replaceAll("_", " ")}</strong> classifier estimates the probability
          of passing (≥ {card.pass_mark}). Each was chosen by cross-validation over several candidates, then judged once on students it had never seen.
        </p>
      </Reveal>

      {card.dataset.synthetic && (
        <div className="mt-8 flex gap-3 rounded-2xl border border-amber/35 bg-amber-soft p-4 text-[14px] leading-relaxed text-ink">
          <AlertTriangle className="mt-0.5 size-5 shrink-0 text-amber" />
          <p>
            <strong>Synthetic training data.</strong> This version is trained on a reproducible synthetic dataset ({card.dataset.rows_clean.toLocaleString()} student-subject
            records, {card.dataset.students.toLocaleString()} simulated students) built for development. The metrics below show how well the pipeline learns
            relationships encoded in that data — <em>not</em> its accuracy for real students. Institutions retrain on their own records before relying on it.
          </p>
        </div>
      )}

      <section className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="Mean abs. error" value={`${r.mae.toFixed(1)}`} help={`Average miss in marks on unseen students (always predicting the average misses by ${rb.mae.toFixed(1)}).`} />
        <Metric label="Within ±10 marks" value={`${(r.within_10_marks * 100).toFixed(0)}%`} help={`Share of predictions within 10 marks of the actual score. R² = ${r.r2.toFixed(2)}.`} />
        <Metric label="Likely-range coverage" value={`${(card.interval.test_coverage * 100).toFixed(1)}%`} help={`Split-conformal band of ±${card.interval.halfwidth.toFixed(1)} marks, targeting ${(card.interval.target_coverage * 100).toFixed(0)}%.`} />
        <Metric label="Fail detection" value={`${(k.fail_recall * 100).toFixed(0)}%`} help={`Of students who failed, share flagged in advance (precision ${(k.fail_precision * 100).toFixed(0)}%, ROC-AUC ${k.roc_auc.toFixed(3)}).`} />
      </section>

      <section className="mt-10">
        <Card>
          <CardHeader eyebrow="Pipeline" title="From raw records to an explained prediction" />
          <ol className="flex flex-wrap items-center gap-2 text-[12px]">
            {["Collect", "Clean", "Validate", "Features", "Grouped split", "Model selection (CV)", "Tune", "Calibrate", "Conformal interval", "Test", "Explain (SHAP)", "Serve"].map((step, i, all) => (
              <li key={step} className="flex items-center gap-2">
                <span className="rounded-full border border-line-strong bg-surface-2 px-3 py-1.5 font-mono uppercase tracking-wider text-ink">{step}</span>
                {i < all.length - 1 && <span className="text-faint">→</span>}
              </li>
            ))}
          </ol>
          <p className="mt-4 text-[13px] leading-relaxed text-muted">
            {card.dataset.split_strategy}: train {card.dataset.split.train.toLocaleString()} · validation {card.dataset.split.validation.toLocaleString()} · test{" "}
            {card.dataset.split.test.toLocaleString()} rows. Grouping by student prevents leakage: a student's other subjects never appear in both training and
            evaluation. The final exam score is the target and is never an input.
          </p>
        </Card>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader eyebrow="Model selection · expected marks" title="5-fold grouped cross-validation" />
          <CvTable rows={card.regression.cv_results} selected={card.regression.selected} columns={[{ key: "rmse", label: "RMSE", digits: 2, lowerBetter: true }, { key: "mae", label: "MAE", digits: 2, lowerBetter: true }, { key: "r2", label: "R²", digits: 3, lowerBetter: false }]} />
        </Card>
        <Card>
          <CardHeader eyebrow="Model selection · pass / fail" title="Selected by log loss (a proper scoring rule)" />
          <CvTable rows={card.classification.cv_results} selected={card.classification.selected} columns={[{ key: "log_loss", label: "Log loss", digits: 4, lowerBetter: true }, { key: "roc_auc", label: "ROC-AUC", digits: 3, lowerBetter: false }, { key: "brier", label: "Brier", digits: 4, lowerBetter: true }]} />
        </Card>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader eyebrow="Explainability" title="Which inputs matter most (mean |SHAP| in marks)" description={`${card.explainability.method}. Additivity verified to ${card.explainability.additivity_max_error.toExponential(1)}.`} />
          <ul className="space-y-2.5">
            {card.explainability.global_importance.map((g) => (
              <li key={g.feature} className="grid grid-cols-[130px_1fr_48px] items-center gap-3 text-[13px]">
                <span className="text-ink">{LABELS[g.feature] ?? g.feature}</span>
                <span className="h-2.5 rounded-full bg-surface-3">
                  <span className="block h-full rounded-full bg-signal-line" style={{ width: `${(g.mean_abs_contribution / maxImp) * 100}%` }} />
                </span>
                <span className="numeric text-right text-muted">{g.mean_abs_contribution.toFixed(2)}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader eyebrow="Confusion matrix · test" title={`Threshold P(pass) < ${k.threshold_pass_probability.toFixed(2)}`} />
          <div className="grid grid-cols-[auto_1fr_1fr] gap-1.5 text-center text-[12px]">
            <span />
            <span className="eyebrow text-[9px]">Actual fail</span>
            <span className="eyebrow text-[9px]">Actual pass</span>
            <span className="eyebrow self-center text-[9px]">Flagged</span>
            <span className="rounded-xl bg-signal-soft py-4 numeric text-xl text-ink">{cm.predicted_fail[0]}</span>
            <span className="rounded-xl bg-amber-soft py-4 numeric text-xl text-ink">{cm.predicted_fail[1]}</span>
            <span className="eyebrow self-center text-[9px]">Not flagged</span>
            <span className="rounded-xl bg-ember-soft py-4 numeric text-xl text-ink">{cm.predicted_pass[0]}</span>
            <span className="rounded-xl bg-surface-2 py-4 numeric text-xl text-ink">{cm.predicted_pass[1]}</span>
          </div>
          <p className="mt-3 text-[12px] leading-relaxed text-muted">Accuracy {(k.accuracy * 100).toFixed(1)}% · balanced {(k.balanced_accuracy * 100).toFixed(1)}% · Brier {k.brier.toFixed(4)}</p>
        </Card>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[1fr_1.4fr]">
        <Card>
          <CardHeader eyebrow="Calibration · test" title="When we say 70%, is it 70%?" description={`Probabilities calibrated with ${card.classification.calibration_method} scaling. Points near the diagonal mean honest probabilities.`} />
          <Calibration card={card} />
        </Card>
        <Card>
          <CardHeader eyebrow="Learned effects" title="How the predicted score responds, on average" description="Partial dependence: vary one input across real students' data, holding the rest as they are. Note the attendance effect below 75%." />
          <PartialDependence card={card} />
        </Card>
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader eyebrow="Inputs" title="Feature contract" />
          <ul className="divide-y divide-line">
            {card.features.map((f) => (
              <li key={f.name} className="py-2.5">
                <p className="flex items-center gap-2 text-[14px] text-ink">
                  {f.label}
                  {f.actionable && <span className="rounded-full bg-signal-soft px-2 py-0.5 text-[10px] text-signal-line">actionable</span>}
                </p>
                <p className="text-[12.5px] text-muted">{f.description}</p>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader eyebrow="Data quality & limitations" title="What to keep in mind" />
          <p className="mb-3 text-[13px] text-muted">
            Cleaning: {String(card.data_quality.cleaning.duplicates_removed)} duplicates removed, {String(card.data_quality.cleaning.missing_target_rows_dropped)} rows without a
            target dropped, impossible values set to missing and imputed. Dataset fingerprint <span className="font-mono text-[11px]">{card.dataset.sha256.slice(0, 16)}…</span>
          </p>
          <ul className="space-y-2">
            {card.limitations.map((l) => (
              <li key={l} className="flex gap-2 text-[13.5px] leading-relaxed text-ink">
                <span className="text-amber">●</span> {l}
              </li>
            ))}
          </ul>
        </Card>
      </section>
    </>,
  );
}
