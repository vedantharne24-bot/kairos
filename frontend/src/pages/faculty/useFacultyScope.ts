import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { facultyApi } from "@/services/endpoints";

/** Selected class + filters, kept in the URL so views are shareable and survive reloads. */
export function useFacultyScope() {
  const [params, setParams] = useSearchParams();
  const classes = useQuery({ queryKey: ["faculty", "classes"], queryFn: facultyApi.classes });
  const classId = Number(params.get("class")) || classes.data?.[0]?.id || null;
  const subjectId = Number(params.get("subject")) || null;
  const risk = params.get("risk") || null;
  const weeks = Number(params.get("weeks")) || 8;
  const current = classes.data?.find((c) => c.id === classId) ?? null;

  const update = (changes: Record<string, string | number | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "" || value === undefined) next.delete(key);
      else next.set(key, String(value));
    }
    setParams(next, { replace: true });
  };
  return { classes, classId, subjectId, risk, weeks, current, update };
}
