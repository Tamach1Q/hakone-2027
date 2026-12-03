"""Load, validate and join source-derived records without modifying inputs."""
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

SECTIONS = tuple(range(1, 11))
# Raw track/road PBs as published; never overwritten.
RAW_PB = ["pb_10000_sec", "pb_half_sec"]
# Model ability inputs: effective 10000m (actual or 5000m-derived) and half.
PB_COLUMNS = ["effective_10000_sec", "pb_half_sec"]
ROAD_FEATURES = ["aj_rel", "iz_rel"]
FEATURES = [*PB_COLUMNS, "grade", *ROAD_FEATURES]
ROAD_RACES = {"all_japan": "aj_rel", "izumo": "iz_rel"}
VARIANTS = str.maketrans({
    "𠮷": "吉", "髙": "高", "﨑": "崎", "濱": "浜", "濵": "浜",
    "澤": "沢", "國": "国", "廣": "広", "齊": "斉", "齋": "斉",
    "斎": "斉", "邊": "辺", "邉": "辺", "學": "学", "鼡": "鼠",
    "兒": "児", "豫": "予", "將": "将", "瀨": "瀬", "栁": "柳", "圓": "円",
})
# Extra variants seen only between road-race sheets and Hakone rosters.
ROAD_VARIANTS = str.maketrans({
    "絋": "紘", "榅": "椙", "―": "", "ー": "", "－": "", "-": "", ".": "", "．": "",
})
PB_BOUNDS = {"pb_5000_sec": (650, 1500), "pb_10000_sec": (1500, 3000), "pb_half_sec": (3300, 6500)}


def normalized(value: str) -> str:
    """Conservative name normalization; no fuzzy or partial-name matching."""
    return re.sub(r"[\s・]", "", unicodedata.normalize("NFKC", str(value))).translate(VARIANTS)


def road_name_key(value: str) -> str:
    return normalized(value).translate(ROAD_VARIANTS)


def team_key(value: str) -> str:
    """'早稲田大' / '早稲田大学' / '國學院大學' -> one university key."""
    t = normalized(value)
    for suffix in ("大学", "大"):
        if t.endswith(suffix):
            return t[: -len(suffix)]
    return t


def identity(frame: pd.DataFrame) -> pd.Series:
    return (frame.team.map(normalized) + "|" + frame.name.map(normalized)
            + "|" + (frame.year - frame.grade).astype(int).astype(str))


def checked_pb(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    for column, (low, high) in PB_BOUNDS.items():
        if column not in frame:
            frame[column] = np.nan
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
    pb.columns = [str(c) for c in pb.columns]
    pb = pb.rename(columns={"5000": "pb_5000_sec", "10000": "pb_10000_sec",
                            "half": "pb_half_sec"})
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
    pb_columns = [c for c in PB_BOUNDS if c in pb]
    data = data.merge(
        pb[["year", "athlete_id", *pb_columns]],
        on=["year", "athlete_id"], how="left", validate="many_to_one",
    )
    data = checked_pb(data).sort_values(["year", "team", "section"]).reset_index(drop=True)
    stats["training_rows"] = len(data)
    stats["both_raw_pbs_missing"] = int(data[RAW_PB].isna().all(axis=1).sum())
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


# --- 5000m -> 10000m-equivalent -------------------------------------------

def pb_pairs(root: Path, candidates: pd.DataFrame | None = None) -> pd.DataFrame:
    """Athlete-seasons with both a 5000m and a 10000m PB (published PBs only)."""
    pbs = pd.read_csv(root / "personal_bests.csv")
    pv = pbs.pivot_table(index=["year", "athlete_id"], columns="event", values="time_sec")
    pv.columns = [str(c) for c in pv.columns]
    pairs = pv.rename(columns={"5000": "t5", "10000": "t10"})[["t5", "t10"]]
    if candidates is not None:
        extra = candidates.rename(columns={"pb_5000_sec": "t5", "pb_10000_sec": "t10"})
        pairs = pd.concat([pairs, extra[["t5", "t10"]]])
    return pairs.dropna()


def fit_converter(pairs: pd.DataFrame) -> tuple[float, float]:
    """log(t10) = a + b*log(t5), fitted on athletes holding both PBs.

    A regression (not a fixed Riegel exponent) keeps the shrinkage seen in
    real pairs, so an estimate is conservative for very fast 5000m runners.
    """
    if len(pairs) < 50:
        raise ValueError(f"Too few 5000m/10000m pairs to fit a converter: {len(pairs)}")
    b, a = np.polyfit(np.log(pairs.t5), np.log(pairs.t10), 1)
    return float(a), float(b)


def converter_for_year(pairs: pd.DataFrame, year: int) -> tuple[float, float]:
    """Fit only prior seasons; fixed Riegel fallback before enough pairs exist."""
    prior = pairs.loc[pairs.index.get_level_values("year") < year]
    if len(prior) < 50:
        return float(1.06 * np.log(2)), 1.0
    return fit_converter(prior)


def add_effective_10000(frame: pd.DataFrame, converter: tuple[float, float]) -> pd.DataFrame:
    """Keep the raw PB; add the estimate, the model input and a flag.

    effective = actual 10000m, unless it is missing or slower than the
    5000m-implied mark (then treated as stale and replaced by the estimate).
    """
    a, b = converter
    out = frame.copy()
    out["estimated_10000_sec"] = np.exp(a + b * np.log(out.pb_5000_sec))
    use_estimate = out.estimated_10000_sec.notna() & (
        out.pb_10000_sec.isna() | (out.estimated_10000_sec < out.pb_10000_sec)
    )
    out["effective_10000_sec"] = out.pb_10000_sec.where(~use_estimate, out.estimated_10000_sec)
    out["is_10000_estimated"] = use_estimate
    return out


# --- Izumo / All-Japan same-season form --------------------------------------

def load_road(root: Path) -> pd.DataFrame:
    """Finished Izumo / All-Japan legs from the processed result table."""
    results = pd.read_csv(root / "race_results.csv")
    road = results[results.race.isin(ROAD_RACES) & results.status.eq("finished")
                   & results.time_sec.gt(0)].copy()
    expected = {("izumo", y) for y in range(2019, 2027) if y != 2020}
    expected |= {("all_japan", y) for y in range(2019, 2027)}
    missing = expected - set(zip(road.race, road.year))
    if missing:
        raise ValueError(f"Missing autumn race results; rebuild from raw CSVs: {sorted(missing)}")
    return road


def road_features(road: pd.DataFrame) -> pd.DataFrame:
    """Per athlete-season best relative leg time in each autumn race.

    rel = (time / median time of that race-year-leg - 1) * 100, negative = faster.
    Autumn year y belongs to the Hakone season y+1 (same academic year).
    """
    if road.empty:
        return pd.DataFrame(columns=["season", "tkey", "nkey", *ROAD_FEATURES])
    road = road.copy()
    median = road.groupby(["race", "year", "section"]).time_sec.transform("median")
    road["rel"] = (road.time_sec / median - 1) * 100
    road["season"] = road.year.astype(int) + 1
    road["tkey"] = road.team.map(team_key)
    road["nkey"] = road.name.map(road_name_key)
    wide = road.pivot_table(index=["season", "tkey", "nkey"], columns="race",
                            values="rel", aggfunc="min")
    wide = wide.rename(columns=ROAD_RACES).reset_index()
    for column in ROAD_FEATURES:
        if column not in wide:
            wide[column] = np.nan
    return wide[["season", "tkey", "nkey", *ROAD_FEATURES]]


def add_road(frame: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """Attach same-season autumn form; Hakone year Y only sees autumn Y-1."""
    keys = pd.DataFrame({"season": frame.year.astype(int), "tkey": frame.team.map(team_key),
                         "nkey": frame.name.map(road_name_key)}, index=frame.index)
    joined = keys.merge(features, on=["season", "tkey", "nkey"], how="left",
                        validate="many_to_one")
    joined.index = frame.index
    out = frame.drop(columns=[c for c in ROAD_FEATURES if c in frame])
    return pd.concat([out, joined[ROAD_FEATURES]], axis=1)


def prepare(frame: pd.DataFrame, converter, road: pd.DataFrame) -> pd.DataFrame:
    """Derive every model input from raw columns; raw columns stay unchanged."""
    return add_road(add_effective_10000(frame, converter), road)
