import { useMemo, useState } from "react";
import { axisLabel, escapeHtml, tooltipBase } from "../lib/chartBase";
import { pct, shortName } from "../lib/format";
import { FONT, useChartTheme, useIsNarrow } from "../lib/theme";
import type { ProbabilityKey, Team } from "../types";
import { Chart } from "./Chart";
import { Segmented } from "./Segmented";

export const METRICS: { key: ProbabilityKey; label: string; note: string }[] = [
  { key: "win", label: "総合優勝", note: "10区間の合計タイムで1位になった割合" },
  { key: "first_day_win", label: "往路優勝", note: "1〜5区の合計で1位になった割合" },
  { key: "second_day_win", label: "復路優勝", note: "6〜10区の合計で1位になった割合" },
  { key: "seed", label: "シード権", note: "総合10位以内に入った割合" },
];

export function ProbabilityChart({ teams }: { teams: Team[] }) {
  const t = useChartTheme();
  const narrow = useIsNarrow();
  const [metric, setMetric] = useState<ProbabilityKey>("win");
  const current = METRICS.find((m) => m.key === metric)!;

  const option = useMemo(() => {
    const sorted = [...teams].sort((a, b) => b[metric] - a[metric]);
    const max = Math.max(...sorted.map((d) => d[metric]));
    return {
      animationDuration: 400,
      grid: { left: narrow ? 64 : 110, right: 56, top: 4, bottom: 24 },
      tooltip: {
        ...tooltipBase(t),
        trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: t.dark ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.04)" } },
        formatter: (params: { dataIndex: number }[]) => {
          const d = sorted[params[0].dataIndex];
          const row = (label: string, v: number, on: boolean) =>
            `<div style="display:flex;justify-content:space-between;gap:16px;${on ? "font-weight:600" : `color:${t.textSecondary}`}"><span>${label}</span><span style="font-variant-numeric:tabular-nums">${pct(v, 2)}</span></div>`;
          return `<div style="font-weight:600;margin-bottom:4px">${escapeHtml(d.team)}</div>` +
            METRICS.map((m) => row(m.label, d[m.key], m.key === metric)).join("");
        },
      },
      xAxis: {
        type: "value",
        max: metric === "seed" ? 1 : Math.min(1, Math.ceil(max * 10) / 10),
        splitNumber: 4,
        axisLabel: { ...axisLabel(t), formatter: (v: number) => `${Math.round(v * 100)}%` },
        splitLine: { lineStyle: { color: t.grid } },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: sorted.map((d) => (narrow ? shortName(d.team) : d.team)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: { ...axisLabel(t, 12), color: t.text },
      },
      series: [
        {
          type: "bar",
          data: sorted.map((d) => d[metric]),
          barWidth: "62%",
          itemStyle: { color: t.series1, borderRadius: [0, 4, 4, 0] },
          label: {
            show: true,
            position: "right",
            fontFamily: FONT,
            fontSize: 11,
            color: t.textSecondary,
            formatter: ({ value }: { value: number }) => pct(value, value < 0.01 ? 2 : 1),
          },
        },
      ],
    };
  }, [teams, metric, t, narrow]);

  return (
    <div>
      <Segmented
        label="表示する確率"
        options={METRICS.map((m) => ({ value: m.key, label: m.label }))}
        value={metric}
        onChange={setMetric}
      />
      <p className="mt-3 text-sm text-ink-2">{current.note}。高い順に並べています。</p>
      <Chart
        option={option}
        height={teams.length * 26 + 32}
        label={`${current.label}確率の大学別棒グラフ`}
        className="mt-2"
      />
    </div>
  );
}
