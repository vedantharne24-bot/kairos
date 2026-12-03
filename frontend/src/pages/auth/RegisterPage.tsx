import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, Check, GraduationCap, KeyRound, Mail, Presentation, ShieldCheck } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { COLLEGE_PORTAL_URL } from "@/components/college/College";
import { Button } from "@/components/ui/Button";
import { Segmented } from "@/components/ui/Controls";
import { TextField } from "@/components/ui/Field";
import { Skeleton } from "@/components/ui/States";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { ApiError } from "@/services/api";
import { authApi, metaApi } from "@/services/endpoints";
import type { CollegeChallenge } from "@/services/types";
import { cn } from "@/utils/cn";
import { AuthLayout } from "./AuthLayout";

function passwordChecks(password: string) {
  return [
    { label: "8+ characters", ok: password.length >= 8 },
    { label: "a letter", ok: /[A-Za-z]/.test(password) },
    { label: "a number", ok: /\d/.test(password) },
  ];
}

function PasswordField({ value, onChange, error }: { value: string; onChange: (e: React.ChangeEvent<HTMLInputElement>) => void; error?: string }) {
  const checks = passwordChecks(value);
  return (
    <div>
      <TextField label="Password" type="password" autoComplete="new-password" value={value} onChange={onChange} error={error} />
      <ul className="mt-2 flex flex-wrap gap-3" aria-label="Password requirements">
        {checks.map((c) => (
          <li key={c.label} className={cn("flex items-center gap-1 text-[12px] transition-colors", c.ok ? "text-signal-line" : "text-faint")}>
            <Check className={cn("size-3.5", !c.ok && "opacity-30")} aria-hidden />
            {c.label}
            <span className="sr-only">{c.ok ? "met" : "not met"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Consent({ checked, onChange, error, role }: { checked: boolean; onChange: (v: boolean) => void; error?: string; role: "student" | "faculty" }) {
  return (
    <label className="flex items-start gap-3 rounded-xl border border-line p-3 text-[13px] leading-snug text-muted">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 size-4 accent-[var(--k-signal-line)]" />
      <span>
        I understand that predictions are AI-generated estimates, and that my academic data is used only to generate my predictions and
        {role === "student" ? " (with my consent) class analytics for my teachers." : " class analytics for students I teach."}
        {error && <span className="mt-1 block font-medium text-ember">{error}</span>}
      </span>
    </label>
  );
}

function FormError({ message, signIn }: { message: string | null; signIn?: boolean }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-xl border border-ember/30 bg-ember-soft px-3.5 py-2.5 text-[13px] text-ember">
      {message}
      {signIn && (
        <Link to="/login" className="ml-1 font-medium underline">
          Go to sign in
        </Link>
      )}
    </p>
  );
}

/**
 * Students sign up from their college record: name + PRN -> one-time code to the college email -> the account is created
 * with the college email and every record (class, subjects, attendance, marks, assignments, results) already imported.
 */
function CollegeSignup({ institution, referral }: { institution: string | null; referral: string }) {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", prn: "", password: "", referral_code: referral });
  const [code, setCode] = useState("");
  const [consent, setConsent] = useState(false);
  const [challenge, setChallenge] = useState<CollegeChallenge | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [showSignIn, setShowSignIn] = useState(false);
  const [loading, setLoading] = useState(false);
  const name = institution ?? "your college";

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) => {
    const value = key === "prn" ? event.target.value.toUpperCase() : event.target.value;
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => ({ ...e, [key]: "" }));
  };

  const fail = (err: unknown) => {
    if (err instanceof ApiError) {
      setErrors(err.fieldErrors);
      setFormError(err.message);
      setShowSignIn(Boolean((err.details as { sign_in?: boolean } | undefined)?.sign_in));
    } else {
      setFormError("Something went wrong. Please try again.");
    }
  };

  const findRecord = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    setShowSignIn(false);
    const next: Record<string, string> = {};
    if (form.full_name.trim().length < 2) next.full_name = "Enter your name as it appears in college records.";
    if (form.prn.trim().length < 3) next.prn = "Enter your college PRN.";
    if (!passwordChecks(form.password).every((c) => c.ok)) next.password = "Use at least 8 characters with a letter and a number.";
    if (!consent) next.consent = "Please confirm to continue.";
    setErrors(next);
    if (Object.keys(next).length) return;
    setLoading(true);
    try {
      setChallenge(await authApi.collegeSignupStart(form.prn.trim(), form.full_name.trim()));
    } catch (err) {
      fail(err);
    } finally {
      setLoading(false);
    }
  };

  const createAccount = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!/^\d{6}$/.test(code.trim())) {
      setErrors({ code: "Enter the 6-digit code from the email." });
      return;
    }
    setLoading(true);
    try {
      const tokens = await authApi.collegeSignupVerify({
        challenge_id: challenge!.challenge_id,
        code: code.trim(),
        password: form.password,
        referral_code: form.referral_code.trim() || undefined,
      });
      navigate(homePathFor(signIn(tokens)), { replace: true });
    } catch (err) {
      fail(err);
      setLoading(false);
    }
  };

  if (challenge) {
    return (
      <form onSubmit={createAccount} className="mt-6 space-y-4" noValidate>
        <p className="flex items-start gap-2.5 rounded-xl border border-line bg-surface-2 px-3.5 py-3 text-[14px] text-ink">
          <Mail className="mt-0.5 size-4 shrink-0 text-signal-line" />
          <span>
            Record found. {name} sent a 6-digit code to <b className="font-mono">{challenge.sent_to}</b> — your college email. It expires in{" "}
            {Math.round(challenge.expires_in_seconds / 60)} minutes.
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
          onChange={(e) => {
            setCode(e.target.value.replace(/\D/g, ""));
            setErrors({});
          }}
          error={errors.code}
        />
        {import.meta.env.DEV && (
          <p className="text-[12px] text-faint">
            Development: the email is in the college's{" "}
            <a className="text-signal-line underline" href={`${COLLEGE_PORTAL_URL}/dev/mailbox`} target="_blank" rel="noreferrer">
              development mailbox
            </a>
            .
          </p>
        )}
        <FormError message={formError} signIn={showSignIn} />
        <Button type="submit" size="lg" className="w-full" loading={loading} icon={!loading && <KeyRound className="size-4" />}>
          Create my account
        </Button>
        <p className="text-[12px] text-faint">
          Your account uses your college email to sign in. Your class, subjects, attendance, marks, assignments and results are imported from {name} and
          stay in sync automatically.
        </p>
        <button
          type="button"
          className="text-[13px] text-muted hover:text-ink"
          onClick={() => {
            setChallenge(null);
            setCode("");
            setFormError(null);
          }}
        >
          ← Use a different PRN
        </button>
      </form>
    );
  }

  return (
    <form onSubmit={findRecord} className="mt-6 space-y-4" noValidate>
      <p className="flex items-start gap-2 rounded-xl border border-ice/25 bg-ice-soft/60 px-3.5 py-3 text-[13px] leading-relaxed text-ink">
        <Building2 className="mt-0.5 size-4 shrink-0 text-ice" />
        <span>
          Kairos is connected to <b>{name}</b>. Sign up with your college PRN — your records come with you, so there's nothing to type in. Only students
          in the college's records can create an account.
        </span>
      </p>
      <TextField
        label="Full name (as in college records)"
        autoComplete="name"
        value={form.full_name}
        onChange={update("full_name")}
        error={errors.full_name}
        placeholder="Priya Sharma"
      />
      <TextField
        label="College PRN"
        autoComplete="off"
        autoCapitalize="characters"
        value={form.prn}
        onChange={update("prn")}
        error={errors.prn}
        placeholder="e.g. 72241021P"
        hint="Printed on your ID card and marksheets."
      />
      <PasswordField value={form.password} onChange={update("password")} error={errors.password} />
      <TextField label="Referral code (optional)" value={form.referral_code} onChange={update("referral_code")} placeholder="From a classmate's invite link" />
      <Consent
        checked={consent}
        onChange={(v) => {
          setConsent(v);
          setErrors((x) => ({ ...x, consent: "" }));
        }}
        error={errors.consent}
        role="student"
      />
      <p className="flex items-start gap-2 text-[12px] text-faint">
        <ShieldCheck className="mt-0.5 size-3.5 shrink-0 text-signal-line" />
        To protect your records, {name} emails a one-time code to the college address on file.
      </p>
      <FormError message={formError} signIn={showSignIn} />
      <Button type="submit" size="lg" className="w-full" loading={loading} icon={!loading && <ArrowRight className="size-4" />}>
        Find my record
      </Button>
    </form>
  );
}

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const college = useQuery({ queryKey: ["meta", "college"], queryFn: metaApi.college, retry: false, staleTime: 60_000 });
  const [role, setRole] = useState<"student" | "faculty">(params.get("role") === "faculty" ? "faculty" : "student");
  const [form, setForm] = useState({ full_name: "", email: "", password: "", invite_code: "", referral_code: params.get("ref") ?? "" });
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const checks = useMemo(() => passwordChecks(form.password), [form.password]);
  const collegeSignup = role === "student" && !!college.data?.enabled;

  const update = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) => {
    setForm((f) => ({ ...f, [key]: event.target.value }));
    setErrors((e) => ({ ...e, [key]: "" }));
  };

  const validate = () => {
    const next: Record<string, string> = {};
    if (form.full_name.trim().length < 2) next.full_name = "Enter your full name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email)) next.email = "Enter a valid email address.";
    if (!checks.every((c) => c.ok)) next.password = "Use at least 8 characters with a letter and a number.";
    if (role === "faculty" && !form.invite_code.trim()) next.invite_code = "Faculty accounts need the invite code from your institution.";
    if (!consent) next.consent = "Please confirm to continue.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!validate()) return;
    setLoading(true);
    try {
      const user = await register({
        email: form.email,
        password: form.password,
        full_name: form.full_name.trim(),
        role,
        invite_code: role === "faculty" ? form.invite_code.trim() : undefined,
        referral_code: form.referral_code.trim() || undefined,
      });
      navigate(homePathFor(user), { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors);
        setFormError(err.message);
      } else {
        setFormError("Registration failed. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout stage="Decision">
      <p className="eyebrow mb-3">Create your account</p>
      <h1 className="display text-[44px] leading-none text-ink">Start with an honest forecast.</h1>
      <p className="mt-3 text-[15px] text-muted">
        {collegeSignup
          ? "Your college records come with you — your first prediction is minutes away."
          : "About five minutes to set up. Your first prediction appears as soon as you finish."}
      </p>

      <div className="mt-7">
        <Segmented
          label="Account type"
          value={role}
          onChange={setRole}
          options={[
            { value: "student", label: <span className="flex items-center gap-1.5"><GraduationCap className="size-3.5" /> Student</span> },
            { value: "faculty", label: <span className="flex items-center gap-1.5"><Presentation className="size-3.5" /> Faculty</span> },
          ]}
        />
      </div>

      {role === "student" && college.isLoading ? (
        <Skeleton className="mt-6 h-80" />
      ) : collegeSignup ? (
        <CollegeSignup institution={college.data?.institution ?? null} referral={form.referral_code} />
      ) : (
        <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
          <TextField label="Full name" autoComplete="name" value={form.full_name} onChange={update("full_name")} error={errors.full_name} placeholder="Priya Sharma" />
          <TextField label="Email" type="email" autoComplete="email" value={form.email} onChange={update("email")} error={errors.email} placeholder="you@college.edu" />
          <PasswordField value={form.password} onChange={update("password")} error={errors.password} />
          {role === "faculty" ? (
            <TextField
              label="Institution invite code"
              value={form.invite_code}
              onChange={update("invite_code")}
              error={errors.invite_code}
              tooltip="Faculty can view class analytics, so accounts require a code issued by your institution's administrator."
            />
          ) : (
            <TextField label="Referral code (optional)" value={form.referral_code} onChange={update("referral_code")} placeholder="From a classmate's invite link" />
          )}
          <Consent
            checked={consent}
            onChange={(v) => {
              setConsent(v);
              setErrors((x) => ({ ...x, consent: "" }));
            }}
            error={errors.consent}
            role={role}
          />
          <FormError message={formError} />
          <Button type="submit" size="lg" className="w-full" loading={loading} icon={!loading && <ArrowRight className="size-4" />}>
            Create account
          </Button>
        </form>
      )}
      <p className="mt-6 text-center text-[14px] text-muted">
        Already registered?{" "}
        <Link to="/login" className="font-medium text-signal-line hover:underline">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
