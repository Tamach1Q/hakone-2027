import { useEffect, useState } from "react";

/** Chart colors per mode, from the validated reference palette (dataviz skill). */
export interface ChartTheme {
  dark: boolean;
  surface: string;
  text: string;
  textSecondary: string;
  grid: string;
  axis: string;
  series1: string;
  series2: string;
  /** sequential blue, light -> dark */
  ramp: string[];
  rangeBar: string;
}

const light: ChartTheme = {
  dark: false,
  surface: "#ffffff",
  text: "#191919",
  textSecondary: "#666666",
  grid: "#e7e7e7",
  axis: "#c2c2c2",
  series1: "#257de0",
  series2: "#f47230",
  ramp: ["#f4f8fd", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"],
  rangeBar: "#9dc8f7",
};

const dark: ChartTheme = {
  dark: true,
  surface: "#191919",
  text: "#efefef",
  textSecondary: "#9c9c9c",
  grid: "#303030",
  axis: "#474747",
  series1: "#338ced",
  series2: "#e76624",
  ramp: ["#1f2329", "#0e3d7e", "#0f4a96", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#b6d5f8"],
  rangeBar: "#1b64be",
};

const query = "(prefers-color-scheme: dark)";

export function useChartTheme(): ChartTheme {
  const [isDark, setDark] = useState(() => window.matchMedia?.(query).matches ?? false);
  useEffect(() => {
    const mq = window.matchMedia?.(query);
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setDark(e.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return isDark ? dark : light;
}

export function useIsNarrow(breakpoint = 640): boolean {
  const q = `(max-width: ${breakpoint - 1}px)`;
  const [narrow, setNarrow] = useState(() => window.matchMedia?.(q).matches ?? false);
  useEffect(() => {
    const mq = window.matchMedia?.(q);
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setNarrow(e.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [q]);
  return narrow;
}

export const FONT =
  'system-ui, -apple-system, "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans JP", "Segoe UI", sans-serif';
