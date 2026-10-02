import type { RiskLevel } from "@/services/types";

export const pct = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "—" : `${value.toFixed(digits)}%`;

/** Probabilities never display as certainties: 0.9996 → ">99%", 0.002 → "<1%". */
export const prob = (value: number | null | undefined, digits = 0) => {
  if (value === null || value === undefined) return "—";
  if (value >= 0.995) return ">99%";
  if (value <= 0.005) return "<1%";
  return `${(value * 100).toFixed(digits)}%`;
};

export const num = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "—" : value.toFixed(digits);

export const signed = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? "—" : `${value > 0 ? "+" : value < 0 ? "−" : "±"}${Math.abs(value).toFixed(digits)}`;

export const hours = (minutes: number) => {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (!h) return `${m} min`;
  return m ? `${h} h ${m} min` : `${h} h`;
};

export const riskLabel: Record<RiskLevel, string> = { low: "Low", medium: "Medium", high: "High" };

const dateFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });
const dateYearFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });
const weekdayFmt = new Intl.DateTimeFormat("en-IN", { weekday: "short" });
const longWeekdayFmt = new Intl.DateTimeFormat("en-IN", { weekday: "long" });
const timeFmt = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit" });

/** Parse "YYYY-MM-DD" as a local calendar date (avoids UTC off-by-one). */
export function parseDay(value: string): Date {
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export const shortDate = (value: string) => dateFmt.format(value.length <= 10 ? parseDay(value) : new Date(value));
export const fullDate = (value: string) => dateYearFmt.format(value.length <= 10 ? parseDay(value) : new Date(value));
export const weekday = (value: string) => weekdayFmt.format(parseDay(value));
export const longWeekday = (value: string) => longWeekdayFmt.format(parseDay(value));
export const clock = (value: string) => timeFmt.format(new Date(value));

export function relativeTime(value: string): string {
  const diff = Date.now() - new Date(value).getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hoursAgo = Math.round(minutes / 60);
  if (hoursAgo < 24) return `${hoursAgo} h ago`;
  const days = Math.round(hoursAgo / 24);
  if (days < 7) return `${days} day${days === 1 ? "" : "s"} ago`;
  return shortDate(value);
}

export function isoDay(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function greeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export const CATEGORY_LABEL: Record<string, string> = {
  theory: "Theory",
  programming: "Programming",
  mathematical: "Mathematical",
};
