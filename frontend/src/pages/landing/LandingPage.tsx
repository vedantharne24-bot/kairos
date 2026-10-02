import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, ArrowUpRight, Eye, FileLock2, Fingerprint, Menu, Scale, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Logo } from "@/components/brand/Logo";
import { Reveal } from "@/components/Reveal";
import { ButtonLink } from "@/components/ui/Button";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { mlApi } from "@/services/endpoints";
import { HeroVisual } from "@/three/HeroVisual";
import { FeatureBento } from "./FeatureBento";
import { LiveModel } from "./LiveModel";

const LINKS = [
  { href: "#how", label: "How it works" },
  { href: "#demo", label: "Live model" },
  { href: "#features", label: "Features" },
  { href: "#privacy", label: "Privacy" },
];

function Nav() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-line/60 bg-bg/70 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-4 sm:px-6 lg:px-8">
        <Link to="/" aria-label="Kairos home">
          <Logo />
        </Link>
        <nav aria-label="Sections" className="hidden items-center gap-1 lg:flex">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} className="rounded-full px-3 py-1.5 text-[14px] text-muted transition-colors hover:text-ink">
              {l.label}
            </a>
          ))}
          <Link to="/model" className="rounded-full px-3 py-1.5 text-[14px] text-muted transition-colors hover:text-ink">
            Model card
          </Link>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          {user ? (
            <ButtonLink to={homePathFor(user)} size="sm" icon={<ArrowRight className="size-3.5" />}>
              Open dashboard
            </ButtonLink>
          ) : (
            <>
              <Link to="/login" className="hidden rounded-full px-3 py-1.5 text-[14px] text-muted hover:text-ink sm:block">
                Sign in
              </Link>
              <ButtonLink to="/register" size="sm" className="hidden sm:inline-flex">
                Get started
              </ButtonLink>
            </>
          )}
          <button className="rounded-full p-2 text-muted lg:hidden" aria-label="Open menu" onClick={() => setOpen(!open)}>
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </div>
      {open && (
        <nav className="border-t border-line px-4 py-3 lg:hidden" aria-label="Sections">
          {[...LINKS, { href: "/model", label: "Model card" }].map((l) => (
            <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="block rounded-xl px-3 py-2.5 text-muted hover:bg-surface-2 hover:text-ink">
              {l.label}
            </a>
          ))}
          {!user && (
            <div className="mt-2 flex gap-2">
              <ButtonLink to="/login" variant="secondary" size="sm" className="flex-1">
                Sign in
              </ButtonLink>
              <ButtonLink to="/register" size="sm" className="flex-1">
                Get started
              </ButtonLink>
            </div>
          )}
        </nav>
      )}
    </header>
  );
}

function TrustStrip() {
  const { data } = useQuery({ queryKey: ["model-card"], queryFn: mlApi.modelCard, staleTime: Infinity });
  if (!data) return <div className="h-10" />;
  const mae = data.regression.test.mae;
  const coverage = data.interval.test_coverage;
  return (
    <motion.dl initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-10 grid max-w-xl grid-cols-3 gap-4 border-t border-line pt-5">
      <div>
        <dt className="eyebrow text-[10px]">Avg. error</dt>
        <dd className="numeric mt-1 text-xl text-ink">±{mae.toFixed(1)} <span className="text-[12px] text-faint">marks</span></dd>
      </div>
      <div>
        <dt className="eyebrow text-[10px]">Range coverage</dt>
        <dd className="numeric mt-1 text-xl text-ink">{(coverage * 100).toFixed(0)}<span className="text-[12px] text-faint">%</span></dd>
      </div>
      <div>
        <dt className="eyebrow text-[10px]">Explained</dt>
        <dd className="numeric mt-1 text-xl text-ink">100<span className="text-[12px] text-faint">%</span></dd>
      </div>
      <p className="col-span-3 text-[11px] leading-relaxed text-faint">
        Held-out test results of model {data.version} ({data.dataset.synthetic ? "trained on a documented synthetic dataset — not real students" : "institutional data"}).{" "}
        <Link to="/model" className="underline underline-offset-2 hover:text-ink">
          Read the model card
        </Link>
      </p>
    </motion.dl>
  );
}

const STEPS = [
  { n: "01", title: "Add your academic data", body: "Internal test marks, attendance, assignments, weekly study time and last semester's result. Guided, quick, editable any time." },
  { n: "02", title: "The model predicts", body: "Expected marks per subject, a calibrated pass probability, a likely range and a risk level — recalculated when your data meaningfully changes." },
  { n: "03", title: "See exactly why", body: "Each input's contribution in marks, in plain language. Simulate what changes if you study more or attend every remaining lecture." },
  { n: "04", title: "Act on what matters", body: "Ranked actions, a 7-day study plan built around your weak topics, early warnings and a weekly report to keep you honest." },
];

export default function LandingPage() {
  const reduce = useReducedMotion();
  return (
    <div className="relative overflow-x-clip">
      <Nav />

      {/* HERO — Awareness */}
      <section className="relative">
        <div className="graph-paper graph-fade pointer-events-none absolute inset-0" aria-hidden />
        <div className="pointer-events-none absolute -top-40 right-0 h-[560px] w-[760px] bg-[radial-gradient(circle,var(--k-signal-soft),transparent_65%)] blur-2xl" aria-hidden />
        <div className="relative mx-auto grid max-w-7xl items-center gap-6 px-4 pb-16 pt-12 sm:px-6 md:pt-16 lg:grid-cols-[1.02fr_1fr] lg:px-8 lg:pb-24">
          <div>
            <motion.p
              initial={reduce ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              className="inline-flex items-center gap-2 rounded-full border border-line-strong bg-surface/70 px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.18em] text-muted backdrop-blur"
            >
              <span className="size-1.5 animate-pulse rounded-full bg-signal-line" />
              AI-based student exam performance predictor
            </motion.p>
            <motion.h1
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.08, duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
              className="display mt-6 text-[54px] leading-[0.98] text-ink sm:text-[72px] lg:text-[84px]"
            >
              Know where you stand <em className="highlight not-italic sm:italic">before</em> the exam.
            </motion.h1>
            <motion.p
              initial={reduce ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.18, duration: 0.6 }}
              className="mt-6 max-w-xl text-[17px] leading-relaxed text-muted"
            >
              Kairos turns your marks, attendance, assignments and study habits into an honest forecast of your exam
              result — shows exactly what's driving it — and tells you what to do next, while there's still time.
            </motion.p>
            <motion.div
              initial={reduce ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.26, duration: 0.6 }}
              className="mt-8 flex flex-wrap gap-3"
            >
              <ButtonLink to="/register" size="lg" icon={<ArrowRight className="size-4" />}>
                Get my prediction
              </ButtonLink>
              <a href="#demo" className="inline-flex h-12 items-center gap-2 rounded-full border border-line-strong bg-surface/60 px-6 text-[15px] font-medium text-ink backdrop-blur transition-colors hover:bg-surface">
                Try the live model
              </a>
            </motion.div>
            <TrustStrip />
          </div>

          <motion.div
            initial={reduce ? false : { opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 0.15, duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
            className="relative"
          >
            <div className="bracketed relative aspect-[1.05] w-full rounded-[32px] border border-line bg-surface/40 backdrop-blur-[2px]">
              <span className="eyebrow absolute left-5 top-4 text-[10px]">fig. 1 — the prediction engine</span>
              <span className="eyebrow absolute bottom-4 right-5 text-[10px]">inputs → model → outcomes</span>
              <HeroVisual />
            </div>
          </motion.div>
        </div>
      </section>

      {/* Persona — the problem */}
      <section className="border-y border-line bg-bg-elevated/60">
        <Reveal className="mx-auto max-w-5xl px-4 py-16 text-center sm:px-6 sm:py-20">
          <p className="eyebrow mb-6">The question every student asks</p>
          <blockquote className="display text-[30px] leading-[1.15] text-ink sm:text-[42px]">
            “I wish someone could tell me how I'm likely to perform before the exam so I can{" "}
            <span className="highlight">improve in time</span>.”
          </blockquote>
          <p className="mt-6 text-[14px] text-muted">
            Priya Sharma · 20 · third-year B.Tech Computer Engineering, Pune <span className="text-faint">— our design persona</span>
          </p>
        </Reveal>
      </section>

      {/* HOW IT WORKS — Consideration */}
      <section id="how" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
        <Reveal className="mb-12 max-w-2xl">
          <p className="eyebrow mb-3">How it works</p>
          <h2 className="display text-[40px] leading-[1.05] text-ink sm:text-[52px]">From scattered marks to one clear picture.</h2>
        </Reveal>
        <ol className="relative grid gap-4 md:grid-cols-4">
          <span className="absolute left-0 right-0 top-[27px] hidden h-px bg-gradient-to-r from-transparent via-line-strong to-transparent md:block" aria-hidden />
          {STEPS.map((step, i) => (
            <Reveal key={step.n} delay={i * 0.08} className="relative">
              <li className="list-none">
                <span className="relative z-10 mb-5 grid size-14 place-items-center rounded-2xl border border-line-strong bg-surface font-mono text-sm text-signal-line shadow-[var(--shadow-card)]">
                  {step.n}
                </span>
                <h3 className="mb-2 text-[17px] font-semibold tracking-tight text-ink">{step.title}</h3>
                <p className="text-[14px] leading-relaxed text-muted">{step.body}</p>
              </li>
            </Reveal>
          ))}
        </ol>
      </section>

      {/* LIVE MODEL — Consideration */}
      <section id="demo" className="relative scroll-mt-20 border-y border-line bg-bg-elevated/50 py-20 lg:py-28">
        <div className="graph-paper pointer-events-none absolute inset-0 opacity-50" aria-hidden />
        <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <Reveal className="mb-10 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="max-w-2xl">
              <p className="eyebrow mb-3">Live model · no sign-up</p>
              <h2 className="display text-[40px] leading-[1.05] text-ink sm:text-[52px]">
                Move a slider. Watch the <em>prediction</em> respond.
              </h2>
            </div>
            <p className="max-w-sm text-[14px] leading-relaxed text-muted">
              This is the production model, not an animation. Try dropping attendance below 75% — the model learned that effect is not linear.
            </p>
          </Reveal>
          <Reveal>
            <LiveModel />
          </Reveal>
        </div>
      </section>

      {/* FEATURES */}
      <section id="features" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-20 sm:px-6 lg:px-8 lg:py-28">
        <Reveal className="mb-12 max-w-2xl">
          <p className="eyebrow mb-3">What you get</p>
          <h2 className="display text-[40px] leading-[1.05] text-ink sm:text-[52px]">An academic co-pilot, not another ERP screen.</h2>
          <p className="mt-3 text-[13px] text-faint">Illustrations below are abstract; every number in the product comes from your data and the model.</p>
        </Reveal>
        <FeatureBento />
      </section>

      {/* PRIVACY & RESPONSIBLE AI */}
      <section id="privacy" className="scroll-mt-20 border-t border-line bg-bg-elevated/50">
        <div className="mx-auto grid max-w-7xl gap-12 px-4 py-20 sm:px-6 lg:grid-cols-[0.9fr_1.1fr] lg:px-8 lg:py-28">
          <Reveal>
            <p className="eyebrow mb-3">Privacy & responsible AI</p>
            <h2 className="display text-[40px] leading-[1.05] text-ink sm:text-[52px]">Academic data is personal. We treat it that way.</h2>
            <p className="mt-5 max-w-md text-[15px] leading-relaxed text-muted">
              Predictions are estimates from available data — useful for deciding what to do next, never a verdict on who you are.
            </p>
            <Link to="/model" className="mt-6 inline-flex items-center gap-1.5 text-[14px] font-medium text-signal-line hover:underline">
              Read the full model card <ArrowUpRight className="size-4" />
            </Link>
          </Reveal>
          <div className="grid gap-4 sm:grid-cols-2">
            {[
              { icon: Fingerprint, title: "Your consent, your call", body: "Faculty see class-level aggregates. Your individual details are visible to your teachers only if you allow it — and every view is logged." },
              { icon: ShieldCheck, title: "Secure by default", body: "Passwords hashed with bcrypt, short-lived tokens with rotating httpOnly sessions, strict role-based access on every endpoint." },
              { icon: Scale, title: "Estimates, not verdicts", body: "Every score comes with a likely range and a calibrated probability, and the wording never claims more than the model can support." },
              { icon: Eye, title: "Nothing hidden", body: "Model choice, test metrics, calibration and limitations are published — including that the demo model is trained on synthetic data." },
            ].map((item, i) => (
              <Reveal key={item.title} delay={i * 0.06} className="card p-6">
                <item.icon className="mb-4 size-5 text-signal-line" aria-hidden />
                <h3 className="mb-1.5 font-semibold text-ink">{item.title}</h3>
                <p className="text-[14px] leading-relaxed text-muted">{item.body}</p>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* CTA — Decision */}
      <section className="relative overflow-hidden">
        <div className="graph-paper graph-fade pointer-events-none absolute inset-0" aria-hidden />
        <Reveal className="relative mx-auto max-w-4xl px-4 py-24 text-center sm:px-6 lg:py-32">
          <h2 className="display text-[44px] leading-[1.02] text-ink sm:text-[64px]">
            From <em>“Am I prepared?”</em> to <span className="highlight">“I know what to do next.”</span>
          </h2>
          <p className="mx-auto mt-6 max-w-xl text-[16px] text-muted">Set up takes about five minutes. Your first prediction appears the moment you finish.</p>
          <div className="mt-9 flex flex-wrap justify-center gap-3">
            <ButtonLink to="/register" size="lg" icon={<ArrowRight className="size-4" />}>
              Create my account
            </ButtonLink>
            <ButtonLink to="/login" size="lg" variant="secondary">
              I already have one
            </ButtonLink>
          </div>
          <p className="mt-6 inline-flex items-center gap-1.5 text-[12px] text-faint">
            <FileLock2 className="size-3.5" /> Faculty accounts require an institution invite code.
          </p>
        </Reveal>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-10 sm:px-6 md:flex-row md:items-center md:justify-between lg:px-8">
          <Logo />
          <p className="max-w-xl text-[12px] leading-relaxed text-faint">
            Kairos — AI-Based Student Exam Performance Predictor. Predictions are AI-generated estimates based on available academic data and are not guaranteed outcomes.
          </p>
          <div className="flex gap-4 text-[13px] text-muted">
            <Link to="/model" className="hover:text-ink">Model card</Link>
            <a href="#privacy" className="hover:text-ink">Privacy</a>
            <Link to="/login" className="hover:text-ink">Sign in</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
