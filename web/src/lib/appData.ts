import type { Forecast } from "../types";

export interface Leg {
  section: number;
  predicted_sec: number;
  rank: number;
  probability: number;
  base_sec: number;
  individual_sec: number;
  team_sec: number;
  annual_sec: number;
}
export interface Player {
  id: string;
  team_id: string;
  name: string;
  grade: number;
  start_probability: number;
  legs: Leg[];
  pb: { "5000_sec": number | null; "10000_sec": number | null; half_sec: number | null };
  history: { year: number; section: number; time_sec: number; rank: number | null }[];
}
export interface TeamInfo {
  id: string;
  team: string;
  short: string;
  color: string;
  lineup: { section: number; player_id: string }[];
}
export interface PlayerData { teams: TeamInfo[]; players: Player[] }
export const sections = Array.from({length: 10}, (_, i) => i + 1);
export const teamIds: Record<string, string> = Object.fromEntries([
  ["青山学院大学","aoyama"],["國學院大學","kokugakuin"],["中央大学","chuo"],["早稲田大学","waseda"],
  ["順天堂大学","juntendo"],["駒澤大学","komazawa"],["創価大学","soka"],["帝京大学","teikyo"],
  ["城西大学","josai"],["東洋大学","toyo"],["東海大学","tokai"],["日本大学","nihon"],
  ["神奈川大学","kanagawa"],["中央学院大学","chuo-gakuin"],["法政大学","hosei"],["大東文化大学","daito"],
  ["山梨学院大学","yamanashi"],["東京農業大学","nodai"],["日本体育大学","nittai"],["専修大学","senshu"]
]);
export async function loadForecast() {
  const r = await fetch(import.meta.env.BASE_URL + "data/forecast.json");
  if (!r.ok) throw new Error("大会予想データがありません");
  const bytes = await r.arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const hash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,"0")).join("");
  const data = JSON.parse(new TextDecoder().decode(bytes)) as Forecast;
  return {data, hash};
}
export async function loadPlayerData(hash: string): Promise<PlayerData> {
  const read = async (name: string) => {
    const r = await fetch(import.meta.env.BASE_URL + "data/" + name + ".json");
    if (!r.ok) throw new Error("選手予測データがまだ配置されていません");
    const d = await r.json();
    if (d.schema !== 2 || d.forecast_sha256 !== hash) throw new Error("選手予測と大会予想の版が一致しません");
    return d;
  };
  const [t,p] = await Promise.all([read("teams"), read("players")]);
  const teams = t.teams as TeamInfo[];
  const players = p.players as Player[];
  const ids = new Set(players.map(p => p.id));
  if (ids.size !== players.length || players.some(p => p.legs.length !== 10 || p.legs.some((l,i)=>l.section!==i+1||!Number.isFinite(l.predicted_sec))) ||
      teams.some(t=>t.lineup.length!==10 || new Set(t.lineup.map(o=>o.player_id)).size!==10 || t.lineup.some((o,i)=>o.section!==i+1 || !players.some(p=>p.id===o.player_id&&p.team_id===t.id)))) {
    throw new Error("選手・オーダーのデータ構造が不正です");
  }
  return {teams,players};
}
export function mapOrder(team: TeamInfo, data: PlayerData) {
  return team.lineup.map(o=>data.players.find(p=>p.id===o.player_id)!);
}
export function orderTimes(order: Player[]) { return order.map((p,i)=>p.legs[i].predicted_sec); }
export function sum(xs: number[]) { return xs.reduce((a,b)=>a+b,0); }
export function cumulativeDiff(a:number[],b:number[]) { return a.map((_,i)=>sum(b.slice(0,i+1))-sum(a.slice(0,i+1))); }
export function validOrder(ids: string[], team: TeamInfo, data: PlayerData) {
  return ids.length===10 && new Set(ids).size===10 && ids.every(id=>data.players.some(p=>p.id===id&&p.team_id===team.id));
}
export function swapOrReplace(ids:string[], section:number, id:string) {
  const next=[...ids]; const previous=next.indexOf(id);
  if(previous>=0) next[previous]=next[section];
  next[section]=id; return next;
}
