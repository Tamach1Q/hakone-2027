"""Pure presentation transforms; never retrain or silently mix forecast stages."""
from __future__ import annotations

import numpy as np
import pandas as pd

LEGS = list(range(1, 11))
CORRECTED = "個人・大学・年次補正済み"
ANNUAL = "年次補正済み"
BASE = "基礎タイム（補正前）"
EXPORTED = "保存済み予測（補正状態不明）"


def variant_path(run, name, variant=""):
    if variant and (run.kind != "lineup" or variant not in run.variants()):
        raise ValueError(f"{run.label}: 未保存の起用モデル {variant}")
    return run.path / f"{variant + '_' if variant else ''}{name}.csv"


def variant_has(run, name, variant=""):
    return variant_path(run, name, variant).is_file()


def player_forecast(run):
    """Return times and an explicit stage label; v0.4 archives need no rerun."""
    if run.kind == "lineup" and run.has("corrections"):
        d = run.table("corrections")
        d = d.loc[d.year.eq(2027)].copy()
        people = run.table("lineup_probabilities")[["team", "identity", "name"]]
        d = d.merge(people, on=["team", "identity"], how="left", validate="many_to_one")
        d["grade"] = 2027 - pd.to_numeric(d.identity.str.rsplit("|", n=1).str[-1], errors="raise")
        d["annual_sec"] = float(run.summary["annual_correction_sec"])
        d["predicted_sec"] = d[["base_sec", "individual_sec", "team_sec", "annual_sec"]].sum(axis=1, min_count=4)
        if d.empty or d.name.isna().any() or not d.grade.between(1, 4).all():
            raise ValueError("補正内訳と選手一覧が一致しません")
        if d.duplicated(["team", "identity", "section"]).any() or not d.groupby(["team", "identity"]).section.agg(lambda s: set(s) == set(LEGS)).all():
            raise ValueError("補正内訳の区間が不足または重複しています")
        if not np.isfinite(d.predicted_sec).all():
            raise ValueError("補正済みタイムに欠損があります")
        return d, CORRECTED
    if not run.has("candidate_predictions"):
        return None, None
    d = run.table("candidate_predictions").copy()
    if run.kind == "model":
        return d, BASE
    if run.summary.get("version") in ("0.4", "v0.4"):
        return d, CORRECTED  # v0.4 export applies every correction
    if run.has("historical_candidate_predictions") and "annual_correction_sec" in run.summary:
        d["base_sec"] = d.predicted_sec
        d["annual_sec"] = float(run.summary["annual_correction_sec"])
        d["predicted_sec"] = d.base_sec + d.annual_sec
        return d, ANNUAL
    return d, EXPORTED


def weighted_validation(frame, columns):
    """Weight by evaluated team-years; preserve undefined metrics (L0 NLL)."""
    rows = []
    for model, d in frame.groupby("model", sort=True):
        row = {"model": model}
        for col in columns:
            valid = d[col].notna() & d.teams.gt(0)
            row[col] = np.average(d.loc[valid, col], weights=d.loc[valid, "teams"]) if valid.any() else np.nan
        rows.append(row)
    return pd.DataFrame(rows).set_index("model")


def input_match(a, b):
    first, second = a.summary.get("inputs_sha256"), b.summary.get("inputs_sha256")
    if not first or not second:
        return None
    return first == second
