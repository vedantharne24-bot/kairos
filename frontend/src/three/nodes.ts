export interface NodeSpec {
  key: string;
  label: string;
}

export const INPUT_NODES: NodeSpec[] = [
  { key: "internal", label: "Internal marks" },
  { key: "attendance", label: "Attendance" },
  { key: "study", label: "Study hours" },
  { key: "assignments", label: "Assignments" },
  { key: "history", label: "Past results" },
];

export const OUTPUT_NODES: NodeSpec[] = [
  { key: "score", label: "Expected score" },
  { key: "risk", label: "Risk level" },
  { key: "actions", label: "Next actions" },
];
