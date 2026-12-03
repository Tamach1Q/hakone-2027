import { useMemo, useState } from "react";
import { axisLabel, tooltipBase } from "../lib/chartBase";
import { num } from "../lib/format";
import { FONT, useChartTheme } from "../lib/theme";
import type { ValidationRow } from "../types";
import { Chart } from "./Chart";
import { Segmented } from "./Segmented";

type MetricKey = "legs_hit" | "runners_hit" | "mountain_hit" | "spearman";

const METRICS: { key: MetricKey; label: string; unit: string; max: number; digits: number; note: string }[] = [
  { key: "legs_hit", label: "区間まで的中", unit: "/10区間", max: 10, digits: 1, note: "選手と区間の両方が実際のオーダーと一致した数（1校あたり平均）" },
  { key: "runners_hit", label: "出走者の的中", unit: "/10人", max: 10, digits: 1, note: "区間は問わず、走る10人が当たった数（1校あたり平均）" },
  { key: "mountain_hit", label: "山の的中", unit: "/2区間", max: 2, digits: 2, note: "5区・6区の起用が当たった数（1校あたり平均）" },
  { key: "spearman", label: "順位の相関", unit: "", max: 1, digits: 2, note: "予想タイムの順と実際の順位の相関（1に近いほど良い）" },
];

interface Props {
  rows: ValidationRow[];
  model: string;
  baseline: string;
}

export function Accuracy({ rows, model, baseline }: Props) {
  const t = useChartTheme();
  const [metric, setMetric] = useState<MetricKey>("legs_hit");
  const m = METRICS.find((d) => d.key === metric)!;
  const names = { [baseline]: "タイム順に並べるだけ", [model]: `区間配置モデル（${model}）` };
  const years = [...new Set(rows.map((r) => r.year))].sort();
  const pick = (name: string) => years.map((y) => rows.find((r) => r.year === y && r.model === name));

  const average = (name: string, key: MetricKey) => {
    const r = rows.filter((d) => d.model === name && d[key] != null);
    const w = r.reduce((s, d) => s + d.teams, 0);
    return w ? r.reduce((s, d) => s + d[key] * d.teams, 0) / w : NaN;
  };

  const option = useMemo(() => {
    const series = [baseline, model].map((name, i) => ({
      name: names[name],
      type: "bar",
      barGap: "12%",
      barWidth: "30%",
      data: pick(name).map((r) => r?.[metric] ?? null),
      itemStyle: { color: i === 0 ? t.series2 : t.series1, borderRadius: [4, 4, 0, 0] },
      label: {
        show: true,
        position: "top",
        fontFamily: FONT,
        fontSize: 10,
        color: t.textSecondary,
        formatter: ({ value }: { value: number }) => num(value, m.digits),
      },
    }));
    return {
      animationDuration: 300,
      legend: { show: false },
      grid: { left: 36, right: 8, top: 20, bottom: 28 },
      tooltip: {
        ...tooltipBase(t),
        trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: t.dark ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.04)" } },
        valueFormatter: (v: number) => `${num(v, m.digits)}${m.unit}`,
      },
      xAxis: {
        type: "category",
        data: years.map((y) => `${y}年`),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: axisLabel(t),
      },
      yAxis: {
        type: "value",
        min: 0,
        max: m.key === "spearman" ? 1 : undefined,
        splitNumber: 4,
        axisLabel: axisLabel(t),
        splitLine: { lineStyle: { color: t.grid } },
      },
      series,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, metric, t]);

  if (!rows.length) return <p className="text-sm text-ink-2">検証結果は含まれていません。</p>;

  return (
    <div>
      <Segmented
        label="精度の指標"
        options={METRICS.map((d) => ({ value: d.key, label: d.label }))}
        value={metric}
        onChange={setMetric}
      />
      <p className="mt-3 text-sm text-ink-2">{m.note}。</p>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-2">
        {[baseline, model].map((name, i) => (
          <span key={name} className="flex items-center gap-1.5">
            <span className="block h-2.5 w-2.5 rounded-sm" style={{ background: i === 0 ? t.series2 : t.series1 }} />
            {names[name]}
          </span>
        ))}
      </div>
      <Chart option={option} height={240} label={`${m.label}の年度別比較`} className="mt-1" />

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[420px] text-sm">
          <caption className="sr-only">2023〜2026年の平均（評価校数で加重）</caption>
          <thead>
            <tr className="text-ink-2">
              <th scope="col" className="py-1.5 text-left font-normal">4年間の平均</th>
              {METRICS.map((d) => (
                <th key={d.key} scope="col" className="py-1.5 text-right font-normal whitespace-nowrap">{d.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[baseline, model].map((name) => (
              <tr key={name} className="border-t border-line">
                <th scope="row" className="py-2 text-left font-medium">{names[name]}</th>
                {METRICS.map((d) => (
                  <td key={d.key} className="py-2 text-right tabular-nums">
                    {num(average(name, d.key), d.digits)}
                    <span className="text-xs text-ink-2">{d.unit}</span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
