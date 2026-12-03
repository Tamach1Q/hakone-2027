"""Same-leg and team effects cannot see their own year's outcomes."""
import numpy as np
import pandas as pd

from hakone_lineup.corrections import apply_corrections
from hakone_lineup.gibbs import Group


def group(year, team, residual):
    players = pd.DataFrame({"identity": [f"{team}-{i}" for i in range(10)]})
    times = np.full((10, 10), 4000.0)
    return Group(year, team, players, times, np.zeros((10, 10, 16)),
                 np.arange(10), 4000 + np.asarray(residual, dtype=float))


def test_past_only_and_section_specific():
    a = group(2024, "A", [0, 0, 0, 0, -80, 0, 0, 0, 0, 0])
    b = group(2024, "B", [8] * 10)
    c = group(2025, "A", [1000] * 10)
    corrected, audit = apply_corrections([a, b, c])
    np.testing.assert_allclose(corrected[0].times, a.times)
    np.testing.assert_allclose(corrected[1].times, b.times)
    assert corrected[2].times[4, 4] == 4000 - 60 - 2
    assert corrected[2].times[4, 3] == 3998
    assert corrected[2].features[4, 4, -1] == 1
    assert corrected[2].features[4, 3, -1] == 0
    assert audit.query("year == 2025").team_prior_years.eq(1).all()
    c.observed[:] = -1000
    other, _ = apply_corrections([c, b, a])
    np.testing.assert_allclose(other[-1].times, corrected[-1].times)


def test_no_team_history_and_disabled_team_effect():
    a = group(2024, "A", [-20] * 10)
    b = group(2024, "B", [20] * 10)
    c = group(2025, "C", [0] * 10)
    d = group(2025, "A", [0] * 10)
    corrected, _ = apply_corrections([a, b, c, d], shrink=float("inf"))
    np.testing.assert_allclose(corrected[2].times, c.times)
    assert corrected[3].times[0, 0] == 3995
    assert corrected[3].times[4, 4] == 3985
