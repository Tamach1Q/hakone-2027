import { useState } from "react";
import { fmtTime, num, pct } from "../lib/format";
import type { Team } from "../types";

type Key = "expected_rank" | "win" | "first_day_win" | "second_day_win" | "seed" | "p50_sec";

const COLUMNS: { key: Key; label: string; asc: boolean; prob?: boolean }[] = [
  { key: "win", label: "総合優勝", asc: false, prob: true },
  { key: "first_day_win", label: "往路優勝", asc: false, prob: true },
  { key: "second_day_win", label: "復路優勝", asc: false, prob: true },
  { key: "seed", label: "シード権", asc: false, prob: true },
  { key: "expected_rank", label: "期待順位", asc: true },
  { key: "p50_sec", label: "予想タイム", asc: true },
];

export function TeamTable({ teams, onSelect }: { teams: Team[]; onSelect: (t: string) => void }) {
  const [sort, setSort] = useState<{ key: Key; asc: boolean }>({ key: "expected_rank", asc: true });
  const rows = [...teams].sort((a, b) => (sort.asc ? 1 : -1) * (a[sort.key] - b[sort.key]));

  const click = (key: Key, asc: boolean) =>
    setSort((s) => (s.key === key ? { key, asc: !s.asc } : { key, asc }));

  return (
    <div className="-mx-4 overflow-x-auto sm:mx-0">
      <table className="w-full min-w-[640px] border-separate border-spacing-0 text-sm">
        <caption className="sr-only">全大学の予測一覧。列見出しで並べ替えできます。</caption>
        <thead>
          <tr>
            <th scope="col" className="sticky left-0 z-10 border-b border-line bg-surface px-4 py-2 text-left font-semibold sm:px-3">
              大学
            </th>
            {COLUMNS.map((c) => {
              const active = sort.key === c.key;
              return (
                <th
                  key={c.key}
                  scope="col"
                  aria-sort={active ? (sort.asc ? "ascending" : "descending") : "none"}
                  className="border-b border-line px-3 py-2 text-right font-semibold whitespace-nowrap"
                >
                  <button
                    type="button"
                    onClick={() => click(c.key, c.asc)}
                    className={`inline-flex items-center gap-1 ${active ? "text-ink" : "text-ink-2 hover:text-ink"}`}
                  >
                    {c.label}
                    <span aria-hidden className="w-2 text-[10px]">
                      {active ? (sort.asc ? "▲" : "▼") : ""}
                    </span>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.team} className="group">
              <th scope="row" className="sticky left-0 z-10 border-b border-line bg-surface px-4 py-2 text-left font-medium whitespace-nowrap group-hover:bg-plane sm:px-3">
                <button type="button" className="hover:underline" onClick={() => onSelect(d.team)}>
                  {d.team}
                </button>
              </th>
              {COLUMNS.map((c) => (
                <td key={c.key} className="border-b border-line px-3 py-2 text-right tabular-nums group-hover:bg-plane">
                  {c.prob ? (
                    <span className="inline-flex items-center justify-end gap-2">
                      <span className="hidden h-1.5 w-12 overflow-hidden rounded-full bg-line sm:block" aria-hidden>
                        <span className="block h-full rounded-full bg-accent" style={{ width: `${d[c.key] * 100}%` }} />
                      </span>
                      <span className="w-14">{pct(d[c.key])}</span>
                    </span>
                  ) : c.key === "p50_sec" ? (
                    fmtTime(d.p50_sec)
                  ) : (
                    num(d.expected_rank, 2)
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
