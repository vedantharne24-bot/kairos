import { AlertOctagon, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { ApiError } from "@/services/api";
import { cn } from "@/utils/cn";
import { Button } from "./Button";

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton", className)} aria-hidden />;
}

export function PageSkeleton() {
  return (
    <div className="space-y-5" role="status" aria-label="Loading">
      <Skeleton className="h-10 w-72" />
      <div className="grid gap-5 lg:grid-cols-3">
        <Skeleton className="h-80 lg:col-span-2" />
        <Skeleton className="h-80" />
      </div>
      <div className="grid gap-5 md:grid-cols-2">
        <Skeleton className="h-56" />
        <Skeleton className="h-56" />
      </div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("relative flex flex-col items-center justify-center overflow-hidden rounded-[var(--radius-card)] border border-dashed border-line-strong px-6 py-12 text-center", className)}>
      <div className="graph-paper graph-fade pointer-events-none absolute inset-0 opacity-70" aria-hidden />
      {icon && <div className="relative mb-4 grid size-12 place-items-center rounded-2xl border border-line bg-surface text-signal-line">{icon}</div>}
      <h3 className="display relative text-2xl text-ink">{title}</h3>
      {description && <p className="relative mt-2 max-w-md text-sm leading-relaxed text-muted">{description}</p>}
      {action && <div className="relative mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const message = error instanceof ApiError ? error.message : "Something went wrong while loading this view.";
  return (
    <div role="alert" className={cn("flex flex-col items-center rounded-[var(--radius-card)] border border-ember/25 bg-ember-soft/60 px-6 py-10 text-center", className)}>
      <AlertOctagon className="mb-3 size-7 text-ember" aria-hidden />
      <p className="font-medium text-ink">We couldn't load this</p>
      <p className="mt-1 max-w-md text-sm text-muted">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" className="mt-4" icon={<RefreshCw className="size-3.5" />} onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
