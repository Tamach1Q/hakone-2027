"""Expanding-window evaluation; reserve 2026 as a final conditional holdout."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .data import SECTIONS
from .models import MODEL_NAMES, ModelSuite


def evaluate(data: pd.DataFrame):
    historical = []
    predictions = []
    for year in range(2021, 2027):
        train = data[data.year < year]
        test = data[data.year == year].copy()
        history = pd.concat(historical, ignore_index=True) if historical else None
        pred = ModelSuite().fit(train, catboost=year >= 2022).predict(test, history)
        # Store the residual only after the target-year prediction.
        record = test[["year", "identity", "section"]].copy()
        record["residual_sec"] = test.time_sec - pred.M2_ridge
        historical.append(record)
        if year >= 2022:
            predictions.append(pd.concat([test, pred], axis=1))
    return pd.concat(predictions, ignore_index=True), pd.concat(historical, ignore_index=True)


def metric_rows(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for model in MODEL_NAMES:
        for period, subset in [
            ("selection_2022_2025", predictions[predictions.year < 2026]),
            ("holdout_2026", predictions[predictions.year == 2026]),
            ("all_2022_2026", predictions),
        ]:
            error = subset[model] - subset.time_sec
            rows.append({
                "model": model, "period": period, "n": len(subset),
                "mae_sec": error.abs().mean(), "rmse_sec": np.sqrt((error**2).mean()),
                "bias_sec": error.mean(),
            })
    return pd.DataFrame(rows)


def group_metrics(predictions: pd.DataFrame, group: str) -> pd.DataFrame:
    rows = []
    for value, part in predictions.groupby(group):
        for model in MODEL_NAMES:
            err = part[model] - part.time_sec
            rows.append({
                group: value, "model": model, "n": len(part),
                "mae_sec": err.abs().mean(), "rmse_sec": np.sqrt((err**2).mean()),
            })
    return pd.DataFrame(rows)


def team_metrics(predictions: pd.DataFrame) -> pd.DataFrame:
    """Rank only teams with all ten unique observed legs; not lineup validation."""
    rows = []
    for year, subset in predictions.groupby("year"):
        complete = [
            part for _, part in subset.groupby("team")
            if len(part) == 10 and set(part.section) == set(SECTIONS)
        ]
        if len(complete) < 2:
            continue
        totals = pd.concat(complete).groupby("team")[["time_sec", *MODEL_NAMES]].sum()
        for model in MODEL_NAMES:
            actual_top = set(totals.time_sec.nsmallest(10).index)
            predicted_top = set(totals[model].nsmallest(10).index)
            # Constant forecasts or boundary ties cannot determine top-ten ranks.
            ordered = totals[model].sort_values()
            constant = np.ptp(ordered.to_numpy()) < 1e-8
            tied_boundary = len(ordered) > 10 and np.isclose(
                ordered.iloc[9], ordered.iloc[10], rtol=0, atol=1e-8,
            )
            correlation = np.nan if constant else spearmanr(totals[model], totals.time_sec).statistic
            overlap = np.nan if constant or tied_boundary else len(actual_top & predicted_top)
            rows.append({
                "year": year, "model": model, "complete_teams": len(totals),
                "team_mae_sec": (totals[model] - totals.time_sec).abs().mean(),
                "spearman": correlation, "top10_overlap": overlap,
            })
    return pd.DataFrame(rows)
