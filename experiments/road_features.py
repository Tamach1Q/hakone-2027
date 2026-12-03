"""Experiment: add same-season Izumo / All-Japan performance to leg-time models.

Road feature for a Hakone year Y uses only the autumn (Y-1) races of the same
academic year, so nothing after the Hakone start is used.

rel_* = (leg time / median leg time of that race-year-section - 1) * 100
(negative = faster than the median runner of that leg).

Exploratory retrospective script: the converter uses all PB seasons.
Do not report these scores as leakage-free backtest results.

Run from the repository root (after road CSVs exist in data/raw/):
    PYTHONPATH=src python experiments/road_features.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import hakone_model.models as models  # noqa: E402
from hakone_model.data import SECTIONS, load_candidates, load_history  # noqa: E402
from hakone_model.evaluation import evaluate, metric_rows  # noqa: E402
from pb5000 import apply_variant, fit_converter, pb5000_table  # noqa: E402
from road_join import name_key, team_key  # noqa: E402

RACES = {"izumo": [2019, 2021, 2022, 2023, 2024, 2025, 2026],
         "all_japan": list(range(2019, 2027))}
ROAD = ["aj_rel", "iz_rel"]
BASE = ["pb_10000_sec", "pb_half_sec", "grade"]
OUT = Path("outputs/experiments/road")


def road_table() -> pd.DataFrame:
    frames = []
    for race, years in RACES.items():
        for y in years:
            d = pd.read_csv(f"data/raw/{race}/{y}.csv")
            d = d[d.status.eq("finished") & d.time_sec.notna()].copy()
            med = d.groupby("section").time_sec.transform("median")
            d["rel"] = (d.time_sec / med - 1) * 100
            d["season"] = y + 1
            frames.append(d)
    r = pd.concat(frames)
    r["tkey"] = r.team.map(team_key)
    r["nkey"] = r.name.map(name_key)
    wide = r.pivot_table(index=["season", "tkey", "nkey"], columns="race",
                         values="rel", aggfunc="min")
    wide = wide.rename(columns={"all_japan": "aj_rel", "izumo": "iz_rel"}).reset_index()
    return wide


def add_road(frame: pd.DataFrame, road: pd.DataFrame) -> pd.DataFrame:
    keys = frame.assign(season=frame.year, tkey=frame.team.map(team_key),
                        nkey=frame.name.map(name_key))
    out = keys.merge(road, on=["season", "tkey", "nkey"], how="left",
                     validate="many_to_one")
    out.index = frame.index
    return out.drop(columns=["season", "tkey", "nkey"])


def run(name, history, candidates, conv, *, pb5000: bool, road: bool):
    feats = BASE + (ROAD if road else [])
    models.FEATURES = feats
    models.PB_COLUMNS = ["pb_10000_sec", "pb_half_sec"]
    data = apply_variant(history, "D_best", conv) if pb5000 else history
    cand = apply_variant(candidates, "D_best", conv) if pb5000 else candidates
    pred, hist = evaluate(data)
    metrics = metric_rows(pred).assign(variant=name)
    expanded = cand.loc[cand.index.repeat(10)].reset_index(drop=True)
    expanded["section"] = list(SECTIONS) * len(cand)
    final = pd.concat([expanded, models.ModelSuite().fit(data).predict(expanded, hist)], axis=1)
    return metrics, pred.assign(variant=name), final.assign(variant=name)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    road = road_table()
    history, _ = load_history(Path("data/processed"))
    history = history.drop(columns=["pb_5000_sec"], errors="ignore").merge(pb5000_table()[["year", "athlete_id", "pb_5000_sec"]],
                            on=["year", "athlete_id"], how="left", validate="many_to_one")
    history = add_road(history, road)
    candidates = add_road(load_candidates(Path("data/raw/profiles/2027_updated_v2.csv")), road)
    print("road coverage  history:", history[ROAD].notna().any(axis=1).mean().round(3),
          " candidates:", candidates[ROAD].notna().any(axis=1).mean().round(3))
    conv = fit_converter(pb5000_table().dropna(subset=["pb_5000_sec", "pb10_raw"]))
    runs = {"A_base": (False, False), "D_5000": (True, False),
            "R_road": (False, True), "DR_both": (True, True)}
    ms, ps, cs = [], [], []
    for name, (p5, rd) in runs.items():
        m, p, c = run(name, history, candidates, conv, pb5000=p5, road=rd)
        ms.append(m); ps.append(p); cs.append(c)
    metrics, preds, cands = pd.concat(ms), pd.concat(ps), pd.concat(cs)
    table = metrics[metrics.model.isin(["M2_ridge", "M3_catboost"])].pivot_table(
        index=["model", "variant"], columns="period", values="mae_sec").round(2)
    print(table.to_string())
    rows = []
    for (v, yr), g in preds.groupby(["variant", "year"]):
        for label, part in (("all", g), ("grade1", g[g.grade.eq(1)]),
                            ("has_road", g[g[ROAD].notna().any(axis=1)] if "aj_rel" in g else g)):
            rows.append(dict(variant=v, year=yr, subset=label, n=len(part),
                             mae=(part.M3_catboost - part.time_sec).abs().mean()))
    by = pd.DataFrame(rows)
    print(by.pivot_table(index=["subset", "variant"], columns="year", values="mae").round(1).to_string())
    print(by[by.variant.eq("A_base")].groupby("subset").n.sum().to_string())
    metrics.to_csv(OUT / "metrics.csv", index=False)
    by.to_csv(OUT / "mae_by_year_subset.csv", index=False)
    cands.to_csv(OUT / "candidate_predictions_by_variant.csv", index=False)


if __name__ == "__main__":
    main()
