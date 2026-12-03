"""Load, validate and join source-derived records without modifying inputs."""
import re
import unicodedata
from pathlib import Path

import pandas as pd

FEATURES = ["pb_10000_sec", "pb_half_sec", "grade"]
PB_COLUMNS = FEATURES[:2]
SECTIONS = tuple(range(1, 11))
VARIANTS = str.maketrans({
    "𠮷": "吉", "髙": "高", "﨑": "崎", "濱": "浜", "濵": "浜",
    "澤": "沢", "國": "国", "廣": "広", "齊": "斉", "齋": "斉",
    "斎": "斉", "邊": "辺", "邉": "辺", "學": "学", "鼡": "鼠",
    "兒": "児", "豫": "予", "將": "将", "瀨": "瀬", "栁": "柳", "圓": "円",
})


def normalized(value: str) -> str:
    """Conservative name normalization; no fuzzy or partial-name matching."""
    return re.sub(r"[\s・]", "", unicodedata.normalize("NFKC", str(value))).translate(VARIANTS)


def identity(frame: pd.DataFrame) -> pd.Series:
    return (frame.team.map(normalized) + "|" + frame.name.map(normalized)
            + "|" + (frame.year - frame.grade).astype(int).astype(str))


def checked_pb(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for column, low, high in [("pb_10000_sec", 1500, 3000), ("pb_half_sec", 3300, 6500)]:
        frame[column] = pd.to_numeric(frame[column], errors="raise")
        invalid = frame[column].notna() & ~frame[column].between(low, high)
        if invalid.any():
            raise ValueError(f"Out-of-range {column}: {invalid.sum()} rows")
    return frame


def load_history(root: Path) -> tuple[pd.DataFrame, dict]:
    results = pd.read_csv(root / "race_results.csv")
    entries = pd.read_csv(root / "entries.csv")
    pbs = pd.read_csv(root / "personal_bests.csv")
    results = results[(results.race == "hakone") & results.year.between(2020, 2026)]
    results = results[~results.team.str.contains("学生連合|学連選抜|学生選抜", regex=True)]
    stats = {"official_result_rows": len(results)}
    results = results[(results.status == "finished") & results.time_sec.gt(0)
                      & results.section.isin(SECTIONS)]
    stats["invalid_or_unfinished"] = stats["official_result_rows"] - len(results)
    conflicts = results.duplicated(["year", "team", "section"], keep=False)
    stats["conflicting_section_rows"] = int(conflicts.sum())
    results = results[~conflicts].copy()
    entries = entries[(entries.race == "hakone") & entries.year.between(2020, 2026)]
    pbs = pbs[pbs.year.between(2020, 2026)]
    pb = pbs.pivot(index=["year", "athlete_id"], columns="event", values="time_sec").reset_index()
    pb = pb.rename(columns={"10000": "pb_10000_sec", "half": "pb_half_sec"})
    # Use the roster spelling rather than the abbreviated result spelling.
    roster = entries[["year", "athlete_id", "team", "name", "grade"]].copy()
    roster["identity"] = identity(roster)
    ambiguous = roster.duplicated(["year", "identity"], keep=False)
    roster.loc[ambiguous, "identity"] = ""
    data = results.merge(
        roster[["year", "athlete_id", "identity"]],
        on=["year", "athlete_id"], validate="many_to_one",
    )
    stats["unmatched_rows"] = len(results) - len(data)
    data = data.merge(
        pb[["year", "athlete_id", *PB_COLUMNS]],
        on=["year", "athlete_id"], how="left", validate="many_to_one",
    )
    data = checked_pb(data).sort_values(["year", "team", "section"]).reset_index(drop=True)
    stats["training_rows"] = len(data)
    stats["both_pbs_missing"] = int(data[PB_COLUMNS].isna().all(axis=1).sum())
    return data, stats


def load_candidates(path: Path) -> pd.DataFrame:
    frame = checked_pb(pd.read_csv(path))
    if set(frame.year) != {2027} or frame.team.nunique() != 20:
        raise ValueError("Expected 2027 candidates from all 20 teams")
    if frame[["team", "name", "grade"]].isna().any().any() or not frame.grade.between(1, 4).all():
        raise ValueError("Invalid candidate identity")
    frame["identity"] = identity(frame)
    if frame.duplicated(["team", "identity"]).any():
        raise ValueError("Duplicate candidate identity")
    return frame.sort_values(["team", "name"]).reset_index(drop=True)
