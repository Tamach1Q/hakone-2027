import { useMemo } from "react";
import { axisLabel, tooltipBase } from "../lib/chartBase";
import { fmtTime, num, pct } from "../lib/format";
import { useChartTheme, useIsNarrow } from "../lib/theme";
import type { Team } from "../types";
import { Chart } from "./Chart";

interface Props {
  teams: Team[];
  selected: string;
  onSelect: (team: string) => void;
}

export function TeamDetail({ teams, selected, onSelect }: Props) {
  const t = useChartTheme();
  const narrow = useIsNarrow();
  const team = teams.find((d) => d.team === selected) ?? teams[0];
  const position = teams.findIndex((d) => d.team === team.team) + 1;
  const mode = team.rank_distribution.indexOf(Math.max(...team.rank_distribution)) + 1;
  const top3 = team.rank_distribution.slice(0, 3).reduce((a, b) => a + b, 0);

  const option = useMemo(
    () => ({
      animationDuration: 300,
      grid: { left: 40, right: 8, top: 16, bottom: 28 },
      tooltip: {
        ...tooltipBase(t),
        trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: t.dark ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.04)" } },
        formatter: (params: { dataIndex: number; value: number }[]) =>
          `${params[0].dataIndex + 1}位 <b style="font-variant-numeric:tabular-nums">${pct(params[0].value, 2)}</b>`,
      },
      xAxis: {
        type: "category",
        data: team.rank_distribution.map((_, i) => `${i + 1}`),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: { ...axisLabel(t), interval: narrow ? 1 : 0 },
        name: "位",
        nameLocation: "end",
        nameGap: 4,
        nameTextStyle: axisLabel(t),
      },
      yAxis: {
        type: "value",
        splitNumber: 3,
        axisLabel: { ...axisLabel(t), formatter: (v: number) => `${Math.round(v * 100)}%` },
        splitLine: { lineStyle: { color: t.grid } },
      },
      series: [
        {
          type: "bar",
          barWidth: "70%",
          data: team.rank_distribution.map((p, i) => ({
            value: p,
            itemStyle: {
              color: i < 10 ? t.series1 : t.rangeBar,
              borderRadius: [4, 4, 0, 0],
            },
          })),
        },
      ],
    }),
    [team, t, narrow],
  );

  const tiles = [
    { label: "総合優勝", value: pct(team.win) },
    { label: "往路優勝", value: pct(team.first_day_win) },
    { label: "復路優勝", value: pct(team.second_day_win) },
    { label: "シード権", value: pct(team.seed) },
    { label: "3位以内", value: pct(top3) },
    { label: "期待順位", value: `${num(team.expected_rank, 1)}位` },
  ];

  return (
    <div>
      <label className="block">
        <span className="text-sm text-ink-2">大学を選ぶ</span>
        <select
          value={team.team}
          onChange={(e) => onSelect(e.target.value)}
          className="mt-1 block w-full rounded-xl bg-surface px-3 py-2.5 text-base font-semibold text-ink ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-accent sm:w-80"
        >
          {teams.map((d, i) => (
            <option key={d.team} value={d.team}>
              {i + 1}. {d.team}
            </option>
          ))}
        </select>
      </label>

      <div className="mt-5 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h3 className="text-2xl font-bold tracking-tight">{team.team}</h3>
        <span className="text-sm text-ink-2">
          期待順位で{position}番目 ・ 最も起こりやすい順位は{mode}位
        </span>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {tiles.map((s) => (
          <div key={s.label} className="rounded-xl bg-plane px-3 py-3 ring-1 ring-line">
            <dt className="text-xs text-ink-2">{s.label}</dt>
            <dd className="mt-1 text-xl font-bold">{s.value}</dd>
          </div>
        ))}
      </dl>

      <p className="mt-4 text-sm text-ink-2">
        予想総合タイム（中央値）<b className="font-semibold text-ink tabular-nums">{fmtTime(team.p50_sec)}</b>
        <span className="ml-2 tabular-nums">90%の範囲 {fmtTime(team.p5_sec)} 〜 {fmtTime(team.p95_sec)}</span>
      </p>

      <h4 className="mt-6 text-sm font-semibold">総合順位の分布</h4>
      <p className="text-xs text-ink-2">濃い棒がシード圏（10位以内）</p>
      <Chart option={option} height={220} label={`${team.team}の総合順位の確率分布`} className="mt-1" />
    </div>
  );
}
