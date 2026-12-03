"""Exhaustive small-case reference and chronological correction tests."""
from itertools import permutations

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from hakone_lineup.calibration import correction
from hakone_lineup.gibbs import Gibbs


def test_exact_partition_and_marginals():
    u = np.array([[0.7, 1.2], [0.2, -0.4], [1.0, 0.3]])
    orders = np.array(list(permutations(range(3), 2)))
    scores = u[orders, np.arange(2)].sum(axis=1)
    z = logsumexp(scores)
    p = np.zeros_like(u)
    for order, weight in zip(orders, np.exp(scores-z)):
        p[order, np.arange(2)] += weight
    dist = Gibbs(u)
    np.testing.assert_allclose(dist.log_z, [z])
    np.testing.assert_allclose(dist.marginals()[0], p)
    sampled = dist.sample(30000, np.random.default_rng(7))
    assert (sampled[:, 0] != sampled[:, 1]).all()
    empirical = np.stack([(sampled == i).mean(axis=0) for i in range(3)])
    np.testing.assert_allclose(empirical, p, atol=0.012)


def test_padding_and_forbidden_edge():
    u = np.array([[0., -np.inf], [0., 0.], [-np.inf, -np.inf]])
    d = Gibbs(u)
    np.testing.assert_allclose(d.log_z, [0])
    np.testing.assert_array_equal(d.sample(50, np.random.default_rng(1)), np.tile([0, 1], (50, 1)))


def test_bias_uses_only_previous_years():
    raw = pd.DataFrame({"year": [2022, 2023, 2024], "residual_sec": [-10, -20, 1000]})
    assert correction(raw, 2024, 2) == -15
    assert correction(raw, 2024, 0) == 0
