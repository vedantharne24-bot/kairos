import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, Building2, Check, KeyRound, Mail, RefreshCw, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { collegeApi } from "@/services/endpoints";
import type { CollegeChallenge, CollegeImport } from "@/services/types";
import { cn } from "@/utils/cn";
import { relativeTime } from "@/utils/format";

/** Base URL of the college portals (development hint for the verification mailbox). */
export const COLLEGE_PORTAL_URL: string = import.meta.env.VITE_COLLEGE_PORTAL_URL ?? "http://localhost:8100";

export function useCollegeStatus(enabled = true) {
  return useQuery({ queryKey: ["college", "status"], queryFn: collegeApi.status, enabled, staleTime: 30_000 });
}

/** Marks a value that is synced from the college ERP (read-only in Kairos). */
export function CollegeTag({ label = "From college", className }: { label?: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border border-ice/25 bg-ice-soft px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] text-ice",
        className,
      )}
      title="Synced automatically from your college's Student Information System / Assignment Portal"
    >
      <Building2 className="size-3" aria-hidden /> {label}
    </span>
  );
}

const IMPORT_STEPS = ["Verifying the code with your college", "Reading your class and subjects", "Reading lecture-by-lecture attendance", "Reading unit-test and lab marks", "Reading assignments and quiz scores", "Reading earlier semester results"];

/**
 * Link a Kairos account to a college record: name + PRN (or staff ID) -> one-time code emailed to the
 * college address on file -> verify -> everything is imported.
 */
export function CollegeLinkForm({
  role,
  defaultName,
  institution,
  onLinked,
}: {
  role: "student" | "faculty";
  defaultName: string;
  institution?: string | null;
  onLinked: (imported: CollegeImport) => void;
}) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [name, setName] = useState(defaultName);
  const [identifier, setIdentifier] = useState("");
  const [code, setCode] = useState("");
  const [challenge, setChallenge] = useState<CollegeChallenge | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [phase, setPhase] = useState(0);
  const idLabel = role === "student" ? "College PRN" : "Staff ID";

  const start = useMutation({
    mutationFn: () => collegeApi.start(identifier.trim(), name.trim()),
    onSuccess: (c) => {
      setChallenge(c);
      setErrors({});
    },
    onError: (err) => {
      const message = err instanceof ApiError ? err.message : "Please try again.";
      setErrors({ identifier: message });
    },
  });
  const verify = useMutation({
    mutationFn: () => collegeApi.verify(challenge!.challenge_id, code.trim()),
    onSuccess: (r) => {
      queryClient.invalidateQueries();
      toast.push({ tone: "signal", title: "College account linked", description: "Your records are imported and will stay in sync automatically." });
      onLinked(r.imported);
    },
    onError: (err) => {
      setPhase(0);
      setErrors({ code: err instanceof ApiError ? err.message : "Please try again." });
    },
  });

  useEffect(() => {
    if (!verify.isPending) return;
    const id = window.setInterval(() => setPhase((p) => Math.min(p + 1, IMPORT_STEPS.length - 1)), 450);
    return () => window.clearInterval(id);
  }, [verify.isPending]);

  if (verify.isPending) {
    return (
      <div className="flex min-h-[300px] flex-col items-center justify-center text-center" role="status" aria-live="polite">
        <Building2 className="mb-6 size-10 animate-pulse text-signal-line" />
        <ol className="w-full max-w-sm space-y-2 text-left">
          {IMPORT_STEPS.map((label, i) => (
            <motion.li key={label} initial={{ opacity: 0, x: -8 }} animate={{ opacity: i <= phase ? 1 : 0.3, x: 0 }} className="flex items-center gap-3 text-[14px]">
              <span className={cn("grid size-5 place-items-center rounded-full border", i < phase ? "border-signal-line bg-signal text-signal-ink" : "border-line-strong")}>
                {i < phase && <Check className="size-3" />}
              </span>
              <span className={i <= phase ? "text-ink" : "text-faint"}>{label}</span>
            </motion.li>
          ))}
        </ol>
      </div>
    );
  }

  if (!challenge) {
    return (
      <form
        className="space-y-5"
        onSubmit={(e) => {
          e.preventDefault();
          const next: Record<string, string> = {};
          if (name.trim().length < 2) next.name = "Enter your name as it appears in college records.";
          if (identifier.trim().length < 3) next.identifier = `Enter your ${idLabel}.`;
          setErrors(next);
          if (!Object.keys(next).length) start.mutate();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Full name (as in college records)" value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} error={errors.name} />
          <TextField
            label={idLabel}
            value={identifier}
            autoComplete="off"
            autoCapitalize="characters"
            placeholder={role === "student" ? "e.g. 72241021P" : "e.g. DIE-F-1042"}
            onChange={(e) => setIdentifier(e.target.value.toUpperCase())}
            error={errors.identifier}
            hint={role === "student" ? "Printed on your ID card and marksheets." : "Your employee code in the college ERP."}
          />
        </div>
        <p className="flex items-start gap-2 rounded-xl border border-line bg-surface-2 px-3.5 py-3 text-[12.5px] leading-relaxed text-muted">
          <ShieldCheck className="mt-0.5 size-4 shrink-0 text-signal-line" />
          To protect your records, {institution ?? "your college"} emails a one-time code to the college address on file. Kairos never sees your college password.
        </p>
        <Button type="submit" loading={start.isPending} icon={!start.isPending && <ArrowRight className="size-4" />} className="flex-row-reverse">
          Find my record
        </Button>
      </form>
    );
  }

  return (
    <form
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (!/^\d{6}$/.test(code.trim())) {
          setErrors({ code: "Enter the 6-digit code from the email." });
          return;
        }
        setPhase(0);
        verify.mutate();
      }}
    >
      <p className="flex items-start gap-2.5 text-[14px] text-ink">
        <Mail className="mt-0.5 size-4 shrink-0 text-signal-line" />
        <span>
          Record found. We sent a 6-digit code to <b className="font-mono">{challenge.sent_to}</b> — your college email. It expires in {Math.round(challenge.expires_in_seconds / 60)} minutes.
        </span>
      </p>
      <TextField
        label="Verification code"
        value={code}
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        placeholder="••••••"
        className="text-center font-mono text-2xl tracking-[0.5em]"
        onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
        error={errors.code}
      />
      {import.meta.env.DEV && (
        <p className="text-[12px] text-faint">
          Development: there's no real mail server, so the email is in the college's{" "}
          <a className="text-signal-line underline" href={`${COLLEGE_PORTAL_URL}/dev/mailbox`} target="_blank" rel="noreferrer">
            development mailbox
          </a>
          .
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" icon={<KeyRound className="size-4" />}>
          Verify and import my records
        </Button>
        <button
          type="button"
          className="text-[13px] text-muted hover:text-ink"
          onClick={() => {
            setChallenge(null);
            setCode("");
            setErrors({});
          }}
        >
          Use a different {idLabel}
        </button>
      </div>
    </form>
  );
}

/** "Synced 3 min ago · Sync now" — college data also updates on its own (webhooks + polling). */
export function CollegeSyncBar({ syncedAt, prn, className }: { syncedAt: string | null; prn: string | null; className?: string }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const sync = useMutation({
    mutationFn: collegeApi.sync,
    onSuccess: (r) => {
      queryClient.invalidateQueries();
      if (r.imported.recalculated) {
        toast.push({ tone: "signal", title: "Prediction recalculated", description: (r.imported.changes ?? []).slice(0, 2).join("; ") || "New college data changed your inputs." });
      } else {
        toast.success("You're up to date", "No meaningful change since the last sync.");
      }
    },
    onError: (err) => toast.error("Couldn't sync", err instanceof ApiError ? err.message : undefined),
  });
  return (
    <div className={cn("flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl border border-ice/25 bg-ice-soft/60 px-3.5 py-2.5 text-[13px]", className)}>
      <Building2 className="size-4 text-ice" aria-hidden />
      <span className="text-ink">
        Linked to your college record{prn && <span className="font-mono text-muted"> · PRN {prn}</span>}
      </span>
      <span className="text-muted">{syncedAt ? `synced ${relativeTime(syncedAt)}` : "not synced yet"}</span>
      <Button size="sm" variant="ghost" loading={sync.isPending} icon={!sync.isPending && <RefreshCw className="size-3.5" />} onClick={() => sync.mutate()} className="ml-auto">
        Sync now
      </Button>
    </div>
  );
}
