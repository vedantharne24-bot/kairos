import { useMemo } from "react";
import { useTheme } from "@/context/ThemeContext";

export interface ChartColors {
  ink: string;
  muted: string;
  faint: string;
  line: string;
  lineStrong: string;
  surface: string;
  surface2: string;
  signal: string;
  signalLine: string;
  signalSoft: string;
  ember: string;
  amber: string;
  ice: string;
  risk: { low: string; medium: string; high: string };
  series: string[];
}

const read = (style: CSSStyleDeclaration, name: string, fallback: string) => style.getPropertyValue(name).trim() || fallback;

/** Resolves the design tokens to concrete colours for SVG/Recharts (re-evaluated on theme change). */
export function useChartColors(): ChartColors {
  const { theme } = useTheme();
  return useMemo(() => {
    const style = getComputedStyle(document.documentElement);
    const signalLine = read(style, "--k-signal-line", "#4f6b00");
    const ember = read(style, "--k-ember", "#d4442a");
    const amber = read(style, "--k-amber", "#b06800");
    const ice = read(style, "--k-ice", "#19709f");
    const muted = read(style, "--k-muted", "#575e51");
    return {
      ink: read(style, "--k-ink", "#141612"),
      muted,
      faint: read(style, "--k-faint", "#858b7f"),
      line: read(style, "--k-line", "rgba(0,0,0,.08)"),
      lineStrong: read(style, "--k-line-strong", "rgba(0,0,0,.16)"),
      surface: read(style, "--k-surface", "#fff"),
      surface2: read(style, "--k-surface-2", "#f6f4ee"),
      signal: read(style, "--k-signal", "#cdf03a"),
      signalLine,
      signalSoft: read(style, "--k-signal-soft", "rgba(150,196,10,.16)"),
      ember,
      amber,
      ice,
      risk: { low: signalLine, medium: amber, high: ember },
      series: [signalLine, ice, amber, ember, muted, theme === "dark" ? "#c9a7ff" : "#7b4fc4"],
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme]);
}
