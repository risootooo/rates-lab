"""
Interest-rate caps and floors as portfolios of Black caplets/floorlets.

Each caplet is a Black-76 call on the simple forward rate for its
period, discounted on the curve and scaled by the period accrual.
The volatility is a flat ASSUMPTION (labelled as such in all outputs);
there is no free source of market cap vols.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm

from .curve import Curve
from .swaps import payment_times


def black_caplet(curve: Curve, t_start: float, t_end: float, strike: float,
                 vol: float, notional: float = 1.0) -> float:
    tau = t_end - t_start
    F = curve.simple_forward(t_start, t_end)
    df = curve.discount(t_end)
    if vol <= 0:
        return notional * tau * df * max(F - strike, 0.0)
    d1 = (np.log(F / strike) + 0.5 * vol**2 * t_start) / (vol * np.sqrt(t_start)) if t_start > 0 else 0.0
    d2 = d1 - vol * np.sqrt(t_start) if t_start > 0 else 0.0
    return float(notional * tau * df * (F * norm.cdf(d1) - strike * norm.cdf(d2)))


def black_floorlet(curve: Curve, t_start: float, t_end: float, strike: float,
                   vol: float, notional: float = 1.0) -> float:
    tau = t_end - t_start
    F = curve.simple_forward(t_start, t_end)
    df = curve.discount(t_end)
    if vol <= 0:
        return notional * tau * df * max(strike - F, 0.0)
    d1 = (np.log(F / strike) + 0.5 * vol**2 * t_start) / (vol * np.sqrt(t_start)) if t_start > 0 else 0.0
    d2 = d1 - vol * np.sqrt(t_start) if t_start > 0 else 0.0
    return float(notional * tau * df * (strike * norm.cdf(-d2) - F * norm.cdf(-d1)))


def cap_price(curve: Curve, start: float, end: float, strike: float, vol: float,
              notional: float = 1.0, freq: float = 0.25) -> float:
    times = payment_times(start, end, freq)
    prev = np.concatenate([[start], times[:-1]])
    return float(sum(black_caplet(curve, s, e, strike, vol, notional)
                     for s, e in zip(prev, times)))


def floor_price(curve: Curve, start: float, end: float, strike: float, vol: float,
                notional: float = 1.0, freq: float = 0.25) -> float:
    times = payment_times(start, end, freq)
    prev = np.concatenate([[start], times[:-1]])
    return float(sum(black_floorlet(curve, s, e, strike, vol, notional)
                     for s, e in zip(prev, times)))
