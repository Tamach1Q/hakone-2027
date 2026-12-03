"""Exact Gibbs assignment with occupied-section bitmasks."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment, minimize


class Gibbs:
    """Batch partition functions; negative infinity disables an edge."""

    def __init__(self, utility):
        u = np.asarray(utility, dtype=float)
        if u.ndim == 2:
            u = u[None, :, :]
        if u.ndim != 3 or not 1 <= u.shape[2] <= 10 or u.shape[1] < u.shape[2]:
            raise ValueError("Expected groups x players x sections")
        if np.isnan(u).any() or np.isposinf(u).any():
            raise ValueError("Invalid utility")
        g, self.n, self.s = u.shape
        self.full = (1 << self.s) - 1
        masks = np.arange(self.full + 1)
        self.edges = [(masks[(masks & (1 << j)) == 0], 1 << j) for j in range(self.s)]
        shift = u.max(axis=1)
        if not np.isfinite(shift).all():
            raise ValueError("Empty section")
        self.w = np.exp(u - shift[:, None, :])
        self.f = np.zeros((self.n + 1, g, self.full + 1))
        self.f[0, :, 0] = 1
        for i in range(self.n):
            prev, cur = self.f[i], self.f[i + 1]
            cur[:] = prev
            for j, (lo, bit) in enumerate(self.edges):
                cur[:, lo + bit] += prev[:, lo] * self.w[:, i, j, None]
        self.z = self.f[-1, :, self.full]
        if (self.z <= 0).any() or not np.isfinite(self.z).all():
            raise ValueError("Infeasible assignment or numerical underflow")
        self.log_z = np.log(self.z) + shift.sum(axis=1)

    def marginals(self):
        """Exact edge probabilities from forward and backward tables."""
        p = np.zeros_like(self.w)
        back = np.zeros((len(self.z), self.full + 1))
        back[:, self.full] = 1
        for i in range(self.n - 1, -1, -1):
            prev = back.copy()
            for j, (lo, bit) in enumerate(self.edges):
                v = back[:, lo + bit] * self.w[:, i, j, None]
                p[:, i, j] = (self.f[i][:, lo] * v).sum(axis=1) / self.z
                prev[:, lo] += v
            back = prev
        return p

    def sample(self, count, rng):
        """Draw legal orders; result is player indices in section order."""
        if len(self.z) != 1 or count < 1:
            raise ValueError("Sampling requires one group and positive count")
        out = np.full((count, self.s), -1, dtype=np.int16)
        masks = np.full(count, self.full, dtype=np.int32)
        for i in range(self.n - 1, -1, -1):
            active = np.flatnonzero(masks)
            if not len(active):
                break
            m, prev = masks[active], self.f[i, 0]
            weights = np.empty((len(active), self.s + 1))
            weights[:, 0] = prev[m]
            for j in range(self.s):
                bit = 1 << j
                weights[:, j + 1] = np.where(m & bit, prev[m ^ bit] * self.w[0, i, j], 0)
            cdf = np.cumsum(weights, axis=1)
            draw = rng.random(len(active)) * cdf[:, -1]
            choice = (draw[:, None] >= cdf).sum(axis=1)
            hit = choice > 0
            rows, legs = active[hit], choice[hit] - 1
            out[rows, legs] = i
            masks[rows] ^= 1 << legs
        if (out < 0).any():
            raise RuntimeError("Incomplete assignment")
        return out


def optimal(utility):
    """MAP assignment, one distinct player per section."""
    players, sections = linear_sum_assignment(utility, maximize=True)
    return players[np.argsort(sections)]


@dataclass
class Group:
    year: int
    team: str
    players: object
    times: np.ndarray
    features: np.ndarray
    actual: np.ndarray | None = None
    observed: np.ndarray | None = None


def fit(groups, columns, penalty=1.0):
    """Penalized joint negative log likelihood and analytic DP gradient."""
    if not groups or any(g.actual is None for g in groups):
        raise ValueError("Complete labeled groups required")
    n, s = max(len(g.times) for g in groups), groups[0].times.shape[1]
    x = np.zeros((len(groups), n, s, columns))
    allowed = np.zeros(x.shape[:3], dtype=bool)
    target = np.zeros(columns)
    for i, group in enumerate(groups):
        k = len(group.times)
        x[i, :k] = group.features[:, :, :columns]
        allowed[i, :k] = True
        target += x[i, group.actual, np.arange(s)].sum(axis=0)

    def objective(beta):
        u = np.einsum("gnsd,d->gns", x, beta)
        dist = Gibbs(np.where(allowed, u, -np.inf))
        loss = dist.log_z.sum() - target @ beta + penalty * (beta @ beta) / 2
        grad = np.einsum("gns,gnsd->d", dist.marginals(), x) - target + penalty * beta
        return loss, grad

    result = minimize(objective, np.zeros(columns), jac=True, method="L-BFGS-B",
                      bounds=[(-6, 6)] * columns, options={"maxiter": 150, "ftol": 1e-9})
    if not result.success:
        raise RuntimeError(f"Lineup fit failed: {result.message}")
    return result.x
