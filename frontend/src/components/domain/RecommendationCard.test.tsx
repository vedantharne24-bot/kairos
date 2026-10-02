import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Recommendation } from "@/services/types";
import { mockFetch, renderWithProviders } from "@/test/utils";
import { RecommendationCard } from "./RecommendationCard";

const base: Recommendation = {
  id: 7,
  subject_id: 2,
  subject_name: "Operating Systems",
  rec_type: "increase_study",
  title: "Add 4 h/week of Operating Systems study",
  rationale: "The model estimates roughly +3.6 marks.",
  steps: ["Add 4 extra sessions", "Log each session"],
  estimated_impact: 3.6,
  priority: 2,
  effort_minutes_per_week: 240,
  status: "active",
  helpful: null,
  created_at: "2026-10-02T10:00:00Z",
};

describe("RecommendationCard", () => {
  it("shows the model-estimated impact, or says when an action isn't modelled", () => {
    mockFetch(() => ({ status: 401 }));
    renderWithProviders(
      <>
        <RecommendationCard rec={base} />
        <RecommendationCard rec={{ ...base, id: 8, rec_type: "revise_topics", estimated_impact: null, title: "Revise Deadlocks" }} />
      </>,
    );
    expect(screen.getByText("≈ +3.6 marks")).toBeInTheDocument();
    expect(screen.getByText("not modelled")).toBeInTheDocument();
  });

  it("marks a recommendation done through the API", async () => {
    const calls: { url: string; body: unknown }[] = [];
    mockFetch((url, init) => {
      if (url.includes("/recommendations/7")) {
        calls.push({ url, body: JSON.parse(String(init?.body)) });
        return { status: 200, body: { ...base, status: "completed" } };
      }
      return { status: 401 };
    });
    renderWithProviders(<RecommendationCard rec={base} />);
    await userEvent.click(screen.getByRole("button", { name: /Mark done: Add 4 h\/week/ }));
    expect(calls).toEqual([{ url: "/api/v1/recommendations/7", body: { status: "completed" } }]);
    expect(await screen.findByText("Nice — marked as done")).toBeInTheDocument();
  });

  it("reveals the concrete steps on demand", async () => {
    mockFetch(() => ({ status: 401 }));
    renderWithProviders(<RecommendationCard rec={base} />);
    expect(screen.queryByText("Add 4 extra sessions")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /How/ }));
    expect(screen.getByText("Add 4 extra sessions")).toBeInTheDocument();
  });
});
