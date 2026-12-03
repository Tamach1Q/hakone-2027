"""Normalize team names and fill grades for Izumo / All-Japan CSVs.

Grades are taken from Hakone rosters of the same academic year (autumn
year y -> Hakone entry year y+1; 2026 autumn -> 2027 candidate list), and
otherwise from the adjacent seasons (y -> grade-1, y+2 -> grade+1).
Only exact normalized-name matches within the same university are used.

Run after road_extract.py, from the repository root:
    PYTHONPATH=src python experiments/road_join.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from hakone_model.data import normalized

RACES = {"izumo": [2019, 2021, 2022, 2023, 2024, 2025, 2026],
         "all_japan": list(range(2019, 2027))}


EXTRA = str.maketrans({"絋": "紘", "榅": "椙", "―": "", "ー": "", "－": "", "-": "", ".": "", "．": ""})


def name_key(name: str) -> str:
    """Road-result join key: core normalization plus dash/long-vowel and glyph variants."""
    return normalized(name).translate(EXTRA)


def team_key(team: str) -> str:
    """Map '早稲田大' / '早稲田大学' / '國學院大學' to one key."""
    t = normalized(team)
    for suffix in ("大學", "大学", "大"):
        if t.endswith(suffix):
            return t[: -len(suffix)]
    return t


def roster() -> pd.DataFrame:
    e = pd.read_csv("data/processed/entries.csv")[["year", "team", "name", "grade"]]
    c = pd.read_csv("data/raw/profiles/2027_updated_v2.csv")[["year", "team", "name", "grade"]]
    r = pd.concat([e, c], ignore_index=True)
    r["tkey"] = r.team.map(team_key)
    r["nkey"] = r.name.map(name_key)
    return r.drop_duplicates(["year", "tkey", "nkey"])


def main() -> None:
    ros = roster()
    hakone_teams = ros.groupby("tkey").team.first()
    lookup = {(y, t, n): g for y, t, n, g in ros[["year", "tkey", "nkey", "grade"]].itertuples(index=False)}
    report = []
    for race, years in RACES.items():
        for y in years:
            path = Path(f"data/raw/{race}/{y}.csv")
            df = pd.read_csv(path, dtype={"grade": "string"})
            df["tkey"] = df.team.map(team_key)
            df["nkey"] = df.name.map(name_key)
            # Use the Hakone spelling of the university when it has one.
            df["team"] = [hakone_teams.get(k, t) for k, t in zip(df.tkey, df.team)]
            grade, method = [], []
            for t, n, g0 in zip(df.tkey, df.nkey, df.grade):
                found = None
                for dy, shift in ((1, 0), (0, 1), (2, -1)):
                    g = lookup.get((y + dy, t, n))
                    if g is not None and 1 <= g + shift <= 4:
                        found = (int(g + shift), f"hakone_roster_{y + dy}")
                        break
                if found:
                    if pd.notna(g0) and g0 != "" and int(g0) != found[0]:
                        method.append(f"conflict(source={g0})")
                        grade.append(g0)
                        continue
                    grade.append(str(found[0])); method.append(found[1])
                elif pd.notna(g0) and g0 != "":
                    grade.append(g0); method.append("source")
                else:
                    grade.append(""); method.append("unknown")
            df["grade"] = grade
            hk = df.tkey.isin(set(ros.tkey))
            report.append(dict(race=race, year=y, rows=len(df), hakone_team_rows=int(hk.sum()),
                               matched=int((hk & pd.Series(method).str.startswith("hakone").values).sum()),
                               conflicts=int(pd.Series(method).str.startswith("conflict").sum())))
            df["rank"] = pd.to_numeric(df["rank"], errors="coerce").astype("Int64")
            # Rows whose runner the source could not identify carry no identity.
            df = df[df.name.ne("不明")]
            df.drop(columns=["tkey", "nkey"]).to_csv(path, index=False)
    rep = pd.DataFrame(report)
    rep["match_rate"] = (rep.matched / rep.hakone_team_rows).round(3)
    print(rep.to_string(index=False))


if __name__ == "__main__":
    main()
