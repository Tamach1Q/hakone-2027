import { FONT, type ChartTheme } from "./theme";

export function tooltipBase(t: ChartTheme) {
  return {
    backgroundColor: t.dark ? "#262626" : "#ffffff",
    borderColor: t.dark ? "rgba(255,255,255,0.12)" : "rgba(11,11,11,0.10)",
    borderWidth: 1,
    padding: [8, 10],
    textStyle: { color: t.text, fontFamily: FONT, fontSize: 12 },
    extraCssText: "border-radius:8px;box-shadow:0 4px 16px rgba(0,0,0,0.12);",
    confine: true,
  };
}

export function axisLabel(t: ChartTheme, size = 11) {
  return { color: t.textSecondary, fontFamily: FONT, fontSize: size };
}

export const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
