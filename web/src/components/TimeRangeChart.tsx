import { useMemo } from "react";
import { axisLabel, escapeHtml, tooltipBase } from "../lib/chartBase";
import { fmtTime, shortName } from "../lib/format";
import { useChartTheme, useIsNarrow } from "../lib/theme";
import type { Team } from "../types";
import { Chart } from "./Chart";

type Api = {
  value: (i: number) => number;
  coord: (v: [number, number]) => [number, number];
  size: (v: [number, number]) => [number, number];
};

export function TimeRangeChart({ teams }: { teams: Team[] }) {
  const t = useChartTheme();
  const narrow = useIsNarrow();

  const option = useMemo(() => {
    const sorted = [...teams].sort((a, b) => a.p50_sec - b.p50_sec);
    const step = narrow ? 900 : 600;
    const lo = Math.floor(Math.min(...sorted.map((d) => d.p5_sec)) / step) * step;
    const hi = Math.ceil(Math.max(...sorted.map((d) => d.p95_sec)) / step) * step;
    return {
      animation: false,
      grid: { left: narrow ? 64 : 110, right: 16, top: 8, bottom: 28 },
      tooltip: {
        ...tooltipBase(t),
        formatter: ({ dataIndex }: { dataIndex: number }) => {
          const d = sorted[dataIndex];
          return `<div style="font-weight:600;margin-bottom:4px">${escapeHtml(d.team)}</div>` +
            `<div style="font-variant-numeric:tabular-nums">中央値 <b>${fmtTime(d.p50_sec)}</b></div>` +
            `<div style="color:${t.textSecondary};font-variant-numeric:tabular-nums">90%の範囲 ${fmtTime(d.p5_sec)} 〜 ${fmtTime(d.p95_sec)}</div>`;
        },
      },
      xAxis: {
        type: "value",
        min: lo,
        max: hi,
        interval: step,
        axisLabel: { ...axisLabel(t), formatter: (v: number) => fmtTime(v).replace(/:00$/, "") },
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
          type: "custom",
          data: sorted.map((d, i) => [i, d.p5_sec, d.p50_sec, d.p95_sec]),
          encode: { y: 0, x: [1, 2, 3] },
          renderItem: (_: unknown, api: Api) => {
            const y = api.value(0);
            const [x5, cy] = api.coord([api.value(1), y]);
            const [x50] = api.coord([api.value(2), y]);
            const [x95] = api.coord([api.value(3), y]);
            const h = Math.min(10, api.size([0, 1])[1] * 0.4);
            return {
              type: "group",
              children: [
                {
                  type: "rect",
                  shape: { x: x5, y: cy - h / 2, width: x95 - x5, height: h, r: h / 2 },
                  style: { fill: t.rangeBar },
                },
                {
                  type: "circle",
                  shape: { cx: x50, cy, r: 5 },
                  style: { fill: t.series1, stroke: t.surface, lineWidth: 2 },
                },
              ],
            };
          },
        },
      ],
    };
  }, [teams, t, narrow]);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-ink-2">
        <span className="flex items-center gap-1.5">
          <span className="block h-2.5 w-2.5 rounded-full" style={{ background: t.series1 }} />
          中央値
        </span>
        <span className="flex items-center gap-1.5">
          <span className="block h-2 w-6 rounded-full" style={{ background: t.rangeBar }} />
          20万回のうち中央90%が収まる範囲
        </span>
      </div>
      <Chart
        option={option}
        height={teams.length * 26 + 40}
        label="大学ごとの総合タイムの予測範囲"
        className="mt-2"
      />
    </div>
  );
}
