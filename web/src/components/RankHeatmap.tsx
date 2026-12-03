import { useMemo } from "react";
import { axisLabel, escapeHtml, tooltipBase } from "../lib/chartBase";
import { pct, shortName } from "../lib/format";
import { FONT, useChartTheme } from "../lib/theme";
import type { Team } from "../types";
import { Chart } from "./Chart";

/** Colors follow sqrt(p) so that 2–10% stays visible next to 30%+. */
export function RankHeatmap({ teams }: { teams: Team[] }) {
  const t = useChartTheme();
  const n = teams.length;

  const option = useMemo(() => {
    const data: [number, number, number, number][] = [];
    teams.forEach((team, y) =>
      team.rank_distribution.forEach((p, x) => data.push([x, y, Math.sqrt(p), p])),
    );
    return {
      animation: false,
      grid: { left: 64, right: 8, top: 28, bottom: 8 },
      tooltip: {
        ...tooltipBase(t),
        formatter: ({ value }: { value: [number, number, number, number] }) => {
          const team = teams[value[1]];
          return `<div style="font-weight:600">${escapeHtml(team.team)}</div>` +
            `<div>${value[0] + 1}位になる確率 <b style="font-variant-numeric:tabular-nums">${pct(value[3], 2)}</b></div>`;
        },
      },
      xAxis: {
        type: "category",
        position: "top",
        data: Array.from({ length: n }, (_, i) => `${i + 1}`),
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { ...axisLabel(t), interval: 0 },
        splitArea: { show: false },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: teams.map((d) => shortName(d.team)),
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { ...axisLabel(t, 12), color: t.text },
      },
      visualMap: {
        show: false,
        min: 0,
        max: 1,
        dimension: 2,
        inRange: { color: t.ramp },
      },
      series: [
        {
          type: "heatmap",
          data,
          itemStyle: { borderColor: t.surface, borderWidth: 2, borderRadius: 3 },
          emphasis: { itemStyle: { borderColor: t.text, borderWidth: 1 } },
          label: {
            show: true,
            // The light ramp darkens with p, the dark ramp lightens: pick ink per cell.
            formatter: ({ value }: { value: number[] }) => {
              if (value[3] < 0.05) return "";
              const lightCell = t.dark ? value[2] > 0.75 : value[2] <= 0.55;
              return `{${lightCell ? "dk" : "lt"}|${Math.round(value[3] * 100)}}`;
            },
            rich: {
              dk: { color: "#191919", fontSize: 10, fontFamily: FONT },
              lt: { color: "#ffffff", fontSize: 10, fontFamily: FONT },
            },
          },
        },
      ],
    };
  }, [teams, t, n]);

  const stops = [0, 0.01, 0.05, 0.1, 0.25, 0.5, 1];
  return (
    <div>
      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <div style={{ minWidth: 560 }}>
          <div className="mb-1 pl-16 text-xs text-ink-2">総合順位 →</div>
          <Chart
            option={option}
            height={n * 28 + 40}
            label="大学ごとの総合順位の確率分布ヒートマップ"
          />
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-ink-2">
        <span>確率</span>
        <div className="flex items-center gap-1" aria-hidden>
          {stops.map((p) => (
            <span key={p} className="flex flex-col items-center gap-0.5">
              <span
                className="block h-3 w-7 rounded-sm ring-1 ring-line"
                style={{ background: colorAt(t.ramp, Math.sqrt(p)) }}
              />
              <span className="tabular-nums">{p === 0 ? "0" : `${p * 100}%`}</span>
            </span>
          ))}
        </div>
        <span>数字は5%以上のマスだけ表示（単位：%）</span>
      </div>
    </div>
  );
}

function colorAt(ramp: string[], v: number): string {
  const pos = Math.min(1, Math.max(0, v)) * (ramp.length - 1);
  const i = Math.min(ramp.length - 2, Math.floor(pos));
  const f = pos - i;
  const a = hex(ramp[i]);
  const b = hex(ramp[i + 1]);
  const mix = a.map((c, k) => Math.round(c + (b[k] - c) * f));
  return `rgb(${mix.join(",")})`;
}

function hex(h: string): number[] {
  const s = h.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16));
}

