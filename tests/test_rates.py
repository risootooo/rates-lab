"""Rates Lab test suite -- run with:  python -m pytest tests -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.rates.curve import TENOR_YEARS, bootstrap, par_bond_price
from src.rates import swaps, swaption, caps
from src.rates.dynamics import curve_pca, hedge_residual

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def hist():
    return pd.read_csv(ROOT / "data" / "raw" / "treasury_par_yields.csv",
                       parse_dates=["Date"])


@pytest.fixture(scope="module")
def curve(hist):
    row = hist.iloc[-1]
    par = {TENOR_YEARS[c]: float(row[c]) for c in TENOR_YEARS}
    return bootstrap(par, label="test"), par


# ---------------------------------------------------------------- curve
def test_bootstrap_reprices_all_par_bonds(curve):
    c, par = curve
    for M in [2, 3, 5, 7, 10, 20, 30]:
        assert abs(par_bond_price(c, M, par[float(M)]) - 1.0) < 1e-8


def test_discount_factors_monotonic_and_bounded(curve):
    c, _ = curve
    ts = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 20, 30.0])
    dfs = c.discount(ts)
    assert c.discount(0.0) == 1.0
    assert np.all(np.diff(dfs) < 0)          # upward-sloping real curve
    assert np.all((dfs > 0) & (dfs <= 1))


def test_zero_rate_inverts_discount(curve):
    c, _ = curve
    for T in [1.0, 5.0, 10.0, 30.0]:
        assert np.exp(-c.zero_rate(T) * T) == pytest.approx(c.discount(T), rel=1e-10)


def test_forward_rate_consistent_with_df_ratio(curve):
    c, _ = curve
    f = c.forward_rate(2.0, 5.0)
    assert np.exp(-f * 3.0) == pytest.approx(c.discount(5.0) / c.discount(2.0), rel=1e-10)
    s = c.simple_forward(2.0, 5.0)
    assert s == pytest.approx((c.discount(2.0) / c.discount(5.0) - 1) / 3.0, rel=1e-12)


def test_no_negative_forwards_on_real_curve(curve):
    c, _ = curve
    grid = np.linspace(0.1, 30, 200)
    fwds = [c.forward_rate(a, b) for a, b in zip(grid[:-1], grid[1:])]
    assert min(fwds) > 0


def test_cubic_interpolation_matches_pillars(curve):
    c, par = curve
    cc = bootstrap(par, interp="cubic_zero")
    for T in [1.0, 2.0, 5.0, 10.0, 30.0]:
        assert cc.discount(T) == pytest.approx(c.discount(T), rel=1e-8)


def test_flat_curve_zero_rate():
    flat = {T: 5.0 for T in TENOR_YEARS.values()}
    c = bootstrap(flat)
    # semi-annual par bond at 5% -> continuously compounded zero = 2 ln(1.025)
    assert c.zero_rate(10.0) * 100 == pytest.approx(2 * np.log(1.025) * 100, abs=0.05)
    assert abs(par_bond_price(c, 10, 5.0) - 1.0) < 1e-8


# ---------------------------------------------------------------- swaps
def test_par_swap_has_zero_npv(curve):
    c, _ = curve
    for end in [2, 5, 10, 30]:
        r = swaps.par_swap_rate(c, 0, end)
        assert abs(swaps.swap_npv(c, 0, end, r)) < 1e-12
        assert abs(swaps.swap_npv(c, 0, end, r, payer=False)) < 1e-12


def test_seasoned_swap_signs(curve):
    c, _ = curve
    par = swaps.par_swap_rate(c, 0, 10)
    assert swaps.swap_npv(c, 0, 10, par - 0.01, payer=True) > 0   # paying below par
    assert swaps.swap_npv(c, 0, 10, par - 0.01, payer=False) < 0


def test_annuity_manual(curve):
    c, _ = curve
    times = np.arange(0.5, 10.01, 0.5)
    assert swaps.annuity(c, 0, 10) == pytest.approx(float(np.sum(0.5 * c.discount(times))),
                                                    rel=1e-12)


def test_dv01_matches_central_difference(curve):
    c, _ = curve
    r = swaps.par_swap_rate(c, 0, 10)
    up = swaps.swap_npv(c.with_zero_shift(0.5e-4), 0, 10, r)
    dn = swaps.swap_npv(c.with_zero_shift(-0.5e-4), 0, 10, r)
    central_per_bp = (up - dn) / 1.0  # value change per +1bp, linear approx
    assert swaps.dv01(c, 0, 10, notional=1.0) == pytest.approx(central_per_bp, rel=0.01)
    d100 = swaps.dv01(c, 0, 10, notional=100.0)
    assert 0.06 < d100 < 0.10  # ~8 cents per 100 for a 10y swap


def test_key_rate_dv01_sums_to_parallel(curve):
    c, _ = curve
    kr = swaps.key_rate_dv01(c, 0, 10, notional=100.0)
    total = swaps.dv01(c, 0, 10, notional=100.0)
    assert sum(kr.values()) == pytest.approx(total, rel=0.02)


# ---------------------------------------------------------------- swaptions
def test_black_payer_receiver_parity(curve):
    c, _ = curve
    S = swaps.par_swap_rate(c, 1, 11)
    diff, rhs = swaption.black_swaption_implied_check(c, 1, 10, S + 0.002, 0.15)
    assert diff == pytest.approx(rhs, abs=1e-10)


def test_black_price_increases_with_vol(curve):
    c, _ = curve
    S = swaps.par_swap_rate(c, 1, 11)
    p10 = swaption.black_swaption(c, 1, 10, S, 0.10)
    p20 = swaption.black_swaption(c, 1, 10, S, 0.20)
    assert 0 < p10 < p20


def test_hw_bond_price_at_time_zero(curve):
    c, _ = curve
    r0 = c.instantaneous_forward(0.0)
    for T in [1.0, 5.0, 10.0]:
        px = swaption.hw_bond_price(c, 0.05, 0.01, 0.0, T, np.array([r0]))
        assert float(px[0]) == pytest.approx(c.discount(T), rel=1e-6)


def test_hull_white_agrees_with_black_atm(curve):
    c, _ = curve
    S = swaps.par_swap_rate(c, 1, 11)
    black = swaption.black_swaption(c, 1, 10, S, 0.15, notional=100.0)
    hw = swaption.hull_white_swaption(c, 1, 10, S, a=0.05, sigma=0.0096,
                                      notional=100.0, n_paths=20_000,
                                      n_steps=40, seed=11)
    assert hw == pytest.approx(black, rel=0.07)


# ---------------------------------------------------------------- caps
def test_cap_equals_sum_of_caplets(curve):
    c, _ = curve
    times = swaps.payment_times(0, 5, 0.25)
    prev = np.concatenate([[0.0], times[:-1]])
    manual = sum(caps.black_caplet(c, s, e, 0.045, 0.15, 1.0) for s, e in zip(prev, times))
    assert caps.cap_price(c, 0, 5, 0.045, 0.15) == pytest.approx(manual, rel=1e-12)


def test_caplet_floorlet_parity(curve):
    c, _ = curve
    F = c.simple_forward(1.0, 1.25)
    lhs = caps.black_caplet(c, 1.0, 1.25, 0.045, 0.15) - caps.black_floorlet(c, 1.0, 1.25, 0.045, 0.15)
    rhs = 0.25 * c.discount(1.25) * (F - 0.045)
    assert lhs == pytest.approx(rhs, abs=1e-12)


def test_floor_equals_sum_of_floorlets(curve):
    c, _ = curve
    times = swaps.payment_times(0, 5, 0.25)
    prev = np.concatenate([[0.0], times[:-1]])
    manual = sum(caps.black_floorlet(c, s, e, 0.045, 0.15, 1.0) for s, e in zip(prev, times))
    assert caps.floor_price(c, 0, 5, 0.045, 0.15) == pytest.approx(manual, rel=1e-12)


def test_cap_floor_parity_portfolio(curve):
    c, _ = curve
    strike = 0.045
    times = swaps.payment_times(0, 5, 0.25)
    prev = np.concatenate([[0.0], times[:-1]])
    rhs = sum(
        (e - s) * c.discount(e) * (c.simple_forward(s, e) - strike)
        for s, e in zip(prev, times)
    )
    lhs = caps.cap_price(c, 0, 5, strike, 0.15) - caps.floor_price(c, 0, 5, strike, 0.15)
    assert lhs == pytest.approx(rhs, abs=1e-12)


def test_floor_price_increases_with_vol_and_zero_vol_intrinsic(curve):
    c, _ = curve
    p10 = caps.floor_price(c, 0, 5, 0.045, 0.10)
    p20 = caps.floor_price(c, 0, 5, 0.045, 0.20)
    assert 0 < p10 < p20
    # Zero vol collapses each floorlet to its discounted intrinsic value
    times = swaps.payment_times(0, 5, 0.25)
    prev = np.concatenate([[0.0], times[:-1]])
    intrinsic = sum(
        (e - s) * c.discount(e) * max(0.045 - c.simple_forward(s, e), 0.0)
        for s, e in zip(prev, times)
    )
    assert caps.floor_price(c, 0, 5, 0.045, 0.0) == pytest.approx(intrinsic, rel=1e-12)


# ---------------------------------------------------------------- dynamics
def test_pca_variance_sums_to_one(hist):
    pca = curve_pca(hist, list(TENOR_YEARS.keys()))
    assert sum(pca["variance_share"].values()) == pytest.approx(1.0, abs=1e-9)
    top3 = sum(pca["variance_share_top3"])
    assert top3 > 0.85                      # Litterman-Scheinkman on real data
    assert set(pca["labels"]) == {"level", "slope", "curvature"}


def test_pca_pure_level_shift():
    rng = np.random.default_rng(0)
    tenors = ["2 Yr", "5 Yr", "10 Yr"]
    base = np.array([4.0, 4.5, 5.0])
    moves = rng.normal(0, 0.05, size=250)
    Y = base + np.cumsum(moves)[:, None] * np.ones((1, 3))
    df = pd.DataFrame(Y, columns=tenors)
    pca = curve_pca(df, tenors)
    assert pca["variance_share_top3"][0] > 0.99
    assert pca["labels"][0] == "level"


def test_level_hedge_leaves_curve_residual(curve):
    c, _ = curve
    h = hedge_residual(c)
    assert abs(h["residual_net_dv01"]) < 1e-3          # parallel risk ~gone
    assert h["residual_gross"] > 0.5 * h["target_gross_kr"]  # bucket risk is not
    assert h["hedge_ratio"] > 1                          # 2y DV01 per notional is smaller
