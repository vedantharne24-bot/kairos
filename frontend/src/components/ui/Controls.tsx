import { motion } from "framer-motion";
import { useId, type ReactNode } from "react";
import { cn } from "@/utils/cn";

/** Range slider with a filled track and mono value readout. */
export function Slider({
  label,
  value,
  min,
  max,
  step = 1,
  onChange,
  format = (v) => String(v),
  hint,
  marker,
}: {
  label: ReactNode;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
  format?: (value: number) => string;
  hint?: ReactNode;
  marker?: { value: number; label: string };
}) {
  const id = useId();
  const fill = ((value - min) / (max - min)) * 100;
  const markerPos = marker ? ((marker.value - min) / (max - min)) * 100 : null;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-[13px] font-medium text-ink">
          {label}
        </label>
        <output htmlFor={id} className="numeric text-[13px] text-ink">
          {format(value)}
        </output>
      </div>
      <div className="relative h-6">
        <div className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-surface-3">
          <div className="h-full rounded-full bg-signal-line" style={{ width: `${fill}%` }} />
        </div>
        {markerPos !== null && (
          <div className="pointer-events-none absolute top-0 h-6" style={{ left: `${markerPos}%` }}>
            <div className="mx-auto h-full w-px bg-ink/40" />
            <span className="absolute top-6 -translate-x-1/2 whitespace-nowrap font-mono text-[9px] uppercase tracking-widest text-faint">
              {marker?.label}
            </span>
          </div>
        )}
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="k-range absolute inset-0 w-full cursor-pointer appearance-none bg-transparent"
        />
      </div>
      {hint && <p className={cn("text-[12px] text-faint", marker && "pt-2")}>{hint}</p>}
      {marker && !hint && <span className="h-2" aria-hidden />}
      <style>{`
        .k-range::-webkit-slider-thumb{-webkit-appearance:none;width:20px;height:20px;border-radius:999px;background:var(--k-surface);border:2px solid var(--k-signal-line);box-shadow:0 2px 8px rgba(0,0,0,.25);transition:transform .15s}
        .k-range::-webkit-slider-thumb:hover{transform:scale(1.12)}
        .k-range::-moz-range-thumb{width:18px;height:18px;border-radius:999px;background:var(--k-surface);border:2px solid var(--k-signal-line)}
        .k-range:focus-visible{outline:none}
        .k-range:focus-visible::-webkit-slider-thumb{box-shadow:0 0 0 5px var(--k-signal-soft)}
      `}</style>
    </div>
  );
}

export function Switch({
  checked,
  onChange,
  label,
  description,
  disabled,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  description?: ReactNode;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <label htmlFor={id} className="text-sm font-medium text-ink">
          {label}
        </label>
        {description && <p className="mt-0.5 text-[13px] leading-snug text-muted">{description}</p>}
      </div>
      <button
        id={id}
        role="switch"
        type="button"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={cn(
          "relative mt-0.5 h-6 w-11 shrink-0 rounded-full border transition-colors",
          checked ? "border-signal-line bg-signal" : "border-line-strong bg-surface-3",
        )}
      >
        <motion.span
          layout
          transition={{ type: "spring", stiffness: 600, damping: 34 }}
          className={cn("absolute top-0.5 size-[18px] rounded-full shadow", checked ? "right-0.5 bg-signal-ink" : "left-0.5 bg-surface")}
        />
      </button>
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
  size = "md",
}: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (value: T) => void;
  label: string;
  size?: "sm" | "md";
}) {
  const id = useId();
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-full border border-line bg-surface-2 p-1">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(option.value)}
            className={cn(
              "relative whitespace-nowrap rounded-full font-medium transition-colors",
              size === "sm" ? "px-3 py-1 text-[12px]" : "px-4 py-1.5 text-[13px]",
              active ? "text-signal-ink" : "text-muted hover:text-ink",
            )}
          >
            {active && (
              <motion.span
                layoutId={`seg-${id}`}
                className="absolute inset-0 rounded-full bg-signal"
                transition={{ type: "spring", stiffness: 500, damping: 36 }}
              />
            )}
            <span className="relative">{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/** Multi- or single-select chip group (e.g. study days, topic confidence). */
export function ChipGroup<T extends string | number>({
  options,
  selected,
  onToggle,
  label,
}: {
  options: { value: T; label: ReactNode; tone?: "ember" | "amber" | "signal" }[];
  selected: T[];
  onToggle: (value: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map((option) => {
        const active = selected.includes(option.value);
        return (
          <button
            key={String(option.value)}
            type="button"
            aria-pressed={active}
            onClick={() => onToggle(option.value)}
            className={cn(
              "rounded-full border px-3 py-1.5 text-[13px] transition-all",
              active
                ? option.tone === "ember"
                  ? "border-ember/40 bg-ember-soft text-ember"
                  : option.tone === "amber"
                    ? "border-amber/40 bg-amber-soft text-amber"
                    : "border-signal-line/40 bg-signal-soft font-medium text-signal-line"
                : "border-line-strong text-muted hover:border-ink/30 hover:text-ink",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
