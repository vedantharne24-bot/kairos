import { ArrowRight, Check, GraduationCap, Presentation } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import { Segmented } from "@/components/ui/Controls";
import { TextField } from "@/components/ui/Field";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { ApiError } from "@/services/api";
import { cn } from "@/utils/cn";
import { AuthLayout } from "./AuthLayout";

function passwordChecks(password: string) {
  return [
    { label: "8+ characters", ok: password.length >= 8 },
    { label: "a letter", ok: /[A-Za-z]/.test(password) },
    { label: "a number", ok: /\d/.test(password) },
  ];
}

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [role, setRole] = useState<"student" | "faculty">(params.get("role") === "faculty" ? "faculty" : "student");
  const [form, setForm] = useState({ full_name: "", email: "", password: "", invite_code: "", referral_code: params.get("ref") ?? "" });
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const checks = useMemo(() => passwordChecks(form.password), [form.password]);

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
      <p className="mt-3 text-[15px] text-muted">About five minutes to set up. Your first prediction appears as soon as you finish.</p>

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

      <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
        <TextField label="Full name" autoComplete="name" value={form.full_name} onChange={update("full_name")} error={errors.full_name} placeholder="Priya Sharma" />
        <TextField label="Email" type="email" autoComplete="email" value={form.email} onChange={update("email")} error={errors.email} placeholder="you@college.edu" />
        <div>
          <TextField label="Password" type="password" autoComplete="new-password" value={form.password} onChange={update("password")} error={errors.password} />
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
        <label className="flex items-start gap-3 rounded-xl border border-line p-3 text-[13px] leading-snug text-muted">
          <input type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); setErrors((x) => ({ ...x, consent: "" })); }} className="mt-0.5 size-4 accent-[var(--k-signal-line)]" />
          <span>
            I understand that predictions are AI-generated estimates, and that my academic data is used only to generate my predictions and
            {role === "student" ? " (with my consent) class analytics for my teachers." : " class analytics for students I teach."}
            {errors.consent && <span className="mt-1 block font-medium text-ember">{errors.consent}</span>}
          </span>
        </label>
        {formError && (
          <p role="alert" className="rounded-xl border border-ember/30 bg-ember-soft px-3.5 py-2.5 text-[13px] text-ember">
            {formError}
          </p>
        )}
        <Button type="submit" size="lg" className="w-full" loading={loading} icon={!loading && <ArrowRight className="size-4" />}>
          Create account
        </Button>
      </form>
      <p className="mt-6 text-center text-[14px] text-muted">
        Already registered?{" "}
        <Link to="/login" className="font-medium text-signal-line hover:underline">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
