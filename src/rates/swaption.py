"""
European swaptions, priced by two genuinely independent engines.

1. Black-76 on the forward swap rate (market quoting convention):
       payer = A * [ S * N(d1) - K * N(d2) ]
   The volatility input is an ASSUMPTION in this lab (no free source of
   market swaption vols exists); it is labelled as such everywhere.

2. Hull-White one-factor Monte Carlo -- a short-rate model, calibrated
   exactly to the initial discount curve through the standard
   alpha(t) / A(t,T) construction (Brigo & Mercurio):
       dr = (theta(t) - a r) dt + sigma dW,   r = x + alpha,
       dx = -a x dt + sigma dW,  x(0) = 0,
       alpha(t) = f(0,t) + sigma^2/(2 a^2) * (1 - e^{-a t})^2
       P(t,T) = A(t,T) e^{-B(t,T) r(t)},
       B(t,T) = (1 - e^{-a (T-t)}) / a
       ln A(t,T) = ln[ P(0,T)/P(0,t) ] + B(t,T) f(0,t)
                   - sigma^2/(4a) (1 - e^{-2 a t}) B(t,T)^2
   The swaption payoff is evaluated from model bond prices at expiry
   and discounted along each simulated path.  No Black formula appears
   anywhere in this engine -- agreement between the two is therefore a
   real cross-check of both implementations.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import norm

from .curve import Curve
from .swaps import annuity, par_swap_rate, payment_times


# ---------------------------------------------------------------- Black
def black_swaption(curve: Curve, expiry: float, tenor: float, strike: float,
                   vol: float, notional: float = 1.0, payer: bool = True,
                   freq: float = 0.5) -> float:
    """Black-76 swaption price. `vol` is a lognormal vol ASSUMPTION (decimal)."""
    S = par_swap_rate(curve, expiry, expiry + tenor, freq)
    A = annuity(curve, expiry, expiry + tenor, freq)
    if vol <= 0 or expiry <= 0:
        payoff = max(S - strike, 0.0) if payer else max(strike - S, 0.0)
        return notional * A * payoff
    d1 = (np.log(S / strike) + 0.5 * vol**2 * expiry) / (vol * np.sqrt(expiry))
    d2 = d1 - vol * np.sqrt(expiry)
    if payer:
        price = S * norm.cdf(d1) - strike * norm.cdf(d2)
    else:
        price = strike * norm.cdf(-d2) - S * norm.cdf(-d1)
    return float(notional * A * price)


def black_swaption_implied_check(curve, expiry, tenor, strike, vol, **kw):
    """ATM payer/receiver parity check helper (used in tests)."""
    p = black_swaption(curve, expiry, tenor, strike, vol, payer=True, **kw)
    r = black_swaption(curve, expiry, tenor, strike, vol, payer=False, **kw)
    swap = par_swap_rate(curve, expiry, expiry + tenor) - strike
    return p - r, annuity(curve, expiry, expiry + tenor) * swap


# ---------------------------------------------------------------- Hull-White
def _hw_B(a: float, t: float, T: float) -> float:
    return (1.0 - np.exp(-a * (T - t))) / a


def _hw_logA(curve: Curve, a: float, sigma: float, t: float, T: float) -> float:
    B = _hw_B(a, t, T)
    f0t = curve.instantaneous_forward(t)
    return (np.log(curve.discount(T) / curve.discount(t)) + B * f0t
            - (sigma**2 / (4.0 * a)) * (1.0 - np.exp(-2.0 * a * t)) * B**2)


def hw_bond_price(curve: Curve, a: float, sigma: float, t: float, T: float,
                  r_t: np.ndarray) -> np.ndarray:
    return np.exp(_hw_logA(curve, a, sigma, t, T) - _hw_B(a, t, T) * r_t)


def hull_white_swaption(curve: Curve, expiry: float, tenor: float, strike: float,
                        a: float = 0.05, sigma: float = 0.0075,
                        notional: float = 1.0, payer: bool = True,
                        freq: float = 0.5, n_paths: int = 40_000,
                        n_steps: int = 100, seed: int = 7) -> float:
    """
    Monte Carlo Hull-White price of a European swaption.
    sigma is the short-rate vol (decimal, e.g. 0.0075 = 75bp) -- an
    ASSUMPTION, labelled as such in all outputs.
    Antithetic variates are used; the discount factor is the pathwise
    integral of the simulated short rate.
    """
    rng = np.random.default_rng(seed)
    dt = expiry / n_steps
    times = np.linspace(0.0, expiry, n_steps + 1)
    f0 = np.array([curve.instantaneous_forward(t) for t in times])
    alpha = f0 + (sigma**2 / (2.0 * a**2)) * (1.0 - np.exp(-a * times))**2

    half = n_paths // 2
    z = rng.standard_normal((half, n_steps))
    z = np.concatenate([z, -z], axis=0)  # antithetic
    x = np.zeros(z.shape[0])
    int_r = np.zeros(z.shape[0])
    decay = np.exp(-a * dt)
    sd = sigma * np.sqrt((1.0 - np.exp(-2.0 * a * dt)) / (2.0 * a))
    for i in range(n_steps):
        r_i = x + alpha[i]
        int_r += r_i * dt
        x = x * decay + sd * z[:, i]
    r_T = x + alpha[-1]
    disc = np.exp(-int_r)

    pay_times = payment_times(expiry, expiry + tenor, freq)
    bonds = np.stack([hw_bond_price(curve, a, sigma, expiry, T, r_T)
                      for T in pay_times], axis=1)
    ann_T = np.sum(freq * bonds, axis=1)
    swap_T = (1.0 - bonds[:, -1]) / ann_T
    if payer:
        payoff = notional * ann_T * np.maximum(swap_T - strike, 0.0)
    else:
        payoff = notional * ann_T * np.maximum(strike - swap_T, 0.0)
    return float(np.mean(disc * payoff))
