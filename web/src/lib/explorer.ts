/**
 * In-browser re-aggregation of simulated races (university x leg times).
 *
 * samples.bin: int16 little-endian seconds relative to each leg's median,
 * ordered race -> university (same order as forecast.teams) -> leg.
 * Nothing here is runner-level: one row is one university's leg time in one race.
 */
import type { ExplorerMeta } from "../types";

export interface Samples {
  races: number;
  teams: string[];
  legs: number;
  /** cumulative time after each leg: [(race * T + team) * L + leg] */
  cum: Float64Array;
}

export async function loadSamples(meta: ExplorerMeta, base: string): Promise<Samples> {
  const res = await fetch(`${base}data/${meta.file}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const buf = await res.arrayBuffer();
  const T = meta.teams.length;
  const L = meta.legs;
  const expected = meta.races * T * L;
  const view = new DataView(buf);
  if (buf.byteLength !== expected * 2) throw new Error("サンプルの大きさが一致しません");
  const cum = new Float64Array(expected);
  for (let i = 0; i < meta.races * T; i++) {
    // Whole-second samples can tie; a fixed sub-millisecond jitter per race and
    // university breaks ties without favoring whichever university is listed first.
    let acc = jitter(i);
    for (let l = 0; l < L; l++) {
      const k = i * L + l;
      acc += view.getInt16(k * 2, true) + meta.base_sec[l];
      cum[k] = acc;
    }
  }
  return { races: meta.races, teams: meta.teams, legs: L, cum };
}

/** Deterministic pseudo-random value in [0, 0.001) seconds. */
function jitter(i: number): number {
  let x = (i + 1) * 0x9e3779b1;
  x ^= x >>> 15;
  x = Math.imul(x, 0x85ebca6b);
  x ^= x >>> 13;
  return ((x >>> 0) / 4294967296) * 0.001;
}

/** Rank checkpoints offered in the UI: after leg 1..10. 5 = 往路, 10 = 総合. */
export type Op = "top" | "bottom";

export interface Condition {
  team: number;
  /** checkpoint after leg (1-based) */
  leg: number;
  op: Op;
  rank: number;
}

export interface Adjustment {
  team: number;
  /** seconds per leg; negative = faster */
  perLeg: number;
}

export interface TeamResult {
  win: number;
  first_day_win: number;
  second_day_win: number;
  seed: number;
  expected_rank: number;
}

export interface Result {
  matched: number;
  teams: TeamResult[];
}

/** cumulative time of team t after leg (1-based) in race r, with adjustments. */
function at(s: Samples, shift: Float64Array, r: number, t: number, leg: number): number {
  return s.cum[(r * s.teams.length + t) * s.legs + leg - 1] + shift[t] * leg;
}

function shifts(s: Samples, adjustments: Adjustment[]): Float64Array {
  const shift = new Float64Array(s.teams.length);
  for (const a of adjustments) shift[a.team] += a.perLeg;
  return shift;
}

function rankOf(s: Samples, shift: Float64Array, r: number, t: number, leg: number): number {
  const mine = at(s, shift, r, t, leg);
  let rank = 1;
  for (let u = 0; u < s.teams.length; u++) {
    if (u !== t && at(s, shift, r, u, leg) < mine) rank++;
  }
  return rank;
}

export function matches(s: Samples, shift: Float64Array, r: number, conditions: Condition[]): boolean {
  for (const c of conditions) {
    const rank = rankOf(s, shift, r, c.team, c.leg);
    if (c.op === "top" ? rank > c.rank : rank < c.rank) return false;
  }
  return true;
}

export function aggregate(s: Samples, adjustments: Adjustment[], conditions: Condition[]): Result {
  const T = s.teams.length;
  const L = s.legs;
  const shift = shifts(s, adjustments);
  const win = new Float64Array(T);
  const first = new Float64Array(T);
  const second = new Float64Array(T);
  const seed = new Float64Array(T);
  const rankSum = new Float64Array(T);
  const totals = new Float64Array(T);
  const order = new Int32Array(T);
  let matched = 0;
  for (let r = 0; r < s.races; r++) {
    if (conditions.length && !matches(s, shift, r, conditions)) continue;
    matched++;
    let bestFirst = 0;
    let bestSecond = 0;
    let firstMin = Infinity;
    let secondMin = Infinity;
    for (let t = 0; t < T; t++) {
      const total = at(s, shift, r, t, L);
      const day1 = at(s, shift, r, t, 5);
      const day2 = total - day1;
      totals[t] = total;
      order[t] = t;
      if (day1 < firstMin) { firstMin = day1; bestFirst = t; }
      if (day2 < secondMin) { secondMin = day2; bestSecond = t; }
    }
    first[bestFirst]++;
    second[bestSecond]++;
    order.sort((a, b) => totals[a] - totals[b]);
    for (let k = 0; k < T; k++) {
      const t = order[k];
      rankSum[t] += k + 1;
      if (k === 0) win[t]++;
      if (k < 10) seed[t]++;
    }
  }
  const n = Math.max(matched, 1);
  return {
    matched,
    teams: Array.from({ length: T }, (_, t) => ({
      win: win[t] / n,
      first_day_win: first[t] / n,
      second_day_win: second[t] / n,
      seed: seed[t] / n,
      expected_rank: matched ? rankSum[t] / n : NaN,
    })),
  };
}

export interface HeadToHead {
  matched: number;
  /** share of races where A finished ahead of B */
  total: number;
  firstDay: number;
  secondDay: number;
  /** B minus A total time (positive = A faster), one value per matched race */
  diffs: Float64Array;
}

export function headToHead(
  s: Samples, a: number, b: number, adjustments: Adjustment[], conditions: Condition[],
): HeadToHead {
  const shift = shifts(s, adjustments);
  const L = s.legs;
  const diffs: number[] = [];
  let total = 0;
  let firstDay = 0;
  let secondDay = 0;
  for (let r = 0; r < s.races; r++) {
    if (conditions.length && !matches(s, shift, r, conditions)) continue;
    const aT = at(s, shift, r, a, L);
    const bT = at(s, shift, r, b, L);
    const a5 = at(s, shift, r, a, 5);
    const b5 = at(s, shift, r, b, 5);
    if (aT < bT) total++;
    if (a5 < b5) firstDay++;
    if (aT - a5 < bT - b5) secondDay++;
    diffs.push(bT - aT);
  }
  const n = Math.max(diffs.length, 1);
  return { matched: diffs.length, total: total / n, firstDay: firstDay / n, secondDay: secondDay / n, diffs: Float64Array.from(diffs) };
}

/** Compact, URL-safe state for sharing: a=team:sec;… c=team:leg:op:rank;… h=a:b */
export interface ExplorerState {
  adjustments: Adjustment[];
  conditions: Condition[];
  pair: [number, number];
}

export function encodeState(st: ExplorerState): string {
  const p = new URLSearchParams();
  if (st.adjustments.length) p.set("a", st.adjustments.map((a) => `${a.team}:${a.perLeg}`).join(";"));
  if (st.conditions.length) p.set("c", st.conditions.map((c) => `${c.team}:${c.leg}:${c.op === "top" ? "t" : "b"}:${c.rank}`).join(";"));
  p.set("h", `${st.pair[0]}:${st.pair[1]}`);
  return p.toString();
}

export function decodeState(text: string, teams: number): ExplorerState | null {
  try {
    const p = new URLSearchParams(text);
    const ok = (t: number) => Number.isInteger(t) && t >= 0 && t < teams;
    const adjustments = (p.get("a") ?? "").split(";").filter(Boolean).map((x) => {
      const [t, v] = x.split(":").map(Number);
      return { team: t, perLeg: Math.max(-120, Math.min(120, v)) };
    }).filter((a) => ok(a.team) && Number.isFinite(a.perLeg));
    const conditions = (p.get("c") ?? "").split(";").filter(Boolean).map((x) => {
      const [t, leg, op, rank] = x.split(":");
      return { team: Number(t), leg: Number(leg), op: (op === "b" ? "bottom" : "top") as Op, rank: Number(rank) };
    }).filter((c) => ok(c.team) && c.leg >= 1 && c.leg <= 10 && c.rank >= 1 && c.rank <= teams);
    const [x, y] = (p.get("h") ?? "0:1").split(":").map(Number);
    return { adjustments, conditions, pair: [ok(x) ? x : 0, ok(y) ? y : 1] };
  } catch {
    return null;
  }
}
