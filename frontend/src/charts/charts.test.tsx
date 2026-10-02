import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RiskBar } from "./RiskBar";
import { ScoreGauge } from "./ScoreGauge";
import { Waterfall } from "./Waterfall";

describe("ScoreGauge", () => {
  it("exposes the prediction, likely range and risk to assistive technology", () => {
    render(<ScoreGauge score={63.2} low={54.4} high={72.0} risk="medium" target={80} />);
    expect(screen.getByLabelText(/Predicted score 63 out of 100, likely between 54 and 72\. Risk medium/)).toBeInTheDocument();
    expect(screen.getByText("likely 54–72")).toBeInTheDocument();
  });
});

describe("Waterfall", () => {
  it("walks from the baseline through each contribution to the prediction", () => {
    render(
      <Waterfall
        base={56.8}
        total={42.9}
        steps={[
          { key: "internal_pct", label: "Internal marks", value: -4.7 },
          { key: "previous_sem_pct", label: "Previous semester", value: 1.4 },
        ]}
      />,
    );
    expect(screen.getByRole("table", { name: /How each factor moves the prediction/ })).toBeInTheDocument();
    expect(screen.getByText("Internal marks")).toBeInTheDocument();
    expect(screen.getByText("−4.7")).toBeInTheDocument();
    expect(screen.getByText("+1.4")).toBeInTheDocument();
    expect(screen.getByText("42.9")).toBeInTheDocument();
  });
});

describe("RiskBar", () => {
  it("summarises the distribution in text", () => {
    render(<RiskBar distribution={{ low: 6, medium: 21, high: 9 }} />);
    expect(screen.getByRole("img", { name: "Low 6, Medium 21, High 9" })).toBeInTheDocument();
    expect(screen.getByText("(25%)")).toBeInTheDocument();
  });
});
