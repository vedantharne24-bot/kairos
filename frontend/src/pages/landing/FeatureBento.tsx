import { motion } from "framer-motion";
import { BellRing, CalendarCheck, FileBarChart2, Gauge, ListOrdered, ScanSearch, Users } from "lucide-react";
import type { ReactNode } from "react";
import { Reveal } from "@/components/Reveal";
import { cn } from "@/utils/cn";

function Tile({ icon, title, body, children, className, delay = 0 }: { icon: ReactNode; title: string; body: string; children?: ReactNode; className?: string; delay?: number }) {
  return (
    <Reveal delay={delay} className={cn("card group relative flex flex-col overflow-hidden p-6", className)}>
      <div className="mb-4 flex items-center gap-3">
        <span className="grid size-9 place-items-center rounded-xl border border-line bg-surface-2 text-signal-line transition-colors group-hover:bg-signal group-hover:text-signal-ink">{icon}</span>
        <h3 className="text-[16px] font-semibold tracking-tight text-ink">{title}</h3>
      </div>
      <p className="text-[14px] leading-relaxed text-muted">{body}</p>
      {children && <div className="mt-6 flex-1">{children}</div>}
    </Reveal>
  );
}

/* Abstract illustrations: shapes only, no data — the real numbers live in the product. */
function MiniWaterfall() {
  const bars = [
    { l: 0, w: 46, c: "bg-faint/40" },
    { l: 46, w: 14, c: "bg-signal-line" },
    { l: 54, w: 6, c: "bg-ember", neg: true },
    { l: 54, w: 9, c: "bg-signal-line" },
    { l: 58, w: 5, c: "bg-ember", neg: true },
    { l: 0, w: 58, c: "bg-ink" },
  ];
  return (
    <div className="space-y-2" aria-hidden>
      {bars.map((b, i) => (
        <div key={i} className="relative h-2.5 rounded-full bg-surface-3/60">
          <motion.span
            className={cn("absolute inset-y-0 rounded-full", b.c)}
            style={{ left: `${b.l}%` }}
            initial={{ width: 0 }}
            whileInView={{ width: `${b.w}%` }}
            viewport={{ once: true }}
            transition={{ delay: 0.1 * i, duration: 0.7 }}
          />
        </div>
      ))}
    </div>
  );
}

function MiniPlan() {
  const days = ["Mon", "Tue", "Wed", "Thu", "Fri"];
  return (
    <div className="grid grid-cols-5 gap-1.5" aria-hidden>
      {days.map((d, i) => (
        <div key={d} className="space-y-1.5">
          <p className="text-center font-mono text-[9px] uppercase tracking-widest text-faint">{d}</p>
          {Array.from({ length: (i % 3) + 1 }).map((_, j) => (
            <div key={j} className={cn("h-7 rounded-lg border", (i + j) % 3 === 0 ? "border-ember/30 bg-ember-soft" : (i + j) % 3 === 1 ? "border-signal-line/30 bg-signal-soft" : "border-line bg-surface-2")} />
          ))}
        </div>
      ))}
    </div>
  );
}

function MiniAlerts() {
  return (
    <div className="space-y-2" aria-hidden>
      {["bg-ember", "bg-amber", "bg-ice"].map((c, i) => (
        <motion.div
          key={c}
          initial={{ opacity: 0, x: 12 }}
          whileInView={{ opacity: 1, x: 0 }}
          viewport={{ once: true }}
          transition={{ delay: 0.15 * i }}
          className="flex items-center gap-2.5 rounded-xl border border-line bg-surface-2 px-3 py-2"
        >
          <span className={cn("size-2 rounded-full", c)} />
          <span className="h-1.5 flex-1 rounded-full bg-surface-3" />
          <span className="h-1.5 w-8 rounded-full bg-surface-3" />
        </motion.div>
      ))}
    </div>
  );
}

function MiniPriority() {
  return (
    <div className="flex h-24 items-end gap-2" aria-hidden>
      {[82, 58, 44, 36, 28, 20].map((h, i) => (
        <motion.span
          key={i}
          className={cn("flex-1 rounded-t-lg", i === 0 ? "bg-ember" : i < 2 ? "bg-amber" : "bg-signal-line/70")}
          initial={{ height: 0 }}
          whileInView={{ height: `${h}%` }}
          viewport={{ once: true }}
          transition={{ delay: 0.08 * i, duration: 0.6 }}
        />
      ))}
    </div>
  );
}

export function FeatureBento() {
  return (
    <div className="grid gap-4 md:grid-cols-6">
      <Tile
        className="md:col-span-3"
        icon={<Gauge className="size-4" />}
        title="Expected marks, with honest uncertainty"
        body="A gradient-boosting model predicts your end-semester score for each subject, with a calibrated pass probability and a likely range that held the true result about 80% of the time in testing."
      >
        <div className="relative h-24" aria-hidden>
          <div className="absolute inset-x-0 top-1/2 h-2 -translate-y-1/2 rounded-full bg-surface-3" />
          <div className="absolute top-1/2 h-6 -translate-y-1/2 rounded-full bg-signal-soft" style={{ left: "52%", width: "18%" }} />
          <motion.div className="absolute left-0 top-1/2 h-2 -translate-y-1/2 rounded-full bg-signal-line" initial={{ width: 0 }} whileInView={{ width: "61%" }} viewport={{ once: true }} transition={{ duration: 1 }} />
          <div className="absolute inset-y-6 w-px bg-ember" style={{ left: "40%" }} />
          <span className="absolute bottom-0 -translate-x-1/2 font-mono text-[9px] uppercase tracking-widest text-ember" style={{ left: "40%" }}>pass</span>
          <span className="absolute top-0 -translate-x-1/2 font-mono text-[9px] uppercase tracking-widest text-signal-line" style={{ left: "61%" }}>you</span>
        </div>
      </Tile>
      <Tile className="md:col-span-3" icon={<ScanSearch className="size-4" />} title="Explainable by design" body="Every prediction is broken down with exact Shapley values: how many marks each input adds or removes — in plain language, never as a verdict.">
        <MiniWaterfall />
      </Tile>
      <Tile className="md:col-span-2" icon={<ListOrdered className="size-4" />} title="Weak subjects, ranked" body="Priority blends fail risk, distance from your target, exam proximity, fixable gaps and credits — not one arbitrary number.">
        <MiniPriority />
      </Tile>
      <Tile className="md:col-span-2" icon={<CalendarCheck className="size-4" />} title="A plan that fits your week" body="Your weekly hours, study days and weak topics become a 7-day plan. Tick sessions off and your study log updates itself.">
        <MiniPlan />
      </Tile>
      <Tile className="md:col-span-2" icon={<BellRing className="size-4" />} title="Early warnings, not spam" body="Attendance dips, falling predictions and new high-risk subjects trigger alerts — de-duplicated with cool-downs, by email or in-app.">
        <MiniAlerts />
      </Tile>
      <Tile className="md:col-span-3" icon={<FileBarChart2 className="size-4" />} title="Weekly performance reports" body="A dated snapshot of predictions, risk changes, attendance, assignments and study time — viewable in the app or as a PDF." delay={0.05} />
      <Tile className="md:col-span-3" icon={<Users className="size-4" />} title="Faculty analytics with privacy built in" body="Teachers see class trends, subject weak spots and who needs attention — individual detail only with student consent, and every access is audited." delay={0.1} />
    </div>
  );
}
