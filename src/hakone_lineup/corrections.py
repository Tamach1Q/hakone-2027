"""Past-only same-leg and shrunk team effects on chronological forecasts."""
from dataclasses import replace

import numpy as np
import pandas as pd


def apply_corrections(groups, mountain=0.75, flat=0.25, shrink=3.0):
    """Preserve base ability; append a section-specific utility feature.

    Only complete, matched historical team-years contribute residuals.
    Store centered base residuals for the most recent same-leg performance;
    estimate team effects from year-centered, individually adjusted residuals.
    """
    last, team_history, corrected, audit = {}, {}, [], []
    legs = np.arange(10)
    weights = np.full(10, flat)
    weights[4:6] = mountain
    for year in sorted({g.year for g in groups}):
        current = [g for g in groups if g.year == year]
        pending = []
        for g in current:
            individual = np.array([[last.get((ident, s), 0.0) * weights[s]
                                    for s in legs] for ident in g.players.identity])
            past = team_history.get(g.team, [])
            team = sum(past) / (len(past) + shrink) if past else 0.0
            features = np.concatenate([g.features, np.clip(-individual / 60, -3, 3)[..., None]], axis=2)
            corrected.append(replace(g, times=g.times + individual + team, features=features))
            for i, ident in enumerate(g.players.identity):
                for s in legs:
                    audit.append({"year": year, "team": g.team, "identity": ident,
                                  "section": s+1, "base_sec": g.times[i, s],
                                  "individual_sec": individual[i, s], "team_sec": team,
                                  "team_prior_years": len(past)})
            if g.actual is not None:
                r = g.observed - g.times[g.actual, legs]
                pending.append((g, r, r - individual[g.actual, legs]))
        if pending:
            annual_base = np.mean([r for _, r, _ in pending])
            annual_individual = np.mean([r for _, _, r in pending])
            for g, base, adjusted in pending:
                for s, i in enumerate(g.actual):
                    last[(g.players.iloc[i].identity, s)] = base[s] - annual_base
                team_history.setdefault(g.team, []).append(float(adjusted.mean() - annual_individual))
    return corrected, pd.DataFrame(audit)
