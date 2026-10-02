import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Segmented } from "@/components/ui/Controls";
import { SelectField } from "@/components/ui/Field";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { facultyApi, reportApi } from "@/services/endpoints";
import type { useFacultyScope } from "./useFacultyScope";

export function FacultyFilters({ scope, showSubject = true, showRisk = true, showWeeks = false }: { scope: ReturnType<typeof useFacultyScope>; showSubject?: boolean; showRisk?: boolean; showWeeks?: boolean }) {
  const toast = useToast();
  const [downloading, setDownloading] = useState(false);
  const { data: subjects = [] } = useQuery({
    queryKey: ["faculty", "subjects", scope.classId, null],
    queryFn: () => facultyApi.subjects(scope.classId!, null),
    enabled: !!scope.classId && showSubject,
  });
  const download = async () => {
    if (!scope.current) return;
    setDownloading(true);
    try {
      await reportApi.classPdf(scope.current.id, scope.current.code);
    } catch (err) {
      toast.error("Couldn't download the class report", err instanceof ApiError ? err.message : undefined);
    } finally {
      setDownloading(false);
    }
  };
  return (
    <div className="card mb-6 flex flex-col gap-4 p-4 lg:flex-row lg:items-end">
      <div className="grid flex-1 gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(220px,1.4fr)_minmax(180px,1fr)]">
        <SelectField
          label="Class"
          value={scope.classId ?? ""}
          onChange={(e) => scope.update({ class: e.target.value, subject: null })}
          options={(scope.classes.data ?? []).map((c) => ({ value: c.id, label: `${c.code} · Sem ${c.semester} · ${c.student_count} students` }))}
        />
        {showSubject && (
          <SelectField
            label="Subject"
            value={scope.subjectId ?? ""}
            onChange={(e) => scope.update({ subject: e.target.value || null })}
            options={[{ value: "", label: "All subjects" }, ...subjects.map((s) => ({ value: s.subject_id, label: s.name }))]}
          />
        )}
      </div>
      <div className="flex flex-wrap items-end gap-3">
        {showRisk && (
          <div>
            <p className="mb-1.5 text-[13px] font-medium text-ink">Risk</p>
            <Segmented
              label="Risk filter"
              size="sm"
              value={scope.risk ?? "all"}
              onChange={(v) => scope.update({ risk: v === "all" ? null : v })}
              options={[
                { value: "all", label: "All" },
                { value: "high", label: "High" },
                { value: "medium", label: "Medium" },
                { value: "low", label: "Low" },
              ]}
            />
          </div>
        )}
        {showWeeks && (
          <div>
            <p className="mb-1.5 text-[13px] font-medium text-ink">Period</p>
            <Segmented label="Trend period" size="sm" value={String(scope.weeks)} onChange={(v) => scope.update({ weeks: v })} options={["4", "8", "12"].map((w) => ({ value: w, label: `${w} wk` }))} />
          </div>
        )}
        <Button variant="secondary" size="sm" className="h-[38px]" icon={<Download className="size-3.5" />} loading={downloading} onClick={download}>
          Class report
        </Button>
      </div>
    </div>
  );
}
