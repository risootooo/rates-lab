"""
Vanilla interest-rate swaps on a single bootstrapped curve.

Documented simplification (single-curve framework, pre-2008 style and
still the standard teaching model): the same curve is used both to
project floating rates and to discount.  Fixed leg pays semi-annually,
floating leg pays semi-annually on the same dates, so the floating leg
telescopes: PV(float) = N * (DF(start) - DF(end)).
"""
from __future__ import annotations

import numpy as np

from .curve import Curve


def payment_times(start: float, end: float, freq: float = 0.5) -> np.ndarray:
    n = int(round((end - start) / freq))
    return start + freq * np.arange(1, n + 1)


def annuity(curve: Curve, start: float, end: float, freq: float = 0.5) -> float:
    """PV of 1 unit of fixed coupon per year: sum tau_i * DF(T_i)."""
    times = payment_times(start, end, freq)
    return float(np.sum(freq * curve.discount(times)))


def float_leg_pv(curve: Curve, start: float, end: float, notional: float = 1.0,
                 freq: float = 0.5) -> float:
    times = payment_times(start, end, freq)
    prev = np.concatenate([[start], times[:-1]])
    forwards = (curve.discount(prev) / curve.discount(times) - 1.0) / freq
    return float(notional * np.sum(freq * forwards * curve.discount(times)))


def par_swap_rate(curve: Curve, start: float, end: float, freq: float = 0.5) -> float:
    """Fixed rate (decimal) that makes the swap NPV zero at inception."""
    a = annuity(curve, start, end, freq)
    fl = float_leg_pv(curve, start, end, 1.0, freq)
    return fl / a


def swap_npv(curve: Curve, start: float, end: float, fixed_rate: float,
             notional: float = 1.0, payer: bool = True, freq: float = 0.5) -> float:
    """NPV of a seasoned swap. payer=True pays fixed, receives floating."""
    fl = float_leg_pv(curve, start, end, notional, freq)
    fx = notional * fixed_rate * annuity(curve, start, end, freq)
    return (fl - fx) if payer else (fx - fl)


def dv01(curve: Curve, start: float, end: float, fixed_rate: float = None,
         notional: float = 1.0, payer: bool = True, freq: float = 0.5,
         bump_bp: float = 1.0) -> float:
    """Parallel DV01: NPV change for a +1bp parallel shift of zero rates."""
    if fixed_rate is None:
        fixed_rate = par_swap_rate(curve, start, end, freq)
    bumped = curve.with_zero_shift(bump_bp / 1e4)
    return swap_npv(bumped, start, end, fixed_rate, notional, payer, freq) - \
        swap_npv(curve, start, end, fixed_rate, notional, payer, freq)


# Default key-rate buckets (years) used across the lab
KEY_RATE_BUCKETS = [0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0]


def _hat_weights(times: np.ndarray, centre: float, buckets) -> np.ndarray:
    """Triangular (hat) weight of a bump centred at `centre` for each pillar time."""
    b = np.asarray(buckets, dtype=float)
    w = np.zeros_like(times, dtype=float)
    idx = int(np.argmin(np.abs(b - centre)))
    left = b[idx - 1] if idx > 0 else 0.0
    right = b[idx + 1] if idx < len(b) - 1 else b[idx] + (b[idx] - left)
    for i, t in enumerate(times):
        if t <= centre:
            w[i] = 0.0 if centre == left else max(0.0, (t - left) / (centre - left)) if t >= left else 0.0
            if t < left:
                w[i] = 0.0
        else:
            w[i] = max(0.0, (right - t) / (right - centre)) if t <= right else 0.0
    return w


def bumped_curve_keyrate(curve: Curve, centre: float, bump_bp: float = 1.0,
                         buckets=KEY_RATE_BUCKETS) -> Curve:
    """Curve with a localised (hat-shaped) zero-rate bump at one bucket."""
    w = _hat_weights(curve.times, centre, buckets)
    shift = (bump_bp / 1e4) * w
    zero = -np.log(curve.dfs) / curve.times
    new_dfs = np.exp(-(zero + shift) * curve.times)
    return Curve(curve.times, new_dfs, interp=curve.interp,
                 label=f"{curve.label} KR@{centre}y")


def key_rate_dv01(curve: Curve, start: float, end: float, fixed_rate: float = None,
                  notional: float = 1.0, payer: bool = True, freq: float = 0.5,
                  buckets=KEY_RATE_BUCKETS, bump_bp: float = 1.0) -> dict:
    """{bucket_years: NPV change} for a +1bp localised bump at each bucket."""
    if fixed_rate is None:
        fixed_rate = par_swap_rate(curve, start, end, freq)
    base = swap_npv(curve, start, end, fixed_rate, notional, payer, freq)
    out = {}
    for b in buckets:
        bc = bumped_curve_keyrate(curve, b, bump_bp, buckets)
        out[b] = swap_npv(bc, start, end, fixed_rate, notional, payer, freq) - base
    return out
