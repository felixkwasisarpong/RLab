"""Small statistics helpers projects can import: scenario-level bootstrap CIs."""
from __future__ import annotations

import numpy as np


def boot_ci(values_by_key: dict, stat=None, n_resamples=2000, ci=0.95, seed=0):
    """values_by_key: {key: value}. Resamples keys (clusters) with replacement.
    Returns (point, lo, hi). NaNs are ignored by the default statistic (nanmean)."""
    stat = stat or (lambda x: float(np.nanmean(x)) if len(x) else float("nan"))
    keys = list(values_by_key)
    if not keys:
        return float("nan"), float("nan"), float("nan")
    vals = np.array([values_by_key[k] for k in keys], dtype=float)
    rng = np.random.default_rng(seed)
    point = stat(vals)
    idx = rng.integers(0, len(vals), size=(n_resamples, len(vals)))
    boots = np.array([stat(vals[i]) for i in idx])
    lo, hi = np.nanpercentile(boots, [(1 - ci) / 2 * 100, (1 + ci) / 2 * 100])
    return float(point), float(lo), float(hi)
