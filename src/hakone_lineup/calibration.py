"""Chronological annual bias and correlated empirical residuals."""
import numpy as np
import pandas as pd


def residuals(groups):
    rows = []
    for g in groups:
        if g.actual is not None:
            for s, value in enumerate(g.observed - g.times[g.actual, np.arange(10)], 1):
                rows.append({"year": g.year, "team": g.team, "section": s, "residual_sec": value})
    return pd.DataFrame(rows)


def correction(raw, year, window):
    prior = raw[raw.year < year].groupby("year").residual_sec.mean().sort_index()
    return float(prior.tail(window).mean()) if window and len(prior) else 0.0


def select_correction(raw):
    """Compare windows on common years, using only available prior years."""
    rows = []
    for year in sorted(raw.year.unique())[1:]:
        r = raw[raw.year == year].residual_sec
        for w in range(4):
            c = correction(raw, year, w)
            rows.append({"year": year, "window": w, "correction_sec": c,
                         "mae_sec": (r - c).abs().mean(), "bias_sec": (r - c).mean(), "n": len(r)})
    table = pd.DataFrame(rows)
    score = table.assign(total=lambda d: d.mae_sec * d.n).groupby("window")[["total", "n"]].sum()
    return int((score.total / score.n).idxmin()), table


def residual_pools(raw, window):
    """Separate common race-leg shocks from team residual vectors; center both."""
    d = raw.copy()
    d["error"] = d.residual_sec - d.year.map({y: correction(raw, y, window) for y in d.year.unique()})
    annual = d.groupby(["year", "section"]).error.mean().unstack().sort_index()
    d["within"] = d.error - d.set_index(["year", "section"]).index.map(annual.stack())
    teams = d.pivot(index=["year", "team"], columns="section", values="within").dropna().to_numpy()
    shocks = annual.to_numpy()
    return teams - teams.mean(axis=0), shocks - shocks.mean(axis=0)
