"""Train, backtest and simulate provisional Hakone lineups."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .calibration import correction, residual_pools, residuals, select_correction
from .data import FEATURES, MODELS, build_groups, forecast
from .gibbs import Gibbs, fit, optimal

LEGS = np.arange(10)


def evaluate(groups, models=None, features=None):
    models = MODELS if models is None else models
    features = FEATURES if features is None else features
    rows, coefficients = [], []
    for year in range(2023, 2027):
        train = [g for g in groups if g.year < year]
        test = [g for g in groups if g.year == year]
        betas = {m: fit(train, k) for m, k in models.items()}
        for model, beta in betas.items():
            coefficients.extend({"year": year, "model": model, "feature": name, "beta": val}
                                for name, val in zip(features, beta))
        for g in test:
            for m in ["L0", *models]:
                u = -g.times if m == "L0" else g.features[:, :, :models[m]] @ betas[m]
                order = optimal(u)
                if m == "L0":
                    p = np.zeros_like(g.times)
                    p[order, LEGS] = 1
                    nll = np.nan
                else:
                    dist = Gibbs(u)
                    p = dist.marginals()[0]
                    nll = float(dist.log_z[0] - u[g.actual, LEGS].sum())
                truth = np.zeros_like(p)
                truth[g.actual, LEGS] = 1
                rows.append({"year": year, "team": g.team, "model": m,
                             "runners_hit": len(set(order) & set(g.actual)),
                             "legs_hit": int((order == g.actual).sum()),
                             "mountain_hit": int((order[4:6] == g.actual[4:6]).sum()),
                             "expected_runners_hit": p.sum(axis=1)[g.actual].sum(),
                             "expected_legs_hit": p[g.actual, LEGS].sum(), "nll": nll,
                             "runner_brier": np.mean((p.sum(axis=1) - truth.sum(axis=1))**2),
                             "leg_brier": np.mean(np.sum((p - truth)**2, axis=0)),
                             "expected_sec": (p * g.times).sum(),
                             "oracle_sec": g.times[g.actual, LEGS].sum(),
                             "actual_sec": g.observed.sum()})
    return pd.DataFrame(rows), pd.DataFrame(coefficients)


def summarize_validation(rows):
    results = []
    for (year, model), d in rows.groupby(["year", "model"]):
        result = {"year": year, "model": model, "teams": len(d)}
        for col in ["runners_hit", "legs_hit", "mountain_hit", "expected_runners_hit",
                    "expected_legs_hit", "nll", "runner_brier", "leg_brier"]:
            result[col] = d[col].mean()
        result.update(team_mae_sec=(d.expected_sec - d.actual_sec).abs().mean(),
                      oracle_mae_sec=(d.oracle_sec - d.actual_sec).abs().mean(),
                      lineup_delta_sec=(d.expected_sec - d.oracle_sec).mean(),
                      spearman=spearmanr(d.expected_sec, d.actual_sec).statistic)
        results.append(result)
    return pd.DataFrame(results)


def simulate(groups, beta, model, raw, window, count, seed, sample_sink=None):
    """Simulate races. If sample_sink is a dict with "keep": n, the first n races'
    per-team, per-leg times are stored in sample_sink["times"] (races x teams x legs).
    Storing samples does not change the random stream, so results are identical."""
    rng = np.random.default_rng(seed)
    team_pool, race_pool = residual_pools(raw, window)
    shared = race_pool[rng.integers(len(race_pool), size=count)]
    adjustment = correction(raw, 2027, window)
    total = np.empty((count, len(groups)))
    first, second = np.empty_like(total), np.empty_like(total)
    probability, orders = [], []
    keep = min(int(sample_sink.get("keep", 0)), count) if sample_sink is not None else 0
    if keep:
        sample_sink["times"] = np.empty((keep, len(groups), len(LEGS)), dtype=np.float32)
        sample_sink["teams"] = [g.team for g in groups]
    for j, g in enumerate(groups):
        u = g.features[:, :, :len(beta)] @ beta
        dist = Gibbs(u)
        p = dist.marginals()[0]
        order = optimal(u)
        for i, player in g.players.iterrows():
            row = {"team": g.team, "name": player["name"], "identity": player.identity,
                   "start_probability": p[i].sum()}
            row.update({f"leg_{s+1}": p[i, s] for s in LEGS})
            probability.append(row)
        for s, i in enumerate(order):
            orders.append({"team": g.team, "section": s+1, "name": g.players.iloc[i]["name"],
                           "predicted_sec": g.times[i, s]+adjustment, "probability": p[i, s]})
        for start in range(0, count, 20000):
            end = min(count, start + 20000)
            sampled = dist.sample(end-start, rng)
            noise = team_pool[rng.integers(len(team_pool), size=end-start)] + shared[start:end]
            times = g.times[sampled, LEGS] + adjustment + noise
            if start < keep:
                stop = min(end, keep)
                sample_sink["times"][start:stop, j] = times[:stop - start]
            first[start:end, j] = times[:, :5].sum(axis=1)
            second[start:end, j] = times[:, 5:].sum(axis=1)
            total[start:end, j] = times.sum(axis=1)
    # Randomize exact ties, avoiding systematic alphabetical preference.
    ranks = np.argsort(np.argsort(total + rng.uniform(0, 1e-7, total.shape), axis=1), axis=1) + 1
    first_win = np.argmin(first + rng.uniform(0, 1e-7, first.shape), axis=1)
    second_win = np.argmin(second + rng.uniform(0, 1e-7, second.shape), axis=1)
    results, rank_rows = [], []
    for j, g in enumerate(groups):
        r = ranks[:, j]
        results.append({"team": g.team, "win_probability": np.mean(r == 1),
                        "seed_probability": np.mean(r <= 10), "expected_rank": r.mean(),
                        "first_day_win_probability": np.mean(first_win == j),
                        "second_day_win_probability": np.mean(second_win == j),
                        "mean_sec": total[:, j].mean(),
                        **{f"p{q}_sec": np.percentile(total[:, j], q) for q in [5, 50, 95]}})
        rank_rows.extend({"team": g.team, "rank": k, "probability": np.mean(r == k)}
                         for k in range(1, len(groups)+1))
    return (pd.DataFrame(results).sort_values("expected_rank"), pd.DataFrame(rank_rows),
            pd.DataFrame(probability), pd.DataFrame(orders))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("outputs/lineup"))
    parser.add_argument("--simulations", type=int, default=200000)
    parser.add_argument("--seed", type=int, default=2027)
    args = parser.parse_args()
    if args.simulations < 1:
        parser.error("--simulations must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    predictions, history, quality = forecast(args.processed, args.profiles)
    groups, skipped = build_groups(predictions, history)
    historical = [g for g in groups if g.actual is not None]
    future = [g for g in groups if g.year == 2027]
    raw = residuals(historical)
    window, bias = select_correction(raw)
    rows, coeff = evaluate(historical)
    # Select by joint log likelihood in 2023–25; report 2026 separately.
    selection = rows[(rows.year < 2026) & rows.model.ne("L0")].groupby("model").nll.mean()
    model = str(selection.idxmin())
    beta = fit(historical, MODELS[model])
    results, ranks, probabilities, orders = simulate(future, beta, model, raw, window,
                                                     args.simulations, args.seed)
    tables = {"historical_candidate_predictions": predictions[predictions.year < 2027],
              "candidate_predictions": predictions[predictions.year == 2027],
              "validation_detail": rows, "validation_by_year": summarize_validation(rows),
              "validation_coefficients": coeff, "annual_bias": bias, "residuals": raw,
              "coefficients": pd.DataFrame({"feature": FEATURES[:len(beta)], "beta": beta}),
              "team_forecast": results, "rank_distribution": ranks,
              "lineup_probabilities": probabilities, "map_lineups": orders}
    for name, table in tables.items():
        table.to_csv(args.output / f"{name}.csv", index=False)
    inputs = [args.processed / f for f in ["entries.csv", "personal_bests.csv", "race_results.csv"]] + [args.profiles]
    summary = {"model": model, "penalty": 1.0, "seed": args.seed,
               "simulations": args.simulations, "annual_window": window,
               "annual_correction_sec": correction(raw, 2027, window), "data_quality": quality,
               "historical_groups_by_year": pd.Series([g.year for g in historical]).value_counts().sort_index().to_dict(),
               "excluded_groups": skipped, "candidate_count": sum(len(g.players) for g in future),
               "inputs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
               "limitations": ["Provisional pools differ from official rosters",
                               "Conditional on all teams finishing; empirical residual model",
                               "No coach-specific, mountain time correction or announced-lineup model"]}
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(results.to_string(index=False))
    print(json.dumps(summary, ensure_ascii=False, indent=2))

