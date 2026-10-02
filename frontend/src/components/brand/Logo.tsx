import { cn } from "@/utils/cn";

/** Brand mark: an instrument arc with the signal needle (prediction) partway round. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={cn("size-8", className)} aria-hidden>
      <rect width="64" height="64" rx="16" className="fill-ink" />
      <path d="M14 46 A20 20 0 1 1 50 46" fill="none" stroke="currentColor" className="text-bg/25" strokeWidth="5" strokeLinecap="round" />
      <path d="M14 46 A20 20 0 0 1 44 15" fill="none" stroke="var(--k-signal)" strokeWidth="5" strokeLinecap="round" />
      <circle cx="44" cy="15" r="4.5" fill="var(--k-signal)" />
    </svg>
  );
}

export function Logo({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="display text-[22px] leading-none text-ink">Kairos</span>
          <span className="mt-0.5 font-mono text-[8.5px] uppercase tracking-[0.22em] text-faint">Exam intelligence</span>
        </span>
      )}
    </span>
  );
}
