"""
Yield-curve construction from US Treasury par yields.

Method
------
* Short end (tenors <= 1y) are treated as zero-coupon bills:
      DF(T) = 1 / (1 + y * T)                (money-market simple interest)
* Long end (2y..30y) are par bonds paying semi-annual coupons of y/2.
  Exact sequential bootstrap: for a par bond of maturity M and coupon
  rate y (per 100 face = 1.0 here),

      1 = (y/2) * sum_{t<M} DF(t)  +  (1 + y/2) * DF(M)

  Coupon dates that are not pillars get their discount factor from
  log-linear interpolation on DFs between the previous pillar and the
  (unknown) pillar DF(M); the equation is then solved for DF(M) with
  Brent's method.  Every input par bond therefore reprices to exactly
  par on the finished curve (tested to 1e-8).
* Interpolation on the finished curve is selectable:
    - "loglinear" : log-linear on discount factors (piecewise-constant
      instantaneous forwards, the market-standard robust choice);
    - "cubic_zero": a natural cubic spline on continuously-compounded
      zero rates (smoother forwards, can wiggle -- the comparison is
      part of the lab's Case A discussion).

Day count: ACT/ACT in spirit -- pillar times are the nominal tenor
lengths in years (0.5y coupon grid), which is the standard textbook
treatment of the Treasury par-yield file, whose tenors are quoted on
that grid.  Zero rates are continuously compounded: DF = exp(-z*T).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import brentq
from scipy.interpolate import CubicSpline

# Treasury Daily Par Yield Curve Rates column -> tenor in years
TENOR_YEARS = {
    "1 Mo": 1 / 12, "2 Mo": 2 / 12, "3 Mo": 3 / 12, "4 Mo": 4 / 12,
    "6 Mo": 0.5, "1 Yr": 1.0, "2 Yr": 2.0, "3 Yr": 3.0, "5 Yr": 5.0,
    "7 Yr": 7.0, "10 Yr": 10.0, "20 Yr": 20.0, "30 Yr": 30.0,
}
LONG_TENORS = [2.0, 3.0, 5.0, 7.0, 10.0, 20.0, 30.0]


class Curve:
    """A discount curve defined by pillar (time, DF) pairs."""

    def __init__(self, pillar_times, pillar_dfs, interp="loglinear", label=""):
        t = np.asarray(pillar_times, dtype=float)
        df = np.asarray(pillar_dfs, dtype=float)
        order = np.argsort(t)
        self.times = t[order]
        self.dfs = df[order]
        self.interp = interp
        self.label = label
        self._logdf = np.log(self.dfs)
        self._zero = -self._logdf / self.times
        self._spline = None
        if interp == "cubic_zero":
            # spline on zero rates; prepend (0, z0) so DF(0)=1 exactly
            xs = np.concatenate([[0.0], self.times])
            zs = np.concatenate([[self._zero[0]], self._zero])
            self._spline = CubicSpline(xs, zs, bc_type="natural")

    # ------------------------------------------------------------------
    def discount(self, t):
        t = np.asarray(t, dtype=float)
        scalar = t.ndim == 0
        tt = np.atleast_1d(t)
        if self.interp == "cubic_zero":
            z = self._spline(np.clip(tt, 0.0, None))
            out = np.exp(-z * tt)
        else:
            logdf = np.interp(tt, np.concatenate([[0.0], self.times]),
                              np.concatenate([[0.0], self._logdf]))
            # flat extrapolation of the last forward beyond the last pillar
            beyond = tt > self.times[-1]
            if np.any(beyond):
                f_last = -(self._logdf[-1] - self._logdf[-2]) / (self.times[-1] - self.times[-2])
                logdf[beyond] = self._logdf[-1] - f_last * (tt[beyond] - self.times[-1])
            out = np.exp(logdf)
        out = np.where(tt <= 0.0, 1.0, out)
        return float(out[0]) if scalar else out

    def zero_rate(self, t):
        t = np.asarray(t, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            z = -np.log(self.discount(np.where(t == 0, 1e-12, t))) / np.where(t == 0, 1e-12, t)
        return float(z) if np.ndim(z) == 0 else z

    def forward_rate(self, t1, t2):
        """Continuously-compounded forward rate over [t1, t2]."""
        return float((-np.log(self.discount(t2)) + np.log(self.discount(t1))) / (t2 - t1))

    def instantaneous_forward(self, t, h=1e-4):
        t = float(t)
        if t <= h:
            return self.forward_rate(0.0, 2 * h)
        return self.forward_rate(t - h, t + h)

    def simple_forward(self, t1, t2):
        """Simple (money-market) forward rate implied by two DFs."""
        return float((self.discount(t1) / self.discount(t2) - 1.0) / (t2 - t1))

    def with_zero_shift(self, shift):
        """New curve with every zero rate shifted by `shift` (decimal)."""
        new_dfs = np.exp(-(self._zero + shift) * self.times)
        return Curve(self.times, new_dfs, interp=self.interp,
                     label=f"{self.label} {shift*1e4:+.0f}bp")

    def __repr__(self):
        return f"Curve({self.label!r}, pillars={len(self.times)}, interp={self.interp})"


def _df_loglin(t, known_t, known_logdf, end_t, end_logdf):
    """Log-linear DF at t between the last known pillar and the unknown end pillar."""
    if t <= known_t[-1]:
        return float(np.exp(np.interp(t, known_t, known_logdf)))
    w = (t - known_t[-1]) / (end_t - known_t[-1])
    return float(np.exp(known_logdf[-1] + w * (end_logdf - known_logdf[-1])))


def bootstrap(par_yields: dict, interp="loglinear", label="") -> Curve:
    """
    Bootstrap a Curve from {tenor_years: par_yield_percent}.

    par_yields keys are tenor lengths in years (floats), values are
    par yields in PERCENT (as published by the U.S. Treasury).
    """
    items = sorted(par_yields.items())
    pillar_t, pillar_df = [], []

    # ---- short end: zero-coupon bills --------------------------------
    for T, y in items:
        if T <= 1.0:
            pillar_t.append(T)
            pillar_df.append(1.0 / (1.0 + (y / 100.0) * T))

    # ---- long end: semi-annual par bonds ------------------------------
    for M in LONG_TENORS:
        if M not in par_yields:
            continue
        y = par_yields[M] / 100.0
        known_t = np.concatenate([[0.0], pillar_t])
        known_logdf = np.log(np.concatenate([[1.0], pillar_df]))
        coupon_times = np.arange(0.5, M, 0.5)  # strictly before M

        def price_minus_par(log_df_m):
            s = 0.0
            for tc in coupon_times:
                s += _df_loglin(tc, known_t, known_logdf, M, log_df_m)
            df_m = np.exp(log_df_m)
            return (y / 2.0) * s + (1.0 + y / 2.0) * df_m - 1.0

        # DF(M) must be below DF(prev pillar); bracket generously
        lo = np.log(1e-4)
        hi = known_logdf[-1] - 1e-9
        log_df_m = brentq(price_minus_par, lo, hi, xtol=1e-14)
        pillar_t.append(M)
        pillar_df.append(float(np.exp(log_df_m)))

    return Curve(pillar_t, pillar_df, interp=interp, label=label)


def par_bond_price(curve: Curve, maturity: float, coupon_pct: float) -> float:
    """Price (per 1.0 face) of a semi-annual bond on `curve`."""
    y = coupon_pct / 100.0
    times = np.arange(0.5, maturity + 1e-9, 0.5)
    dfs = curve.discount(times)
    return float((y / 2.0) * np.sum(dfs) + dfs[-1])
