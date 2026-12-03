"""Reproducible command-line entry point."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from .data import SECTIONS, load_candidates, load_history
from .evaluation import evaluate, group_metrics, metric_rows, team_metrics
from .models import HISTORY_WEIGHT, RIDGE_ALPHA, SEED, ModelSuite, usable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("outputs/models"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data, quality = load_history(args.processed)
    candidates = load_candidates(args.profiles)
    pred, history = evaluate(data)
    metrics = metric_rows(pred)
    selection = metrics[metrics.period.eq("selection_2022_2025")]
    winner = selection.sort_values(["mae_sec", "model"]).iloc[0].model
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
    team_metrics(pred).to_csv(args.output / "team_metrics_conditional.csv", index=False)
    inputs = [
        args.processed / f for f in ("entries.csv", "personal_bests.csv", "race_results.csv")
    ] + [args.profiles]
    summary = {
        "data_quality": quality,
        "candidate_count": len(candidates),
        "candidate_predictions": len(output),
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
