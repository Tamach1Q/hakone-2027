import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { axisLabel, escapeHtml, tooltipBase } from "../lib/chartBase";
import {
  aggregate, decodeState, encodeState, headToHead, loadSamples,
  type Adjustment, type Condition, type Samples,
} from "../lib/explorer";
import { fmtTime, num, pct, shortName } from "../lib/format";
import { FONT, useChartTheme, useIsNarrow } from "../lib/theme";
import type { ExplorerMeta, ProbabilityKey } from "../types";
import { Chart } from "./Chart";
import { METRICS } from "./ProbabilityChart";
import { Segmented } from "./Segmented";

const SELECT =
  "rounded-lg bg-surface px-2.5 py-2 text-sm text-ink ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-accent";
const CARD = "rounded-2xl bg-plane p-4 ring-1 ring-line";
const LEGS = Array.from({ length: 10 }, (_, i) => i + 1);
const legLabel = (leg: number) => (leg === 5 ? "往路（5区）" : leg === 10 ? "総合（10区）" : `${leg}区終了`);
const FEW = 300;

interface Props {
  meta: ExplorerMeta;
  /** published 200k-race total, for the note */
  simulations: number | null;
}

export function Explorer({ meta, simulations }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [samples, setSamples] = useState<Samples | null>(null);
  const [error, setError] = useState<string | null>(null);
  const initial = useMemo(() => {
    const text = new URLSearchParams(location.search).get("ex");
    return (text && decodeState(text, meta.teams.length)) || { adjustments: [], conditions: [], pair: [0, 1] as [number, number] };
  }, [meta.teams.length]);
  const [adjustments, setAdjustments] = useState<Adjustment[]>(initial.adjustments);
  const [conditions, setConditions] = useState<Condition[]>(initial.conditions);
  const [pair, setPair] = useState<[number, number]>(initial.pair);
  const [metric, setMetric] = useState<ProbabilityKey>("win");
  const [copied, setCopied] = useState(false);

  // Load the samples only when the section comes near the screen (saves mobile data).
  useEffect(() => {
    const el = box.current;
    if (!el || samples) return;
    let started = false;
    const start = () => {
      if (started) return;
      started = true;
      loadSamples(meta, import.meta.env.BASE_URL).then(setSamples).catch((e: Error) => setError(e.message));
    };
    if (!("IntersectionObserver" in window) || location.search.includes("ex=")) return start();
    const io = new IntersectionObserver((es) => es.some((e) => e.isIntersecting) && start(), { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [meta, samples]);

  const adj = useDeferredValue(adjustments);
  const cond = useDeferredValue(conditions);
  const base = useMemo(() => (samples ? aggregate(samples, [], []) : null), [samples]);
  const now = useMemo(() => (samples ? aggregate(samples, adj, cond) : null), [samples, adj, cond]);
  const h2h = useMemo(
    () => (samples ? headToHead(samples, pair[0], pair[1], adj, cond) : null),
    [samples, pair, adj, cond],
  );
  const busy = adj !== adjustments || cond !== conditions;
  const dirty = adjustments.some((a) => a.perLeg !== 0) || conditions.length > 0;

  const teams = meta.teams;
  const topBy = (key: ProbabilityKey) =>
    base ? [...teams.keys()].sort((a, b) => base.teams[b][key] - base.teams[a][key]) : [...teams.keys()];

  const addAdjustment = () => {
    const used = new Set(adjustments.map((a) => a.team));
    const next = topBy("win").find((t) => !used.has(t)) ?? 0;
    setAdjustments([...adjustments, { team: next, perLeg: -10 }]);
  };
  const addCondition = (c?: Condition) => {
    setConditions([...conditions, c ?? { team: topBy("win")[0], leg: 5, op: "top", rank: 3 }]);
  };
  const reset = () => { setAdjustments([]); setConditions([]); };
  const share = async () => {
    const url = new URL(location.href);
    url.hash = "explore";
    url.searchParams.set("ex", encodeState({ adjustments, conditions, pair }));
    history.replaceState(null, "", url);
    try {
      await navigator.clipboard.writeText(url.toString());
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch { /* address bar already holds the link */ }
  };
  const download = () => {
    if (!now || !base) return;
    const head = ["大学", ...METRICS.flatMap((m) => [`${m.label}`, `${m.label}（基準）`]), "期待順位", "期待順位（基準）"];
    const rows = teams.map((name, t) => [
      name,
      ...METRICS.flatMap((m) => [now.teams[t][m.key].toFixed(4), base.teams[t][m.key].toFixed(4)]),
      now.teams[t].expected_rank.toFixed(2), base.teams[t].expected_rank.toFixed(2),
    ]);
    const note = `# 条件に合うレース ${now.matched}/${samples?.races}; もしも: ${adjustments.map((a) => `${teams[a.team]} ${a.perLeg}秒/区間`).join(", ") || "なし"}; 条件: ${conditions.map((c) => `${teams[c.team]} ${legLabel(c.leg)} ${c.rank}位${c.op === "top" ? "以内" : "以下"}`).join(" かつ ") || "なし"}`;
    const csv = [note, head.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "hakone2027_explorer.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div ref={box}>
      {!samples && (
        <p className="rounded-2xl bg-plane p-6 text-center text-sm text-ink-2 ring-1 ring-line">
          {error ? `シミュレーション結果を読み込めませんでした（${error}）` : `シミュレーション結果（${num(meta.races)}レース分）を読み込み中…`}
        </p>
      )}
      {samples && base && now && h2h && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
          <div className="space-y-4">
            <div className={CARD}>
              <h3 className="font-semibold">もしも：タイムを動かす</h3>
              <p className="mt-1 text-xs leading-relaxed text-ink-2">
                その大学の全10区間を、1区間あたり指定した秒数だけ速く（マイナス）／遅く（プラス）します。
              </p>
              <ul className="mt-3 space-y-3">
                {adjustments.map((a, i) => (
                  <li key={i} className="rounded-xl bg-surface p-3 ring-1 ring-line">
                    <div className="flex items-center gap-2">
                      <select aria-label="動かす大学" className={`${SELECT} min-w-0 flex-1`} value={a.team}
                        onChange={(e) => setAdjustments(adjustments.map((x, j) => (j === i ? { ...x, team: Number(e.target.value) } : x)))}>
                        {teams.map((name, t) => <option key={name} value={t}>{name}</option>)}
                      </select>
                      <RemoveButton label="この補正を削除" onClick={() => setAdjustments(adjustments.filter((_, j) => j !== i))} />
                    </div>
                    <input type="range" min={-60} max={60} step={5} value={a.perLeg} aria-label="1区間あたりの秒数"
                      className="mt-3 w-full accent-[var(--color-accent)]"
                      onChange={(e) => setAdjustments(adjustments.map((x, j) => (j === i ? { ...x, perLeg: Number(e.target.value) } : x)))} />
                    <p className="mt-1 flex justify-between text-xs tabular-nums text-ink-2">
                      <span>速く</span>
                      <span className="font-semibold text-ink">
                        {a.perLeg > 0 ? "+" : ""}{a.perLeg}秒/区間（10区間で{a.perLeg < 0 ? "−" : "+"}{fmtTime(Math.abs(a.perLeg) * 10)}）
                      </span>
                      <span>遅く</span>
                    </p>
                  </li>
                ))}
              </ul>
              <AddButton onClick={addAdjustment}>大学を追加</AddButton>
            </div>

            <div className={CARD}>
              <h3 className="font-semibold">条件で絞る</h3>
              <p className="mt-1 text-xs leading-relaxed text-ink-2">
                条件に合うレースだけを数え直します。複数の条件は「かつ」でつながります。
              </p>
              <ul className="mt-3 space-y-3">
                {conditions.map((c, i) => {
                  const set = (patch: Partial<Condition>) => setConditions(conditions.map((x, j) => (j === i ? { ...x, ...patch } : x)));
                  return (
                    <li key={i} className="rounded-xl bg-surface p-3 ring-1 ring-line">
                      <div className="flex items-center gap-2">
                        <select aria-label="条件の大学" className={`${SELECT} min-w-0 flex-1`} value={c.team} onChange={(e) => set({ team: Number(e.target.value) })}>
                          {teams.map((name, t) => <option key={name} value={t}>{name}</option>)}
                        </select>
                        <RemoveButton label="この条件を削除" onClick={() => setConditions(conditions.filter((_, j) => j !== i))} />
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                        <span className="text-ink-2">が</span>
                        <select aria-label="地点" className={SELECT} value={c.leg} onChange={(e) => set({ leg: Number(e.target.value) })}>
                          {LEGS.map((l) => <option key={l} value={l}>{legLabel(l)}</option>)}
                        </select>
                        <span className="text-ink-2">で</span>
                        <select aria-label="順位" className={SELECT} value={c.rank} onChange={(e) => set({ rank: Number(e.target.value) })}>
                          {teams.map((_, k) => <option key={k} value={k + 1}>{k + 1}位</option>)}
                        </select>
                        <select aria-label="以内か以下か" className={SELECT} value={c.op} onChange={(e) => set({ op: e.target.value as Condition["op"] })}>
                          <option value="top">以内</option>
                          <option value="bottom">以下</option>
                        </select>
                      </div>
                    </li>
                  );
                })}
              </ul>
              <AddButton onClick={() => addCondition()}>条件を追加</AddButton>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {topBy("first_day_win").slice(0, 3).map((t) => (
                  <button key={t} type="button" onClick={() => addCondition({ team: t, leg: 5, op: "top", rank: 1 })}
                    className="rounded-full bg-surface px-3 py-1 text-xs text-ink-2 ring-1 ring-line hover:text-ink">
                    例：{shortName(teams[t])}が往路優勝
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={reset} disabled={!dirty}
                className="rounded-lg px-3 py-2 text-sm ring-1 ring-line hover:bg-plane disabled:opacity-40">リセット</button>
              <button type="button" onClick={share}
                className="rounded-lg px-3 py-2 text-sm ring-1 ring-line hover:bg-plane">{copied ? "コピーしました" : "この設定のURLをコピー"}</button>
              <button type="button" onClick={download}
                className="rounded-lg px-3 py-2 text-sm ring-1 ring-line hover:bg-plane">CSVで保存</button>
            </div>
          </div>

          <div className={`min-w-0 space-y-5 transition-opacity ${busy ? "opacity-60" : ""}`}>
            <Matched matched={now.matched} races={samples.races} filtered={conditions.length > 0} />
            {now.matched > 0 && (
              <>
                <Segmented label="表示する確率" options={METRICS.map((m) => ({ value: m.key, label: m.label }))} value={metric} onChange={setMetric} />
                <CompareChart teams={teams} now={now.teams.map((x) => x[metric])} base={base.teams.map((x) => x[metric])} label={METRICS.find((m) => m.key === metric)!.label} />
                <ChangeTable teams={teams} now={now.teams} base={base.teams} metric={metric} />
              </>
            )}
            <HeadToHeadCard teams={teams} pair={pair} setPair={setPair} result={h2h} />
            <p className="text-xs leading-relaxed text-ink-2">
              ここでの計算は、{simulations ? `${num(simulations / 10000)}万回` : "全"}のシミュレーションから取り出した{num(samples.races)}レース分を使っています。
              「基準」は動かす前の同じ{num(samples.races)}レースの値なので、上の章の数字と小数点以下で少しずれることがあります。
              「もしも」は大学全体のタイムを一律に動かすだけで、オーダーの変化は表しません。
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" aria-label={label} onClick={onClick}
      className="grid size-8 shrink-0 place-items-center rounded-lg text-ink-2 ring-1 ring-line hover:bg-plane hover:text-ink">×</button>
  );
}

function AddButton({ onClick, children }: { onClick: () => void; children: string }) {
  return (
    <button type="button" onClick={onClick}
      className="mt-3 w-full rounded-xl border border-dashed border-line px-3 py-2 text-sm text-accent hover:bg-surface">
      ＋ {children}
    </button>
  );
}

function Matched({ matched, races, filtered }: { matched: number; races: number; filtered: boolean }) {
  if (!filtered) {
    return <p className="text-sm text-ink-2">全{num(races)}レースで集計しています。条件を加えると、その世界線だけを数え直します。</p>;
  }
  const share = matched / races;
  return (
    <div className={`rounded-xl px-4 py-3 text-sm ring-1 ${matched < FEW ? "bg-amber-50 text-amber-900 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-200 dark:ring-amber-900" : "bg-plane ring-line"}`}>
      条件に合うレース <b className="tabular-nums">{num(matched)}</b> 回／{num(races)}回（{pct(share)}）
      {matched === 0 && <span className="block text-xs">この条件を満たすレースは一度もありませんでした。条件をゆるめてください。</span>}
      {matched > 0 && matched < FEW && <span className="block text-xs">回数が少ないので、確率のぶれが大きくなります。</span>}
    </div>
  );
}

function CompareChart({ teams, now, base, label }: { teams: string[]; now: number[]; base: number[]; label: string }) {
  const t = useChartTheme();
  const narrow = useIsNarrow();
  const option = useMemo(() => {
    const order = [...teams.keys()].sort((a, b) => now[b] - now[a] || base[b] - base[a]);
    const max = Math.max(...order.map((i) => Math.max(now[i], base[i])));
    return {
      animationDuration: 250,
      grid: { left: narrow ? 64 : 110, right: 56, top: 24, bottom: 24 },
      legend: { top: 0, right: 0, itemWidth: 12, itemHeight: 8, textStyle: axisLabel(t), data: ["いま", "基準"] },
      tooltip: {
        ...tooltipBase(t), trigger: "axis",
        axisPointer: { type: "shadow", shadowStyle: { color: t.dark ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.04)" } },
        formatter: (p: { dataIndex: number }[]) => {
          const i = order[p[0].dataIndex];
          const d = (now[i] - base[i]) * 100;
          return `<div style="font-weight:600;margin-bottom:4px">${escapeHtml(teams[i])}</div>` +
            `<div>いま <b style="font-variant-numeric:tabular-nums">${pct(now[i], 2)}</b></div>` +
            `<div style="color:${t.textSecondary}">基準 ${pct(base[i], 2)}（${d >= 0 ? "+" : ""}${d.toFixed(1)}pt）</div>`;
        },
      },
      xAxis: {
        type: "value", max: Math.min(1, Math.ceil(max * 10) / 10 || 0.1), splitNumber: 4,
        axisLabel: { ...axisLabel(t), formatter: (v: number) => `${Math.round(v * 100)}%` },
        splitLine: { lineStyle: { color: t.grid } },
      },
      yAxis: {
        type: "category", inverse: true, data: order.map((i) => (narrow ? shortName(teams[i]) : teams[i])),
        axisTick: { show: false }, axisLine: { lineStyle: { color: t.axis } }, axisLabel: { ...axisLabel(t, 12), color: t.text },
      },
      series: [
        {
          name: "いま", type: "bar", data: order.map((i) => now[i]), barWidth: "62%",
          itemStyle: { color: t.series1, borderRadius: [0, 4, 4, 0] },
          z: 2,
        },
        {
          name: "基準", type: "scatter", data: order.map((i) => base[i]), symbol: "rect", symbolSize: [3, 18],
          itemStyle: { color: t.text, opacity: 0.75 }, z: 3, tooltip: { show: false },
        },
        {
          // value label placed past whichever is longer (bar or baseline mark), so they never overlap
          type: "scatter", silent: true, symbolSize: 0, tooltip: { show: false }, z: 4,
          data: order.map((i) => ({ value: Math.max(now[i], base[i]), shown: now[i] })),
          label: { show: true, position: "right", distance: 6, fontFamily: FONT, fontSize: 11, color: t.textSecondary,
            formatter: ({ data }: { data: { shown: number } }) => pct(data.shown, data.shown < 0.01 && data.shown > 0 ? 2 : 1) },
        },
      ],
    };
  }, [teams, now, base, t, narrow]);
  return <Chart option={option} height={teams.length * 26 + 56} label={`${label}確率：いまの設定と基準の比較`} />;
}

function ChangeTable({ teams, now, base, metric }: {
  teams: string[]; now: { [k in ProbabilityKey]: number }[] & { expected_rank: number }[];
  base: { [k in ProbabilityKey]: number }[] & { expected_rank: number }[]; metric: ProbabilityKey;
}) {
  const rows = [...teams.keys()]
    .map((i) => ({ i, d: now[i][metric] - base[i][metric] }))
    .filter((r) => Math.abs(r.d) >= 0.0005)
    .sort((a, b) => Math.abs(b.d) - Math.abs(a.d))
    .slice(0, 8);
  if (!rows.length) return null;
  return (
    <div>
      <h4 className="text-sm font-semibold">大きく動いた大学</h4>
      <table className="mt-2 w-full text-sm tabular-nums">
        <thead>
          <tr className="text-xs text-ink-2">
            <th className="py-1 text-left font-normal">大学</th>
            <th className="py-1 text-right font-normal">基準</th>
            <th className="py-1 text-right font-normal">いま</th>
            <th className="py-1 text-right font-normal">差</th>
            <th className="py-1 text-right font-normal">期待順位</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ i, d }) => (
            <tr key={i} className="border-t border-line">
              <td className="py-1.5">{teams[i]}</td>
              <td className="py-1.5 text-right text-ink-2">{pct(base[i][metric])}</td>
              <td className="py-1.5 text-right font-semibold">{pct(now[i][metric])}</td>
              <td className={`py-1.5 text-right ${d > 0 ? "text-accent" : "text-[#e76624]"}`}>{d > 0 ? "+" : "−"}{Math.abs(d * 100).toFixed(1)}pt</td>
              <td className="py-1.5 text-right text-ink-2">{num(base[i].expected_rank, 1)} → {num(now[i].expected_rank, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HeadToHeadCard({ teams, pair, setPair, result }: {
  teams: string[]; pair: [number, number]; setPair: (p: [number, number]) => void;
  result: ReturnType<typeof headToHead>;
}) {
  const t = useChartTheme();
  const [a, b] = pair;
  const option = useMemo(() => {
    // Range from the 1st–99th percentile, rounded to whole steps, so the tails don't pile into an edge bar.
    const sorted = Float64Array.from(result.diffs).sort();
    const q = (p: number) => (sorted.length ? sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))] : 0);
    const span = Math.max(Math.abs(q(0.01)), Math.abs(q(0.99)), 60);
    const step = [10, 15, 20, 30, 60, 90, 120].find((s) => span / s <= 20) ?? 180;
    const half = Math.ceil(span / step);
    const lo = -half * step;
    const bins = Array.from({ length: half * 2 }, (_, k) => lo + k * step);
    const counts = new Array(bins.length).fill(0);
    for (const d of result.diffs) {
      const k = Math.min(bins.length - 1, Math.max(0, Math.floor((d - lo) / step)));
      counts[k]++;
    }
    const n = Math.max(result.diffs.length, 1);
    return {
      animationDuration: 250,
      grid: { left: 36, right: 8, top: 8, bottom: 40 },
      tooltip: {
        ...tooltipBase(t), trigger: "axis",
        formatter: (p: { dataIndex: number; value: number }[]) => {
          const s = bins[p[0].dataIndex];
          const who = s + step <= 0 ? `${teams[b]}が先着` : s >= 0 ? `${teams[a]}が先着` : "ほぼ同着";
          return `${escapeHtml(who)}<br/>差 ${fmtTime(Math.abs(s))}〜${fmtTime(Math.abs(s + step))}：<b>${pct(p[0].value, 1)}</b>`;
        },
      },
      xAxis: {
        type: "category", data: bins.map((s) => s), axisTick: { show: false },
        axisLine: { lineStyle: { color: t.axis } },
        axisLabel: { ...axisLabel(t), interval: (k: number) => (k - half) % Math.max(1, Math.ceil(half / 2)) === 0, formatter: (v: string) => `${Number(v) > 0 ? "+" : Number(v) < 0 ? "−" : "±"}${fmtTime(Math.abs(Number(v)))}` },
        name: `← ${shortName(teams[b])}が速い　　${shortName(teams[a])}が速い →`, nameLocation: "middle", nameGap: 26, nameTextStyle: axisLabel(t),
      },
      yAxis: { type: "value", show: false },
      series: [{
        type: "bar", barCategoryGap: "8%",
        data: counts.map((c, k) => ({ value: c / n, itemStyle: { color: bins[k] >= 0 ? t.series1 : t.series2 } })),
      }],
    };
  }, [result, teams, a, b, t]);

  return (
    <div className="rounded-2xl p-4 ring-1 ring-line">
      <h3 className="font-semibold">直接対決</h3>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <select aria-label="大学A" className={SELECT} value={a} onChange={(e) => setPair([Number(e.target.value), b])}>
          {teams.map((name, i) => <option key={name} value={i} disabled={i === b}>{name}</option>)}
        </select>
        <button type="button" aria-label="入れ替え" onClick={() => setPair([b, a])}
          className="rounded-lg px-2 py-2 text-sm ring-1 ring-line hover:bg-plane">⇄</button>
        <select aria-label="大学B" className={SELECT} value={b} onChange={(e) => setPair([a, Number(e.target.value)])}>
          {teams.map((name, i) => <option key={name} value={i} disabled={i === a}>{name}</option>)}
        </select>
      </div>
      {result.matched === 0 ? (
        <p className="mt-3 text-sm text-ink-2">条件に合うレースがありません。</p>
      ) : (
        <>
          <p className="mt-3 text-sm">
            <b>{teams[a]}</b> が <b>{teams[b]}</b> より先にゴールする確率
            <span className="ml-2 text-3xl font-bold tracking-tight tabular-nums">{pct(result.total)}</span>
          </p>
          <dl className="mt-2 grid grid-cols-2 gap-2 text-sm tabular-nums sm:max-w-xs">
            <div className="rounded-lg bg-plane px-3 py-2"><dt className="text-xs text-ink-2">往路で先着</dt><dd className="font-semibold">{pct(result.firstDay)}</dd></div>
            <div className="rounded-lg bg-plane px-3 py-2"><dt className="text-xs text-ink-2">復路タイムで上回る</dt><dd className="font-semibold">{pct(result.secondDay)}</dd></div>
          </dl>
          <Chart option={option} height={180} label={`${teams[a]}と${teams[b]}の総合タイム差の分布`} className="mt-3" />
        </>
      )}
    </div>
  );
}
