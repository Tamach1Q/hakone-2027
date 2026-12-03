"""Run v0.4 while retaining v0.3 as a reproducible baseline."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from hakone_model.data import load_history

from .calibration import correction, residuals, select_correction
from .cli import evaluate, simulate, summarize_validation
from .corrections import apply_corrections
from .data import FEATURES, MODELS, build_groups, forecast
from .gibbs import fit

V4_MODELS = {**MODELS, "L4": 17}
V4_FEATURES = [*FEATURES, "same_leg_time_advantage"]


def time_validation(base, corrected):
    rows = []
    for label, groups in [("base", base), ("individual_team", corrected)]:
        r = residuals(groups)
        for year, d in r.groupby("year"):
            centered = d.residual_sec - d.residual_sec.mean()
            totals = d.assign(centered=centered).groupby("team").centered.sum()
            gs = [g for g in groups if g.year == year and g.actual is not None]
            pred = [g.times[g.actual, np.arange(10)].sum() for g in gs]
            actual = [g.observed.sum() for g in gs]
            rows.append({"variant": label, "year": year, "teams": len(gs),
                         "centered_leg_mae": centered.abs().mean(),
                         "centered_team_mae": totals.abs().mean(),
                         "spearman": spearmanr(pred, actual).statistic})
    return pd.DataFrame(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--processed", type=Path, default=Path("data/processed"))
    p.add_argument("--profiles", type=Path, required=True)
    p.add_argument("--output", type=Path, default=Path("outputs/lineup_v04"))
    p.add_argument("--simulations", type=int, default=200000)
    p.add_argument("--seed", type=int, default=2027)
    p.add_argument("--samples", type=int, default=0,
                   help="Save the first N simulated races (team x leg times) for the public explorer")
    p.add_argument("--data-as-of", help="Input data cutoff date (YYYY-MM-DD); omit if unknown")
    p.add_argument("--cached-v03", type=Path, help="Reuse v0.3 forecasts after checking input hashes")
    args = p.parse_args()
    if args.data_as_of:
        from datetime import date

        try:
            date.fromisoformat(args.data_as_of)
        except ValueError:
            p.error("--data-as-of must be a valid ISO date")
    if args.simulations < 1:
        p.error("--simulations must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    inputs = [args.processed / f for f in ["entries.csv", "personal_bests.csv", "race_results.csv"]] + [args.profiles]
    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
    if args.cached_v03:
        meta = json.loads((args.cached_v03 / "summary.json").read_text())
        if meta["inputs_sha256"] != hashes:
            raise ValueError("Cached v0.3 forecasts have different input hashes")
        predictions = pd.concat([pd.read_csv(args.cached_v03 / f) for f in
                                 ["historical_candidate_predictions.csv", "candidate_predictions.csv"]], ignore_index=True)
        history, quality = load_history(args.processed)
    else:
        predictions, history, quality = forecast(args.processed, args.profiles)
    base, skipped = build_groups(predictions, history)
    groups, audit = apply_corrections(base)
    individual, _ = apply_corrections(base, shrink=float("inf"))
    hist = [g for g in groups if g.actual is not None]
    future = [g for g in groups if g.year == 2027]
    raw = residuals(hist)
    window, bias = select_correction(raw)
    rows, coeff = evaluate(hist, V4_MODELS, V4_FEATURES)
    selection = rows[(rows.year < 2026) & rows.model.isin(["L3", "L4"])].groupby("model").nll.mean()
    model = str(selection.idxmin())
    time = pd.concat([time_validation(base, groups), time_validation(base, individual).query('variant != "base"').assign(variant="individual")], ignore_index=True)
    # Corrected 2027 leg times per runner, for the dashboard's player view.
    shift = correction(raw, 2027, window)
    candidates = pd.concat([pd.DataFrame({
        "team": g.team, "name": np.repeat(g.players["name"].to_numpy(), 10),
        "grade": np.repeat(g.players.grade.to_numpy(), 10),
        "identity": np.repeat(g.players.identity.to_numpy(), 10),
        "section": np.tile(np.arange(1, 11), len(g.players)),
        "predicted_sec": (g.times + shift).ravel(),
    }) for g in future], ignore_index=True)
    tables = {"candidate_predictions": candidates, "time_validation": time, "validation_detail": rows,
              "validation_by_year": summarize_validation(rows), "validation_coefficients": coeff,
              "annual_bias": bias, "residuals": raw, "corrections": audit}
    for variant in dict.fromkeys([model, "L2", "L3"]):
        print(f"Simulating {variant}: {args.simulations:,} races", flush=True)
        beta = fit(hist, V4_MODELS[variant])
        sink = {"keep": args.samples} if args.samples and variant == model else None
        result = simulate(future, beta, variant, raw, window, args.simulations, args.seed, sink)
        if sink is not None:
            np.savez_compressed(args.output / "race_samples.npz", times=sink["times"],
                                teams=np.array(sink["teams"]))
        prefix = "" if variant == model else variant + "_"
        for name, table in zip(["team_forecast", "rank_distribution", "lineup_probabilities", "map_lineups"], result):
            tables[prefix + name] = table
        tables[prefix + "coefficients"] = pd.DataFrame({"feature": V4_FEATURES[:len(beta)], "beta": beta})
    for name, table in tables.items():
        table.to_csv(args.output / f"{name}.csv", index=False)
    meta = {"version": "0.4", "model": model, "explorer_samples": args.samples, "simulations": args.simulations, "seed": args.seed,
            "data_as_of": args.data_as_of, "candidate_prediction_stage": "corrected",
            "annual_window": window, "annual_correction_sec": correction(raw, 2027, window),
            "mountain_weight": .75, "flat_weight": .25, "team_shrink_years": 3,
            "selection_nll": selection.to_dict(), "inputs_sha256": hashes,
            "data_quality": quality, "excluded_groups": skipped, "candidate_count": sum(len(g.players) for g in future),
            "limitations": ["Exploratory tuning on 2023–26; not an independent test", "All teams finish", "Provisional roster", "No announced-lineup changes"]}
    (args.output / "summary.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(tables["team_forecast"].to_string(index=False))
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
