"""Experiment: use 5000m PBs to fill missing (or stale) 10000m PBs.

Historical entry PDFs carry 5000m only from 2024 on, so the 5000m mark is
used to derive a 10000m-equivalent rather than as a separate model feature
(variant E tests the direct feature for comparison).

Exploratory retrospective script: the converter uses all PB seasons.
Do not report these scores as leakage-free backtest results.

Run from the repository root:
    PYTHONPATH=src python experiments/pb5000.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import hakone_model.models as models
from hakone_model.data import SECTIONS, load_candidates, load_history
from hakone_model.evaluation import evaluate, metric_rows

PROCESSED = Path("data/processed")
PROFILES = Path("data/raw/profiles/2027_updated_v2.csv")
OUT = Path("outputs/experiments/pb5000")
BASE_FEATURES = ["pb_10000_sec", "pb_half_sec", "grade"]


def pb5000_table() -> pd.DataFrame:
    pb = pd.read_csv(PROCESSED / "personal_bests.csv")
    pv = pb.pivot_table(index=["year", "athlete_id"], columns="event", values="time_sec")
    return pv.reset_index().rename(columns={"5000": "pb_5000_sec", "10000": "pb10_raw"})


def fit_converter(pairs: pd.DataFrame) -> tuple[float, float]:
    """log(t10) = a + b*log(t5) on athletes that have both PBs."""
    b, a = np.polyfit(np.log(pairs.pb_5000_sec), np.log(pairs.pb10_raw), 1)
    return a, b


def apply_variant(frame: pd.DataFrame, variant: str, conv: tuple[float, float]) -> pd.DataFrame:
    out = frame.copy()
    out["pb10_imputed"] = False
    has5 = out.pb_5000_sec.notna()
    if variant in ("B_reg", "D_best"):
        a, b = conv
        equivalent = np.exp(a + b * np.log(out.pb_5000_sec))
    elif variant == "C_ratio":
        equivalent = out.pb_5000_sec * RATIO
    else:
        return out
    fill = has5 & out.pb_10000_sec.isna()
    out.loc[fill, "pb_10000_sec"] = equivalent[fill]
    out.loc[fill, "pb10_imputed"] = True
    if variant == "D_best":
        # Treat a 10000m PB slower than the 5000m-implied mark as stale.
        stale = has5 & ~fill & (equivalent < out.pb_10000_sec)
        out.loc[stale, "pb_10000_sec"] = equivalent[stale]
        out.loc[stale, "pb10_imputed"] = True
    return out


def run(variant: str, history: pd.DataFrame, candidates: pd.DataFrame, conv) -> dict:
    models.FEATURES = BASE_FEATURES + (["pb_5000_sec"] if variant == "E_feature" else [])
    models.PB_COLUMNS = ["pb_10000_sec", "pb_half_sec"] + (
        ["pb_5000_sec"] if variant == "E_feature" else []
    )
    data = apply_variant(history, variant, conv)
    pred, hist = evaluate(data)
    metrics = metric_rows(pred).assign(variant=variant)
    touched = pred[pred.pb10_imputed]
    cand = apply_variant(candidates, variant, conv)
    expanded = cand.loc[cand.index.repeat(10)].reset_index(drop=True)
    expanded["section"] = list(SECTIONS) * len(cand)
    final = models.ModelSuite().fit(data).predict(expanded, hist)
    final = pd.concat([expanded, final], axis=1)
    final["fallback"] = ~models.usable(expanded)
    return {
        "metrics": metrics, "pred": pred, "touched_rows": len(touched),
        "touched_mae": {m: (touched[m] - touched.time_sec).abs().mean()
                        for m in ("M2_ridge", "M3_catboost")} if len(touched) else {},
        "candidates": final.assign(variant=variant),
    }


RATIO = 2.0613  # median 10000/5000 ratio in historical PB pairs


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    history, _ = load_history(PROCESSED)
    history = history.drop(columns=["pb_5000_sec"], errors="ignore").merge(
        pb5000_table()[["year", "athlete_id", "pb_5000_sec"]],
        on=["year", "athlete_id"], how="left", validate="many_to_one",
    )
    candidates = load_candidates(PROFILES)
    pairs = pb5000_table().dropna(subset=["pb_5000_sec", "pb10_raw"])
    conv = fit_converter(pairs)
    print(f"converter: log t10 = {conv[0]:.3f} + {conv[1]:.3f} log t5  (pairs={len(pairs)})")
    results = {v: run(v, history, candidates, conv)
               for v in ("A_base", "B_reg", "C_ratio", "D_best", "E_feature")}
    metrics = pd.concat([r["metrics"] for r in results.values()])
    table = metrics[metrics.model.isin(["M2_ridge", "M3_catboost"])].pivot_table(
        index=["variant", "model"], columns="period", values="mae_sec").round(2)
    print(table.to_string())
    for v, r in results.items():
        print(v, "touched validation rows:", r["touched_rows"],
              {k: round(x, 1) for k, x in r["touched_mae"].items()})
    cands = pd.concat([r["candidates"] for r in results.values()])
    cands.to_csv(OUT / "candidate_predictions_by_variant.csv", index=False)
    metrics.to_csv(OUT / "metrics_by_variant.csv", index=False)


if __name__ == "__main__":
    main()
