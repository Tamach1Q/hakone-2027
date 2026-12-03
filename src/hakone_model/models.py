"""Five comparable conditional leg-time models."""
from __future__ import annotations

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .data import FEATURES, PB_COLUMNS, SECTIONS

MODEL_NAMES = ("M0_mean", "M1_ols", "M2_ridge", "M3_catboost", "M4_history")
RIDGE_ALPHA = 10.0
HISTORY_WEIGHT = 0.5
SEED = 2027


def usable(frame: pd.DataFrame) -> pd.Series:
    return frame[PB_COLUMNS].notna().any(axis=1)


def linear_model(ridge: bool):
    regression = Ridge(alpha=RIDGE_ALPHA) if ridge else LinearRegression()
    return make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True), StandardScaler(), regression,
    )


def leg_features(frame: pd.DataFrame) -> pd.DataFrame:
    x = frame[FEATURES].copy()
    x["section"] = frame.section.astype(str)
    return x


class ModelSuite:
    """Fit each estimator on the same historical cutoff."""

    def fit(self, train: pd.DataFrame, *, catboost: bool = True):
        self.means = train.groupby("section").time_sec.mean()
        self.linear = {}
        for section in SECTIONS:
            subset = train[(train.section == section) & usable(train)]
            if subset.empty:
                raise ValueError(f"No usable training records for section {section}")
            for model_id, ridge in [("M1_ols", False), ("M2_ridge", True)]:
                self.linear[model_id, section] = linear_model(ridge).fit(
                    subset[FEATURES], subset.time_sec,
                )
        self.cat = None
        if catboost:
            fit = train[usable(train)]
            self.cat = CatBoostRegressor(
                iterations=350, depth=4, learning_rate=0.04,
                loss_function="RMSE", random_seed=SEED,
                thread_count=2, verbose=False, allow_writing_files=False,
            )
            self.cat.fit(
                leg_features(fit), fit.time_sec - fit.section.map(self.means),
                cat_features=["section"],
            )
        return self

    def predict(self, frame: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
        out = pd.DataFrame(index=frame.index)
        out["M0_mean"] = frame.section.map(self.means).astype(float)
        valid = usable(frame)
        for model_id in ("M1_ols", "M2_ridge"):
            out[model_id] = out.M0_mean
            for section in SECTIONS:
                mask = valid & frame.section.eq(section)
                if mask.any():
                    out.loc[mask, model_id] = self.linear[model_id, section].predict(
                        frame.loc[mask, FEATURES],
                    )
        if self.cat is not None:
            out["M3_catboost"] = out.M0_mean
            if valid.any():
                out.loc[valid, "M3_catboost"] = (
                    out.loc[valid, "M0_mean"] + self.cat.predict(leg_features(frame.loc[valid]))
                )
        out["M4_history"] = out.M2_ridge
        out["history_count"] = 0
        if history is not None and not history.empty:
            # Historical residuals are out-of-year predictions only. Keep the
            # latest same-leg residual and shrink it; no cross-leg inference.
            if history.year.max() >= frame.year.min():
                raise ValueError("History contains target-year or future information")
            h = history[history.identity.ne("")].sort_values("year")
            h = h.drop_duplicates(["identity", "section"], keep="last")
            lookup = h.set_index(["identity", "section"]).residual_sec
            keys = pd.MultiIndex.from_frame(frame[["identity", "section"]])
            residual = lookup.reindex(keys).to_numpy()
            available = np.isfinite(residual) & frame.identity.ne("").to_numpy() & valid.to_numpy()
            out.loc[available, "M4_history"] += HISTORY_WEIGHT * residual[available]
            out.loc[available, "history_count"] = 1
        return out
