import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/utils/cn";

interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: "div" | "section" | "article" | "aside";
  bracketed?: boolean;
  padded?: boolean;
}

export function Card({ as: Tag = "section", bracketed, padded = true, className, children, ...props }: CardProps) {
  return (
    <Tag className={cn("card", bracketed && "bracketed", padded && "p-5 sm:p-6", className)} {...props}>
      {children}
    </Tag>
  );
}

/** Section header used inside cards: mono index label + serif title + optional action. */
export function CardHeader({
  index,
  eyebrow,
  title,
  action,
  description,
  className,
}: {
  index?: string;
  eyebrow?: string;
  title: ReactNode;
  action?: ReactNode;
  description?: ReactNode;
  className?: string;
}) {
  return (
    <header className={cn("mb-4 flex items-start justify-between gap-4", className)}>
      <div className="min-w-0">
        {(index || eyebrow) && (
          <p className="eyebrow mb-1.5 flex items-center gap-2">
            {index && <span className="text-signal-line">{index}</span>}
            {index && eyebrow && <span className="h-px w-4 bg-line-strong" aria-hidden />}
            {eyebrow}
          </p>
        )}
        <h2 className="text-[17px] font-semibold tracking-tight text-ink">{title}</h2>
        {description && <p className="mt-1 text-[13px] leading-relaxed text-muted">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </header>
  );
}
