/** 38652.9 -> "10:44:13" ; 932 -> "15:32" */
export function fmtTime(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${m}:${ss}`;
}

/** Probability as a percentage that never rounds a non-zero value to "0%". */
export function pct(p: number | null | undefined, digits = 1): string {
  if (p == null || !Number.isFinite(p)) return "—";
  if (p === 0) return "0%";
  const v = p * 100;
  const floor = 10 ** -digits;
  if (v < floor) return `<${floor.toFixed(digits)}%`;
  if (v > 100 - floor && v < 100) return `>${(100 - floor).toFixed(digits)}%`;
  return `${v.toFixed(digits)}%`;
}

export function num(n: number | null | undefined, digits = 0): string {
  if (n == null || !Number.isFinite(n)) return "—";
  return n.toLocaleString("ja-JP", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** "中央大学" -> "中央" for tight axes on phones. */
export function shortName(team: string): string {
  return team.replace(/大学$/, "");
}
