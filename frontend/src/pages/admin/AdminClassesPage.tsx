import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Check, KeyRound, Plus, School, Trash2, UserPlus } from "lucide-react";
import { useState } from "react";
import { CollegeTag } from "@/components/college/College";
import { PageHeader } from "@/components/PageHeader";
import { Tag } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { SelectField } from "@/components/ui/Field";
import { EmptyState, ErrorState, PageSkeleton } from "@/components/ui/States";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { adminApi } from "@/services/endpoints";
import type { AdminClass, AdminFaculty, CurriculumEntry } from "@/services/types";
import { cn } from "@/utils/cn";
import { fullDate } from "@/utils/format";

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["admin"] });
}

function CurriculumRow({ entry, managed }: { entry: CurriculumEntry; managed: boolean }) {
  const toast = useToast();
  const invalidate = useInvalidate();
  const [date, setDate] = useState(entry.exam_date ?? "");
  const [lectures, setLectures] = useState(entry.planned_lectures != null ? String(entry.planned_lectures) : "");
  const dirty = date !== (entry.exam_date ?? "") || lectures !== (entry.planned_lectures != null ? String(entry.planned_lectures) : "");
  const lecturesValid = lectures === "" || (Number(lectures) >= 1 && Number(lectures) <= 300);
  const save = useMutation({
    mutationFn: () =>
      adminApi.updateClassSubject(entry.id, { exam_date: date || null, planned_lectures: lectures === "" ? null : Number(lectures) }),
    onSuccess: () => {
      invalidate();
      toast.success(`${entry.code} updated`, date ? `Exam on ${fullDate(date)}.` : "Exam date cleared.");
    },
    onError: (err) => toast.error("Couldn't save", err instanceof ApiError ? err.message : undefined),
  });
  if (managed) {
    return (
      <tr className="border-b border-line last:border-0">
        <th scope="row" className="py-2.5 pr-3 text-left font-normal">
          <span className="block text-[13px] font-medium text-ink">{entry.name}</span>
          <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-faint">
            {entry.code} {entry.is_elective && <Tag tone="ice">elective</Tag>}
          </span>
        </th>
        <td className="numeric py-2.5 pr-3 text-[13px] text-ink">{entry.exam_date ? fullDate(entry.exam_date) : "—"}</td>
        <td className="numeric py-2.5 pr-3 text-[13px] text-ink">{entry.planned_lectures ?? "—"}</td>
        <td className="py-2.5 text-right">
          <CollegeTag label="Synced" />
        </td>
      </tr>
    );
  }
  return (
    <tr className="border-b border-line last:border-0">
      <th scope="row" className="py-2.5 pr-3 text-left font-normal">
        <span className="block text-[13px] font-medium text-ink">{entry.name}</span>
        <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-faint">
          {entry.code} {entry.is_elective && <Tag tone="ice">elective</Tag>}
        </span>
      </th>
      <td className="py-2.5 pr-3">
        <input
          type="date"
          aria-label={`Exam date for ${entry.name}`}
          className="field numeric py-1.5 text-[13px]"
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </td>
      <td className="py-2.5 pr-3">
        <input
          type="number"
          min={1}
          max={300}
          aria-label={`Planned lectures for ${entry.name}`}
          aria-invalid={!lecturesValid || undefined}
          className="field numeric w-24 py-1.5 text-[13px]"
          value={lectures}
          onChange={(e) => setLectures(e.target.value)}
        />
      </td>
      <td className="py-2.5 text-right">
        <Button size="sm" variant="secondary" disabled={!dirty || !lecturesValid} loading={save.isPending} onClick={() => save.mutate()} icon={!save.isPending && <Check className="size-3.5" />}>
          Save
        </Button>
      </td>
    </tr>
  );
}

function AssignForm({ cls, faculty }: { cls: AdminClass; faculty: AdminFaculty[] }) {
  const toast = useToast();
  const invalidate = useInvalidate();
  const [facultyId, setFacultyId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const assign = useMutation({
    mutationFn: () => adminApi.assign({ faculty_id: Number(facultyId), class_section_id: cls.id, subject_id: subjectId ? Number(subjectId) : null }),
    onSuccess: (link) => {
      invalidate();
      setFacultyId("");
      setSubjectId("");
      toast.success("Access granted", `${link.faculty_name} → ${link.class_code}${link.subject_code ? ` · ${link.subject_code}` : " (whole class)"}`);
    },
    onError: (err) => toast.error("Couldn't assign", err instanceof ApiError ? err.message : undefined),
  });
  return (
    <div className="mt-4 grid gap-3 border-t border-line pt-4 sm:grid-cols-[1.3fr_1fr_auto] sm:items-end">
      <SelectField
        label="Faculty member"
        value={facultyId}
        placeholder="Choose faculty"
        onChange={(e) => setFacultyId(e.target.value)}
        options={faculty.map((f) => ({ value: f.id, label: `${f.name} · ${f.email}` }))}
      />
      <SelectField
        label="Scope"
        value={subjectId}
        onChange={(e) => setSubjectId(e.target.value)}
        options={[{ value: "", label: "Whole class (mentor)" }, ...cls.curriculum.map((c) => ({ value: c.subject_id, label: `${c.code} only (subject teacher)` }))]}
      />
      <Button disabled={!facultyId} loading={assign.isPending} onClick={() => assign.mutate()} icon={!assign.isPending && <UserPlus className="size-4" />}>
        Grant access
      </Button>
    </div>
  );
}

function ClassCard({ cls, faculty, managed }: { cls: AdminClass; faculty: AdminFaculty[]; managed: boolean }) {
  const toast = useToast();
  const invalidate = useInvalidate();
  const unassign = useMutation({
    mutationFn: adminApi.unassign,
    onSuccess: () => {
      invalidate();
      toast.push({ title: "Access removed" });
    },
    onError: (err) => toast.error("Couldn't remove", err instanceof ApiError ? err.message : undefined),
  });
  return (
    <Card>
      <CardHeader
        eyebrow={`${cls.institution ?? ""} · ${cls.academic_year}`}
        title={`${cls.code} — ${cls.name}`}
        description={`${cls.program} · semester ${cls.semester} · ${cls.student_count} student${cls.student_count === 1 ? "" : "s"}`}
      />
      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <div>
          <p className="eyebrow mb-2 flex items-center gap-1.5">
            <CalendarDays className="size-3.5" /> Curriculum & exam dates
          </p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-left">
              <thead>
                <tr className="border-b border-line-strong text-faint">
                  {["Subject", "Exam date", "Planned lectures", ""].map((h) => (
                    <th key={h} scope="col" className="pb-2 font-mono text-[10px] font-normal uppercase tracking-widest">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {cls.curriculum.map((entry) => (
                  <CurriculumRow key={entry.id} entry={entry} managed={managed} />
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[12px] text-faint">
            Exam dates drive countdowns, priority (urgency), study-plan scheduling and exam-approaching alerts.
            {managed && " They come from the college ERP's examination schedule and update automatically."}
          </p>
        </div>
        <div>
          <p className="eyebrow mb-2 flex items-center gap-1.5">
            <KeyRound className="size-3.5" /> Faculty with access
          </p>
          <ul className="space-y-2">
            {cls.faculty.map((link) => (
              <li key={link.id} className="flex items-center gap-3 rounded-xl border border-line px-3 py-2">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13px] text-ink">{link.faculty_name}</span>
                  <span className="block truncate text-[11px] text-faint">
                    {link.subject_code ? `${link.subject_code} · subject teacher` : "Whole class · mentor"}
                  </span>
                </span>
                {link.source === "college" ? (
                  <CollegeTag label="Timetable" />
                ) : (
                  <button
                    aria-label={`Remove ${link.faculty_name}'s access to ${cls.code}${link.subject_code ? ` ${link.subject_code}` : ""}`}
                    className="rounded-lg p-1.5 text-faint hover:bg-ember-soft hover:text-ember"
                    onClick={() => unassign.mutate(link.id)}
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                )}
              </li>
            ))}
            {!cls.faculty.length && <li className="text-[13px] text-muted">No faculty can see this class yet.</li>}
          </ul>
          <AssignForm cls={cls} faculty={faculty} />
        </div>
      </div>
    </Card>
  );
}

export default function AdminClassesPage() {
  const classes = useQuery({ queryKey: ["admin", "classes"], queryFn: adminApi.classes });
  const faculty = useQuery({ queryKey: ["admin", "faculty"], queryFn: adminApi.faculty });
  const integration = useQuery({ queryKey: ["admin", "integration"], queryFn: adminApi.integration });
  const managed = !!integration.data?.enabled;
  if (classes.isLoading || faculty.isLoading) return <PageSkeleton />;
  if (classes.error || faculty.error) return <ErrorState error={classes.error ?? faculty.error} onRetry={() => { classes.refetch(); faculty.refetch(); }} />;
  const unassigned = (faculty.data ?? []).filter((f) => !f.assignments.length);
  return (
    <div>
      <PageHeader
        eyebrow="Administration"
        title={
          <>
            Classes & <em>access</em>.
          </>
        }
        description={
          managed
            ? "Classes, exam dates and faculty access follow the college ERP automatically (timetable: mentors and subject teachers). You can still grant extra access by hand. Faculty only ever see analytics for the classes listed here."
            : "Set exam dates for each class and decide which faculty can see which class. Faculty only ever see analytics for the classes granted here."
        }
      />
      {unassigned.length > 0 && (
        <div className="mb-5 flex flex-wrap items-center gap-2 rounded-2xl border border-amber/30 bg-amber-soft px-4 py-3 text-[13px] text-amber">
          <Plus className="size-4" />
          {unassigned.length} faculty account{unassigned.length === 1 ? " has" : "s have"} no class access yet:{" "}
          <span className={cn("font-medium")}>{unassigned.map((f) => f.name).join(", ")}</span>
        </div>
      )}
      {classes.data?.length ? (
        <div className="space-y-5">
          {classes.data.map((cls) => (
            <ClassCard key={cls.id} cls={cls} faculty={faculty.data ?? []} managed={managed} />
          ))}
        </div>
      ) : (
        <EmptyState icon={<School className="size-5" />} title="No classes yet" description="Classes are created during institution setup (see database/seed/curriculum.json for the format)." />
      )}
    </div>
  );
}
