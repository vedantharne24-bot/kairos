import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { useToast } from "@/context/ToastContext";
import { ApiError } from "@/services/api";
import { planApi } from "@/services/endpoints";
import type { PlanTask } from "@/services/types";
import { hours } from "@/utils/format";

type TaskChanges = Parameters<typeof planApi.updateTask>[1];

/** Update a study-plan task; completing one logs study time and may trigger a recalculation. */
export function useTaskMutation() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: ({ task, changes }: { task: PlanTask; changes: TaskChanges }) => planApi.updateTask(task.id, changes),
    onSuccess: (result, { task, changes }) => {
      for (const key of ["plan", "dashboard", "progress", "academic"]) queryClient.invalidateQueries({ queryKey: [key] });
      if (result.recalculation?.triggered) {
        for (const key of ["prediction", "history", "recommendations", "alerts"]) queryClient.invalidateQueries({ queryKey: [key] });
        toast.push({
          tone: "signal",
          title: "Your study time moved the prediction",
          description: "Logged sessions changed your weekly study hours enough to recalculate.",
          action: { label: "See the update", onClick: () => navigate("/app/insight") },
          duration: 8000,
        });
      } else if (changes.status === "completed") {
        toast.success(`Logged ${hours(task.duration_minutes)} of ${task.subject_code}`, `${result.progress.completion_pct.toFixed(0)}% of this week's plan done.`);
      }
    },
    onError: (err) => toast.error("Couldn't update the task", err instanceof ApiError ? err.message : undefined),
  });
}
