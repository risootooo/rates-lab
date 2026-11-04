"""
Curve dynamics on real historical par-yield data.

Reproduces the classic Litterman & Scheinkman (1991) result -- level,
slope and curvature explain almost all yield-curve movement -- on the
real recent Treasury history in data/, and turns it into a hedging
lesson: a level-only (single DV01) hedge leaves measurable key-rate
residuals when the curve twists.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def curve_pca(history: pd.DataFrame, tenors: list) -> dict:
    """
    PCA of DAILY CHANGES in par yields.

    history: DataFrame indexed by date with one column per tenor label.
    Returns variance shares, loadings (sign-normalised so the level
    factor loads positively), and factor labels assigned from loading
    shapes (monotone sign pattern diagnostics).
    """
    Y = history[tenors].dropna().astype(float)
    changes = np.diff(Y.values, axis=0)
    X = changes - changes.mean(axis=0)
    cov = np.cov(X, rowvar=False)
    evals, evecs = np.linalg.eigh(cov)
    order = np.argsort(evals)[::-1]
    evals, evecs = evals[order], evecs[:, order]
    shares = evals / evals.sum()
    loadings = {}
    for i in range(min(3, evecs.shape[1])):
        v = evecs[:, i].copy()
        if v.sum() < 0:
            v = -v
        loadings[f"PC{i+1}"] = dict(zip(tenors, np.round(v, 4)))
    # Label PCs from loading shapes (robust diagnostics, no corr-vs-constant):
    #   level     -> loadings (almost) all one sign
    #   slope     -> loadings track the tenor axis (one sign change)
    #   curvature -> loadings track a hump (two sign changes)
    grid = np.linspace(-1, 1, len(tenors))
    quad = grid**2 - np.mean(grid**2)

    def _corr(a, b):
        if np.std(a) == 0 or np.std(b) == 0:
            return 0.0
        return float(abs(np.corrcoef(a, b)[0, 1]))

    shapes = []
    for i in range(min(3, evecs.shape[1])):
        v = evecs[:, i] * (1 if evecs[:, i].sum() >= 0 else -1)
        same_sign = float(np.mean(np.sign(v) == np.sign(np.median(v))))
        shapes.append({"same_sign_share": same_sign,
                       "corr_slope": _corr(v, grid),
                       "corr_curve": _corr(v, quad)})
    labels = ["level" if s["same_sign_share"] >= 0.8 else "mixed" for s in shapes]
    rest = [i for i in range(len(labels)) if labels[i] != "level"]
    if len(rest) == 2:
        slope_i = rest[int(np.argmax([shapes[i]["corr_slope"] for i in rest]))]
        for i in rest:
            labels[i] = "slope" if i == slope_i else "curvature"
    return {
        "n_days": int(Y.shape[0]),
        "n_changes": int(changes.shape[0]),
        "variance_share": {f"PC{i+1}": float(shares[i]) for i in range(len(shares))},
        "variance_share_top3": [float(s) for s in shares[:3]],
        "loadings": loadings,
        "labels": labels,
        "tenors": tenors,
    }


def hedge_residual(curve, hedge_from=(0.0, 2.0), target=(0.0, 10.0)):
    """
    Hedge `target` swap's parallel DV01 using only the `hedge_from` swap.
    Returns hedge notional ratio and the residual key-rate DV01 profile
    (per 1.0 target notional) -- what a level-only hedge cannot remove.
    """
    from .swaps import dv01, key_rate_dv01, par_swap_rate
    d_target = dv01(curve, *target)
    d_hedge = dv01(curve, *hedge_from)
    ratio = d_target / d_hedge  # hedge notional per unit target notional
    kr_t = key_rate_dv01(curve, *target)
    kr_h = key_rate_dv01(curve, *hedge_from)
    residual = {b: kr_t[b] - ratio * kr_h[b] for b in kr_t}
    # Twist scenario a level hedge cannot see: long-end bucket +1bp while
    # the hedge bucket moves -1bp (a 2s10s steepener across the two buckets).
    b_long = max(target[1], hedge_from[1])
    b_short = min(target[1], hedge_from[1])
    twist = residual.get(b_long, 0.0) * 1.0 + residual.get(b_short, 0.0) * -1.0
    return {
        "hedge_ratio": float(ratio),
        "target_dv01": float(d_target),
        "hedge_dv01": float(d_hedge),
        "residual_key_rate_dv01": {str(k): float(v) for k, v in residual.items()},
        "residual_net_dv01": float(sum(residual.values())),
        "residual_gross": float(sum(abs(v) for v in residual.values())),
        "target_gross_kr": float(sum(abs(v) for v in kr_t.values())),
        "twist_pnl_per_bp": float(twist),
        "twist_buckets": [b_short, b_long],
    }
