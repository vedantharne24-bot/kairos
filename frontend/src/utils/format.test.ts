import { describe, expect, it } from "vitest";
import { hours, isoDay, parseDay, pct, prob, signed } from "./format";

describe("format helpers", () => {
  it("never presents a probability as a certainty", () => {
    expect(prob(0.9996)).toBe(">99%");
    expect(prob(0.002)).toBe("<1%");
    expect(prob(0.713)).toBe("71%");
    expect(prob(null)).toBe("—");
  });

  it("formats signed deltas with a true minus sign", () => {
    expect(signed(3.24)).toBe("+3.2");
    expect(signed(-1.06)).toBe("−1.1");
    expect(signed(0)).toBe("±0.0");
  });

  it("formats durations and percentages", () => {
    expect(hours(45)).toBe("45 min");
    expect(hours(60)).toBe("1 h");
    expect(hours(135)).toBe("2 h 15 min");
    expect(pct(68.66)).toBe("69%");
    expect(pct(undefined)).toBe("—");
  });

  it("parses calendar days without a UTC off-by-one", () => {
    const day = parseDay("2026-10-02");
    expect(day.getDate()).toBe(2);
    expect(isoDay(day)).toBe("2026-10-02");
  });
});
