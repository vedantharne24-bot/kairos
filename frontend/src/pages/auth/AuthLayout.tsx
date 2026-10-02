import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { cn } from "@/utils/cn";

const JOURNEY = [
  { stage: "Awareness", thought: "Will this work?" },
  { stage: "Consideration", thought: "Can it help me?" },
  { stage: "Decision", thought: "Looks useful." },
  { stage: "Onboarding", thought: "Easy setup." },
  { stage: "Usage", thought: "I know where to improve." },
  { stage: "Loyalty", thought: "Everyone should use it." },
];

export function AuthLayout({ children, stage }: { children: ReactNode; stage: string }) {
  const active = JOURNEY.findIndex((j) => j.stage === stage);
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_minmax(0,560px)] xl:grid-cols-[1fr_640px]">
      <div className="relative flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <Link to="/" aria-label="Kairos home">
            <Logo />
          </Link>
          <ThemeToggle />
        </div>
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          className="mx-auto flex w-full max-w-[420px] flex-1 flex-col justify-center py-10"
        >
          {children}
        </motion.div>
        <p className="text-center text-[11px] text-faint">Predictions are AI-generated estimates, not guaranteed results.</p>
      </div>

      <aside className="relative hidden overflow-hidden border-l border-line bg-bg-elevated lg:block">
        <div className="graph-paper absolute inset-0" aria-hidden />
        <div className="absolute -right-40 -top-40 size-[520px] rounded-full bg-[radial-gradient(circle,var(--k-signal-soft),transparent_65%)]" aria-hidden />
        <div className="relative flex h-full flex-col justify-between p-12">
          <p className="eyebrow">Your journey with Kairos</p>
          <ol className="relative space-y-1">
            <span className="absolute bottom-5 left-[15px] top-5 w-px bg-line-strong" aria-hidden />
            {JOURNEY.map((j, i) => {
              const done = i < active;
              const current = i === active;
              return (
                <motion.li
                  key={j.stage}
                  initial={{ opacity: 0, x: 12 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.1 + i * 0.06 }}
                  className="relative flex items-center gap-4 py-2.5"
                >
                  <span
                    className={cn(
                      "relative z-10 grid size-[31px] place-items-center rounded-full border font-mono text-[11px]",
                      current && "border-signal-line bg-signal text-signal-ink",
                      done && "border-signal-line/50 bg-surface text-signal-line",
                      !current && !done && "border-line-strong bg-surface text-faint",
                    )}
                  >
                    {current && <span className="absolute inset-0 animate-[pulse-ring_1.8s_ease-out_infinite] rounded-full border border-signal-line" />}
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  <span>
                    <span className={cn("block text-[15px]", current ? "font-semibold text-ink" : "text-muted")}>{j.stage}</span>
                    <span className={cn("display block text-[19px] italic", current ? "text-ink" : "text-faint")}>“{j.thought}”</span>
                  </span>
                </motion.li>
              );
            })}
          </ol>
          <p className="max-w-sm text-[13px] leading-relaxed text-muted">
            Built around Priya — a third-year engineering student who wants to know whether her preparation is enough, while there's still time to act.
          </p>
        </div>
      </aside>
    </div>
  );
}
