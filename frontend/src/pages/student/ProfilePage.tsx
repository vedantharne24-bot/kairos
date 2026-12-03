import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CalendarClock, Lock, Palette, Save, Target, UserRound } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { CollegeTag } from "@/components/college/College";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ChipGroup, Segmented, Slider, Switch } from "@/components/ui/Controls";
import { TextField } from "@/components/ui/Field";
import { ErrorState, PageSkeleton } from "@/components/ui/States";
import { useAuth } from "@/context/AuthContext";
import { useTheme } from "@/context/ThemeContext";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { studentApi } from "@/services/endpoints";
import type { Profile } from "@/services/types";
import { fullDate, relativeTime } from "@/utils/format";

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

function Section({ icon, title, description, children }: { icon: ReactNode; title: string; description?: string; children: ReactNode }) {
  return (
    <Card className="grid gap-5 md:grid-cols-[240px_1fr]">
      <div>
        <p className="mb-2 flex items-center gap-2 text-[15px] font-semibold text-ink">
          <span className="text-signal-line">{icon}</span>
          {title}
        </p>
        {description && <p className="text-[13px] leading-relaxed text-muted">{description}</p>}
      </div>
      <div className="space-y-5">{children}</div>
    </Card>
  );
}

export default function ProfilePage() {
  const { reloadUser } = useAuth();
  const { theme, setTheme } = useTheme();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["profile"], queryFn: studentApi.profile });
  const [form, setForm] = useState<Profile | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  const save = useMutation({
    mutationFn: () =>
      studentApi.updateProfile({
        full_name: form!.full_name,
        target_score: form!.target_score,
        weekly_study_hours_available: form!.weekly_study_hours_available,
        study_days: form!.study_days,
        session_minutes: form!.session_minutes,
        notify_email: form!.notify_email,
        notify_whatsapp: form!.notify_whatsapp,
        phone: form!.phone || null,
        share_with_faculty: form!.share_with_faculty,
      }),
    onSuccess: () => {
      toast.success("Profile saved", "Regenerate your study plan to apply new study preferences.");
      queryClient.invalidateQueries({ queryKey: ["profile"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      reloadUser();
      setErrors({});
    },
    onError: (err) => {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      toast.error("Couldn't save your profile", err instanceof ApiError ? err.message : undefined);
    },
  });

  if (isLoading || !form) return error ? <ErrorState error={error} onRetry={() => refetch()} /> : <PageSkeleton />;
  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => setForm((f) => (f ? { ...f, [key]: value } : f));
  const dirty = JSON.stringify(form) !== JSON.stringify(data);

  const submit = () => {
    const e: Record<string, string> = {};
    if (form.full_name.trim().length < 2) e.full_name = "Enter your name.";
    if (!form.study_days.length) e.study_days = "Pick at least one day.";
    if (form.notify_whatsapp && !/^\+?[0-9]{10,15}$/.test(form.phone ?? "")) e.phone = "Enter a 10–15 digit number.";
    setErrors(e);
    if (!Object.keys(e).length) save.mutate();
  };

  return (
    <div>
      <PageHeader
        eyebrow="Profile & settings"
        title={
          <>
            Make Kairos <em>yours</em>.
          </>
        }
        actions={
          <Button icon={<Save className="size-4" />} disabled={!dirty} loading={save.isPending} onClick={submit}>
            Save changes
          </Button>
        }
      />
      <div className="space-y-5">
        <Section
          icon={<UserRound className="size-4" />}
          title="Account"
          description={form.college.linked ? "Your class and roll number come from your college record and update automatically." : "Your class and roll number come from enrolment and can't be changed here."}
        >
          <TextField label="Full name" value={form.full_name} error={errors.full_name} onChange={(e) => set("full_name", e.target.value)} />
          <div className="grid gap-4 sm:grid-cols-3">
            <TextField label="Email" value={form.email} disabled readOnly />
            <TextField label="Class" value={form.class_section?.code ?? "—"} disabled readOnly />
            <TextField label="Roll number" value={form.roll_number ?? "—"} disabled readOnly />
          </div>
          {form.college.linked && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line px-3 py-2.5 text-[13px]">
              <CollegeTag label="College record" />
              <span className="font-mono text-ink">PRN {form.college.prn}</span>
              <span className="text-muted">
                {form.college.linked_at && `linked ${fullDate(form.college.linked_at)}`}
                {form.college.synced_at && ` · synced ${relativeTime(form.college.synced_at)}`}
              </span>
            </div>
          )}
        </Section>
        <Section icon={<Target className="size-4" />} title="Goal" description="Used to measure your gap to target when ranking subjects and actions.">
          <Slider label="Target score per subject" value={form.target_score} min={40} max={100} onChange={(v) => set("target_score", v)} format={(v) => `${v}/100`} />
        </Section>
        <Section icon={<CalendarClock className="size-4" />} title="Study preferences" description="Your weekly plan is built from these.">
          <Slider label="Weekly self-study budget" value={form.weekly_study_hours_available} min={2} max={40} onChange={(v) => set("weekly_study_hours_available", v)} format={(v) => `${v} h/week`} />
          <div>
            <p className="mb-2 text-[13px] font-medium text-ink">Study days</p>
            <ChipGroup
              label="Study days"
              options={DAYS.map((d) => ({ value: d, label: d[0].toUpperCase() + d.slice(1) }))}
              selected={form.study_days}
              onToggle={(d) => set("study_days", form.study_days.includes(d) ? form.study_days.filter((x) => x !== d) : [...form.study_days, d])}
            />
            {errors.study_days && <p className="mt-1 text-[12px] text-ember">{errors.study_days}</p>}
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[13px] font-medium text-ink">Session length</span>
            <Segmented label="Session length" value={String(form.session_minutes)} onChange={(v) => set("session_minutes", Number(v))} options={["45", "60", "90"].map((v) => ({ value: v, label: `${v} min` }))} />
          </div>
        </Section>
        <Section icon={<Bell className="size-4" />} title="Notifications" description="Warnings and critical early warnings are also sent through these channels.">
          <Switch checked={form.notify_email} onChange={(v) => set("notify_email", v)} label="Email" description={form.email} />
          <Switch checked={form.notify_whatsapp} onChange={(v) => set("notify_whatsapp", v)} label="WhatsApp-style alerts" description="Delivered once your institution configures a WhatsApp Business provider." />
          {form.notify_whatsapp && <TextField label="Mobile number" value={form.phone ?? ""} error={errors.phone} onChange={(e) => set("phone", e.target.value)} placeholder="+919876543210" />}
        </Section>
        <Section icon={<Lock className="size-4" />} title="Privacy" description="Faculty always see anonymous class statistics. You decide whether they can see your details.">
          <Switch
            checked={form.share_with_faculty}
            onChange={(v) => set("share_with_faculty", v)}
            label="Share subject-level details with my faculty mentor"
            description="When on, assigned faculty can open your prediction details. Every access is recorded in an audit log."
          />
        </Section>
        <Section icon={<Palette className="size-4" />} title="Appearance">
          <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: "light", label: "Paper" }, { value: "dark", label: "Ink" }]} />
        </Section>
      </div>
    </div>
  );
}
