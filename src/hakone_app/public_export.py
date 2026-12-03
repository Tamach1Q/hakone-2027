"""Build the public web site's data file from a local lineup run.

Only university-level aggregates leave the machine. Every field is copied from an
explicit allow-list, so player names, identities, lineups and per-runner times can
never reach the JSON even if the source CSVs gain new columns.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .runs import Run, discover_runs

SCHEMA_VERSION = 1

# team_forecast.csv column -> public key
TEAM_FIELDS = {
    "team": "team",
    "win_probability": "win",
    "first_day_win_probability": "first_day_win",
    "second_day_win_probability": "second_day_win",
    "seed_probability": "seed",
    "expected_rank": "expected_rank",
    "mean_sec": "mean_sec",
    "p5_sec": "p5_sec",
    "p50_sec": "p50_sec",
    "p95_sec": "p95_sec",
}
# validation_by_year.csv: averages over team-years, no team or runner rows.
VALIDATION_FIELDS = ["year", "model", "teams", "runners_hit", "legs_hit", "mountain_hit",
                     "team_mae_sec", "spearman"]
RUN_FIELDS = ["model", "simulations", "seed", "candidate_count", "data_as_of",
              "annual_correction_sec"]
BASELINE_MODEL = "L0"


class ExportError(ValueError):
    pass


def latest_lineup_run(root: Path) -> Run:
    runs = [r for r in discover_runs(root) if r.kind == "lineup"]
    if not runs:
        raise ExportError(f"{root} に team_forecast.csv を含む出力が見つかりません")
    return runs[-1]  # discover_runs sorts so the newest version comes last


def _number(value, digits):
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    if pd.isna(value):
        return None
    return round(float(value), digits)


def _teams(run: Run, variant: str) -> list[dict]:
    prefix = f"{variant}_" if variant else ""
    forecast = pd.read_csv(run.path / f"{prefix}team_forecast.csv")
    missing = set(TEAM_FIELDS) - set(forecast.columns)
    if missing:
        raise ExportError(f"team_forecast.csv に列がありません: {sorted(missing)}")
    if forecast.team.duplicated().any():
        raise ExportError("team_forecast.csv に重複した大学があります")
    probs = ["win_probability", "first_day_win_probability", "second_day_win_probability",
             "seed_probability"]
    if not forecast[probs].apply(lambda s: s.between(0, 1)).all().all():
        raise ExportError("確率が0〜1の範囲外です")
    for column in probs[:3]:
        total = forecast[column].sum()
        if abs(total - 1) > 1e-6:
            raise ExportError(f"{column} の合計が1ではありません ({total:.6f})")

    ranks = pd.read_csv(run.path / f"{prefix}rank_distribution.csv")
    n = len(forecast)
    if set(ranks.team) != set(forecast.team) or len(ranks) != n * n:
        raise ExportError("rank_distribution.csv の大学・順位が team_forecast.csv と一致しません")
    matrix = ranks.pivot(index="team", columns="rank", values="probability")
    if list(matrix.columns) != list(range(1, n + 1)):
        raise ExportError("rank_distribution.csv の順位が1〜大学数になっていません")
    if not (matrix.sum(axis=1).sub(1).abs() < 1e-6).all():
        raise ExportError("順位分布の合計が1ではない大学があります")

    teams = []
    for _, row in forecast.sort_values("expected_rank").iterrows():
        item = {"team": str(row.team)}
        for source, key in TEAM_FIELDS.items():
            if key == "team":
                continue
            item[key] = _number(row[source], 1 if key.endswith("_sec") else 6)
        item["rank_distribution"] = [_number(p, 6) for p in matrix.loc[row.team]]
        teams.append(item)
    return teams


def _validation(run: Run, model: str) -> list[dict]:
    path = run.path / "validation_by_year.csv"
    if not path.exists():
        return []
    v = pd.read_csv(path)
    v = v.loc[v.model.isin([BASELINE_MODEL, model]), [c for c in VALIDATION_FIELDS if c in v]]
    rows = []
    for _, r in v.sort_values(["year", "model"]).iterrows():
        rows.append({k: (int(r[k]) if k in ("year", "teams") else
                         str(r[k]) if k == "model" else _number(r[k], 4))
                     for k in v.columns})
    return rows


SAMPLES_FILE = "samples.bin"


def explorer_samples(run: Run, teams: list[str]) -> tuple[dict, bytes] | None:
    """Per-race, per-university leg times for in-browser re-aggregation.

    Only university x leg times leave the machine (no runners). Stored as
    little-endian int16 seconds relative to each leg's median, ordered
    race -> university (same order as data["teams"]) -> leg.
    """
    path = run.path / "race_samples.npz"
    if not path.exists():
        return None
    npz = np.load(path, allow_pickle=False)
    times, source = npz["times"].astype(np.float64), [str(t) for t in npz["teams"]]
    if sorted(source) != sorted(teams) or times.ndim != 3 or times.shape[1] != len(teams):
        raise ExportError("race_samples.npz の大学が team_forecast.csv と一致しません")
    times = times[:, [source.index(t) for t in teams], :]
    if not np.isfinite(times).all():
        raise ExportError("race_samples.npz に欠損があります")
    base = np.round(np.median(times, axis=(0, 1)))
    offset = np.round(times - base)
    if np.abs(offset).max() > 32000:
        raise ExportError("サンプルのタイムが int16 に収まりません")
    meta = {"file": SAMPLES_FILE, "races": int(times.shape[0]), "legs": int(times.shape[2]),
            "teams": teams, "base_sec": [float(b) for b in base], "dtype": "int16le"}
    return meta, offset.astype("<i2").tobytes()


def build_public_data(run: Run, variant: str = "") -> dict:
    if variant and variant not in run.variants():
        raise ExportError(f"{run.label}: 未保存の起用モデル {variant}")
    meta = run.summary
    model = variant or str(meta.get("model", ""))
    info = {k: meta.get(k) for k in RUN_FIELDS}
    info["model"] = model
    info["version"] = run.version
    if isinstance(info["annual_correction_sec"], (int, float)):
        info["annual_correction_sec"] = round(float(info["annual_correction_sec"]), 2)
    data = {
        "schema": SCHEMA_VERSION,
        "run": info,
        "teams": _teams(run, variant),
        "validation": _validation(run, model),
        "baseline_model": BASELINE_MODEL,
    }
    if not variant:  # samples are saved for the selected model only
        samples = explorer_samples(run, [t["team"] for t in data["teams"]])
        if samples is not None:
            data["explorer"] = samples[0]
    assert_public(data)
    return data


def assert_public(data) -> None:
    """Reject unknown fields at every level of the aggregate-only schema."""
    def keys(node, required, optional=()):
        if not isinstance(node, dict) or not set(required) <= set(node) <= set(required) | set(optional):
            raise ExportError("公開データの許可リスト外のキー、または必須キー不足")
    def scalar(v):
        if v is not None and (isinstance(v, bool) or not isinstance(v, (str, int, float))):
            raise ExportError("公開データに不正なネスト")
        if isinstance(v, float) and not math.isfinite(v):
            raise ExportError("公開データに非有限数")
    def array(value):
        if not isinstance(value, list):
            raise ExportError("公開データに不正な配列")
        return value
    keys(data, ["schema", "run", "teams", "validation", "baseline_model"], ["explorer"])
    scalar(data["schema"])
    scalar(data["baseline_model"])
    keys(data["run"], [*RUN_FIELDS, "version"])
    for v in data["run"].values():
        scalar(v)
    for team in array(data["teams"]):
        keys(team, [*TEAM_FIELDS.values(), "rank_distribution"])
        for k, v in team.items():
            if k == "rank_distribution":
                for p in array(v):
                    scalar(p)
            else:
                scalar(v)
    for row in array(data["validation"]):
        keys(row, ["year", "model"], VALIDATION_FIELDS)
        for v in row.values():
            scalar(v)
    if "explorer" in data:
        e = data["explorer"]
        keys(e, ["file", "races", "legs", "teams", "base_sec", "dtype"])
        for k, v in e.items():
            if k in ("teams", "base_sec"):
                for x in array(v):
                    scalar(x)
            else:
                scalar(v)


def write_public_data(data: dict, output: Path, run: Run | None = None) -> None:
    assert_public(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    samples_path = output.parent / SAMPLES_FILE
    if "explorer" in data:
        if run is None:
            raise ExportError("サンプルを書き出すには run が必要です")
        _, payload = explorer_samples(run, data["explorer"]["teams"])
        samples_path.write_bytes(payload)
    elif samples_path.exists():
        samples_path.unlink()  # never leave samples from another run behind
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    output.write_text(text + "\n", encoding="utf-8")
