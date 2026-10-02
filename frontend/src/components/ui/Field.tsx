import { HelpCircle } from "lucide-react";
import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { cn } from "@/utils/cn";

interface FieldShellProps {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  tooltip?: string;
  children: (id: string, describedBy: string | undefined) => ReactNode;
  className?: string;
  trailing?: ReactNode;
}

export function FieldShell({ label, hint, error, tooltip, children, className, trailing }: FieldShellProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="flex items-center gap-1.5 text-[13px] font-medium text-ink">
          {label}
          {tooltip && (
            <span className="group relative inline-flex" tabIndex={0} aria-label={tooltip}>
              <HelpCircle className="size-3.5 text-faint group-hover:text-muted" aria-hidden />
              <span
                role="tooltip"
                className="pointer-events-none absolute bottom-full left-1/2 z-30 mb-2 w-60 -translate-x-1/2 rounded-xl border border-line-strong bg-surface p-2.5 text-[12px] font-normal leading-snug text-muted opacity-0 shadow-[var(--shadow-lift)] transition-opacity group-hover:opacity-100 group-focus:opacity-100"
              >
                {tooltip}
              </span>
            </span>
          )}
        </label>
        {trailing}
      </div>
      {children(id, describedBy)}
      {hint && !error && (
        <p id={hintId} className="text-[12px] text-faint">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-[12px] font-medium text-ember">
          {error}
        </p>
      )}
    </div>
  );
}

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "children"> {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  tooltip?: string;
  suffix?: ReactNode;
  containerClassName?: string;
  trailing?: ReactNode;
}

export function TextField({ label, hint, error, tooltip, suffix, containerClassName, trailing, className, ...props }: TextFieldProps) {
  return (
    <FieldShell label={label} hint={hint} error={error} tooltip={tooltip} className={containerClassName} trailing={trailing}>
      {(id, describedBy) => (
        <div className="relative">
          <input
            id={id}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={cn("field", suffix ? "pr-14" : "", props.type === "number" && "numeric", className)}
            {...props}
          />
          {suffix && (
            <span className="pointer-events-none absolute inset-y-0 right-3.5 flex items-center font-mono text-[12px] text-faint">
              {suffix}
            </span>
          )}
        </div>
      )}
    </FieldShell>
  );
}

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  options: { value: string | number; label: string }[];
  placeholder?: string;
}

export function SelectField({ label, hint, error, options, placeholder, className, ...props }: SelectFieldProps) {
  return (
    <FieldShell label={label} hint={hint} error={error}>
      {(id, describedBy) => (
        <select
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn("field appearance-none bg-[length:16px] bg-[right_12px_center] bg-no-repeat pr-10", className)}
          style={{
            backgroundImage:
              "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='2'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")",
          }}
          {...props}
        >
          {placeholder && (
            <option value="" disabled>
              {placeholder}
            </option>
          )}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </FieldShell>
  );
}
