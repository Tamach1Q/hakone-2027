"""Reproducible command-line entry point."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from .data import (
    RAW_PB, ROAD_FEATURES, SECTIONS, add_road, converter_for_year, load_candidates, load_history,
    load_road, pb_pairs, prepare, road_features,
)
from .evaluation import evaluate, group_metrics, metric_rows, subset_metrics, team_metrics
from .models import HISTORY_WEIGHT, RIDGE_ALPHA, SEED, ModelSuite, usable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("outputs/models"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    raw, quality = load_history(args.processed)
    pairs = pb_pairs(args.processed)
    converter = converter_for_year(pairs, 2027)
    road = road_features(load_road(args.processed))
    data = prepare(raw, converter, road)
    candidates = prepare(load_candidates(args.profiles), converter, road)
    pred, history = evaluate(add_road(raw, road), pairs)
    metrics = metric_rows(pred)
    # DR CatBoost is the agreed production model; others remain comparisons.
    winner = "M3_catboost"
    expanded = candidates.loc[candidates.index.repeat(10)].reset_index(drop=True)
    expanded["section"] = list(SECTIONS) * len(candidates)
    final = ModelSuite().fit(data).predict(expanded, history)
    output = pd.concat([expanded, final], axis=1)
    output["selected_model"] = winner
    output["predicted_sec"] = output[winner]
    output["pb_fallback"] = ~usable(expanded)
    output.to_csv(args.output / "candidate_predictions.csv", index=False)
    pred.to_csv(args.output / "validation_predictions.csv", index=False)
    metrics.to_csv(args.output / "metrics.csv", index=False)
    group_metrics(pred, "year").to_csv(args.output / "metrics_by_year.csv", index=False)
    group_metrics(pred, "section").to_csv(args.output / "metrics_by_section.csv", index=False)
    subset_metrics(pred).to_csv(args.output / "metrics_by_subset.csv", index=False)
    team_metrics(pred).to_csv(args.output / "team_metrics_conditional.csv", index=False)
    inputs = [
        args.processed / f for f in ("entries.csv", "personal_bests.csv", "race_results.csv")
    ] + [args.profiles]
    has_road = lambda f: int(f[ROAD_FEATURES].notna().any(axis=1).sum())  # noqa: E731
    summary = {
        "data_quality": quality,
        "converter_log10000_on_log5000": {"intercept": converter[0], "slope": converter[1]},
        "converter_by_validation_year": {
            str(year): {
                "prior_pairs": int((pairs.index.get_level_values("year") < year).sum()),
                "intercept": converter_for_year(pairs, year)[0],
                "slope": converter_for_year(pairs, year)[1],
            }
            for year in range(2021, 2027)
        },
        "road_rows": {"history_with_road": has_road(data), "candidates_with_road": has_road(candidates)},
        "estimated_10000": {"history": int(data.is_10000_estimated.sum()),
                            "candidates": int(candidates.is_10000_estimated.sum())},
        "candidate_count": len(candidates),
        "candidate_predictions": len(output),
        "candidate_raw_pb_missing": int(candidates[RAW_PB].isna().all(axis=1).sum()),
        "candidate_pb_fallback_count": int((~usable(candidates)).sum()),
        "history_corrected_validation_rows": int(pred.history_count.sum()),
        "history_corrected_candidate_rows": int(output.history_count.sum()),
        "selected_model": winner,
        "selection_years": [2022, 2023, 2024, 2025], "holdout_year": 2026,
        "ridge_alpha": RIDGE_ALPHA, "history_weight": HISTORY_WEIGHT, "seed": SEED,
        "inputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
    }
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    print(metrics.pivot(index="model", columns="period", values="mae_sec").round(2).to_string())
    print(json.dumps(summary, ensure_ascii=False, indent=2))
