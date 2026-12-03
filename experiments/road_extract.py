"""Check and convert extracted Izumo / All-Japan section results.

Input: data/raw/<race>/_extract/<year>.txt with blocks of
    TEAM;finalrank;totaltime
    section;name;time;rank   (one line per section)
A first line "#source <url>" records provenance.

Checks: each team has every section once, section times sum to the team
total, and section ranks are consistent with the times within a section.
Writes data/raw/<race>/<year>.csv in the collect.py road CSV format.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

SECTIONS = {"izumo": 6, "all_japan": 8}
FIELDS = ["race", "year", "section", "race_date", "event", "team", "name", "grade",
          "time_sec", "rank", "status", "source_url"]


def sec(text: str) -> float | None:
    text = text.strip()
    if not text or text in ("-", "--", "DNF"):
        return None
    parts = [float(x) for x in text.split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def parse(path: Path):
    source, teams, current = "", [], None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#source"):
            source = line.split(None, 1)[1]
            continue
        cells = [c.strip() for c in line.split(";")]
        if cells[0].isdigit() and len(cells) in (4, 5):
            grade = cells[4] if len(cells) == 5 and cells[4] in "1234" and cells[4] else ""
            # Selection-team rows carry the home university in parentheses.
            name = cells[1].split("(")[0].split("（")[0].strip()
            current["legs"].append(dict(section=int(cells[0]), name=name,
                                        time_sec=sec(cells[2]), grade=grade,
                                        rank=int(cells[3]) if cells[3].isdigit() else None))
        else:
            current = dict(team=cells[0], final=cells[1],
                           total=sec(cells[2]) if len(cells) > 2 else None, legs=[])
            teams.append(current)
    return source, teams


def check(race: str, year: int) -> list[str]:
    path = Path(f"data/raw/{race}/_extract/{year}.txt")
    source, teams = parse(path)
    n = SECTIONS[race]
    problems = []
    if not source.startswith("https://"):
        problems.append("missing #source")
    for t in teams:
        secs = sorted(l["section"] for l in t["legs"])
        if secs != list(range(1, n + 1)):
            problems.append(f"{t['team']}: sections {secs}")
            continue
        if any(l["time_sec"] is None for l in t["legs"]):
            continue
        total = sum(l["time_sec"] for l in t["legs"])
        if t["total"] is not None and abs(total - t["total"]) > 0.5:
            problems.append(f"{t['team']}: sum {total:.0f} != total {t['total']:.0f} "
                            f"(diff {total - t['total']:+.0f}s)")
    # Rank consistency: a slower time must not carry a better rank.
    for s in range(1, n + 1):
        legs = [(l["time_sec"], l["rank"], t["team"]) for t in teams for l in t["legs"]
                if l["section"] == s and l["rank"] is not None and l["time_sec"] is not None]
        legs.sort()
        for (t1, r1, a), (t2, r2, b) in zip(legs, legs[1:]):
            if t2 > t1 and r2 < r1:
                problems.append(f"section {s}: rank order {a}({t1:.0f},{r1}) vs {b}({t2:.0f},{r2})")
    out = Path(f"data/raw/{race}/{year}.csv")
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for t in teams:
            for l in t["legs"]:
                w.writerow(dict(race=race, year=year, section=l["section"], race_date="",
                                event="", team=t["team"], name=l["name"],
                                grade=l.get("grade", ""),
                                time_sec=l["time_sec"] if l["time_sec"] is not None else "",
                                rank=l["rank"] or "",
                                status=("finished" if l["time_sec"] is not None and l["rank"]
                                        else "dnf_or_unranked"),
                                source_url=source))
    print(f"{race} {year}: teams={len(teams)} rows={sum(len(t['legs']) for t in teams)} "
          f"problems={len(problems)}")
    for p in problems:
        print("   ", p)
    return problems


if __name__ == "__main__":
    race = sys.argv[1]
    for y in sys.argv[2:]:
        check(race, int(y))
