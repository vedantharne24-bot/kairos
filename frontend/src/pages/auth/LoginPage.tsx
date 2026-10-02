import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { homePathFor, useAuth } from "@/context/AuthContext";
import { ApiError } from "@/services/api";
import { AuthLayout } from "./AuthLayout";

const DEMO_ACCOUNTS = [
  { role: "Student", email: "priya.sharma@student.example.com", note: "Priya — 10 weeks of history" },
  { role: "Faculty", email: "meera.deshpande@faculty.example.com", note: "Class mentor, TE-COMP-A" },
  { role: "Admin", email: "admin@kairos.example.com", note: "Thresholds & models" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!email || !password) {
      setError("Enter your email and password.");
      return;
    }
    setLoading(true);
    try {
      const user = await login(email, password);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from !== "/login" ? from : homePathFor(user), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout stage="Usage">
      <p className="eyebrow mb-3">Welcome back</p>
      <h1 className="display text-[44px] leading-none text-ink">Sign in to Kairos</h1>
      <p className="mt-3 text-[15px] text-muted">Pick up where you left off — your prediction updates whenever your data changes.</p>

      <form onSubmit={submit} className="mt-8 space-y-4" noValidate>
        <TextField label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@college.edu" />
        <div className="relative">
          <TextField
            label="Password"
            type={show ? "text" : "password"}
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="pr-12"
          />
          <button
            type="button"
            onClick={() => setShow(!show)}
            aria-label={show ? "Hide password" : "Show password"}
            className="absolute bottom-2 right-2 rounded-lg p-1.5 text-faint hover:text-ink"
          >
            {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
          </button>
        </div>
        {error && (
          <p role="alert" className="rounded-xl border border-ember/30 bg-ember-soft px-3.5 py-2.5 text-[13px] text-ember">
            {error}
          </p>
        )}
        <Button type="submit" size="lg" className="w-full" loading={loading} icon={!loading && <ArrowRight className="size-4" />}>
          Sign in
        </Button>
      </form>
      <p className="mt-6 text-center text-[14px] text-muted">
        New here?{" "}
        <Link to="/register" className="font-medium text-signal-line hover:underline">
          Create an account
        </Link>
      </p>

      <div className="mt-10 rounded-2xl border border-dashed border-line-strong p-4">
        <p className="eyebrow mb-2.5">Demo accounts (development data)</p>
        <ul className="space-y-1.5">
          {DEMO_ACCOUNTS.map((a) => (
            <li key={a.email}>
              <button
                type="button"
                onClick={() => setEmail(a.email)}
                className="flex w-full items-center justify-between gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-surface-2"
              >
                <span className="min-w-0">
                  <span className="block truncate text-[13px] text-ink">{a.email}</span>
                  <span className="block text-[11px] text-faint">{a.note}</span>
                </span>
                <span className="font-mono text-[10px] uppercase tracking-widest text-muted">{a.role}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-2.5 text-[11px] leading-relaxed text-faint">
          Click to fill the email. The shared demo password is <span className="font-mono">SEED_DEMO_PASSWORD</span> in backend/.env (see README).
        </p>
      </div>
    </AuthLayout>
  );
}
