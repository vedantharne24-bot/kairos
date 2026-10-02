import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useToast } from "@/context/ToastContext";
import type { Recalculation } from "@/services/types";

/** After any academic-data write: refresh dependent queries and announce automatic recalculations. */
export function useAfterDataChange() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  return useCallback(
    (message: string, recalculation?: Recalculation | null) => {
      queryClient.invalidateQueries({ queryKey: ["academic"] });
      if (recalculation?.triggered) {
        for (const key of ["dashboard", "prediction", "history", "recommendations", "alerts", "plan", "progress"]) {
          queryClient.invalidateQueries({ queryKey: [key] });
        }
        toast.push({
          tone: "signal",
          title: "Prediction recalculated",
          description: `Meaningful change detected — ${recalculation.changes.slice(0, 2).join("; ")}.`,
          action: { label: "See what changed", onClick: () => navigate("/app/insight") },
          duration: 8000,
        });
      } else {
        toast.success(message);
      }
    },
    [queryClient, toast, navigate],
  );
}
