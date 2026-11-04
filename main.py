"""
Rates Lab -- yield-curve construction & interest-rate derivatives
on REAL U.S. Treasury data (official Treasury Resource Center file,
cached in data/raw/; see data/PROVENANCE.md).

    python main.py     -> prints Cases A/B/C, writes docs/results.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.rates.curve import TENOR_YEARS, bootstrap
from src.rates import swaps, swaption, caps
from src.rates.dynamics import curve_pca, hedge_residual

ROOT = Path(__file__).resolve().parent
BLACK_VOL_ASSUMPTION = 0.15   # ASSUMPTION -- no free market swaption vol source
HW_A = 0.05                   # Hull-White mean reversion ASSUMPTION
NOTIONAL = 100.0


def load_history() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "raw" / "treasury_par_yields.csv",
                       parse_dates=["Date"])


def calibrate_hw_sigma(curve, expiry, tenor, strike, target_price,
                       lo=0.001, hi=0.030, iters=9) -> float:
    """Bisection on Hull-White sigma (common seed = common random numbers)."""
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        p = swaption.hull_white_swaption(curve, expiry, tenor, strike, a=HW_A,
                                         sigma=mid, notional=NOTIONAL,
                                         n_paths=40_000, n_steps=50, seed=11)
        if p < target_price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def main():
    hist = load_history()
    row = hist.iloc[-1]
    curve_date = str(pd.to_datetime(row["Date"]).date())
    par = {TENOR_YEARS[c]: float(row[c]) for c in TENOR_YEARS}
    curve = bootstrap(par, interp="loglinear", label=curve_date)
    curve_cubic = bootstrap(par, interp="cubic_zero", label=curve_date)

    # ---------------- Case A -------------------------------------------
    table = []
    for label, T in TENOR_YEARS.items():
        table.append({"tenor": label, "years": T, "par_pct": par[T],
                      "zero_pct": curve.zero_rate(T) * 100,
                      "zero_cubic_pct": curve_cubic.zero_rate(T) * 100,
                      "df": curve.discount(T)})
    swap10 = swaps.par_swap_rate(curve, 0, 10)
    dv01_10 = swaps.dv01(curve, 0, 10, notional=NOTIONAL)
    kr = swaps.key_rate_dv01(curve, 0, 10, notional=NOTIONAL)
    seasoned = swaps.swap_npv(curve, 0, 10, 0.040, notional=NOTIONAL, payer=True)
    grid = np.linspace(0.25, 30, 120)
    fwds = [curve.forward_rate(a, b) for a, b in zip(grid[:-1], grid[1:])]
    fwds_c = [curve_cubic.forward_rate(a, b) for a, b in zip(grid[:-1], grid[1:])]
    case_a = {
        "curve_date": curve_date, "table": table,
        "spread_2s10s_par_bp": (par[10.0] - par[2.0]) * 100,
        "spread_2s10s_zero_bp": (curve.zero_rate(10) - curve.zero_rate(2)) * 1e4,
        "swap_10y_par_pct": swap10 * 100,
        "swap_10y_annuity": swaps.annuity(curve, 0, 10),
        "swap_10y_dv01_per100": dv01_10,
        "key_rate_dv01_per100": {str(k): v for k, v in kr.items()},
        "seasoned_payer_4pct_npv_per100": seasoned,
        "min_forward_loglin_pct": min(fwds) * 100,
        "min_forward_cubic_pct": min(fwds_c) * 100,
        "cap_5y_strike4p5_vol15_per100": caps.cap_price(
            curve, 0, 5, 0.045, BLACK_VOL_ASSUMPTION, notional=NOTIONAL),
    }

    # ---------------- Case B -------------------------------------------
    S = swaps.par_swap_rate(curve, 1, 11)
    black_atm = swaption.black_swaption(curve, 1, 10, S, BLACK_VOL_ASSUMPTION,
                                        notional=NOTIONAL)
    sigma_hw = calibrate_hw_sigma(curve, 1, 10, S, black_atm)
    hw_atm = swaption.hull_white_swaption(curve, 1, 10, S, a=HW_A, sigma=sigma_hw,
                                          notional=NOTIONAL, n_paths=40_000,
                                          n_steps=50, seed=11)
    k_otm = S + 0.005
    black_otm = swaption.black_swaption(curve, 1, 10, k_otm, BLACK_VOL_ASSUMPTION,
                                        notional=NOTIONAL)
    hw_otm = swaption.hull_white_swaption(curve, 1, 10, k_otm, a=HW_A, sigma=sigma_hw,
                                          notional=NOTIONAL, n_paths=40_000,
                                          n_steps=50, seed=11)
    case_b = {
        "forward_swap_1y10y_pct": S * 100,
        "black_vol_assumption_pct": BLACK_VOL_ASSUMPTION * 100,
        "black_atm_per100": black_atm,
        "hw_a": HW_A, "hw_sigma_calibrated": sigma_hw,
        "hw_atm_per100": hw_atm,
        "atm_diff_bp_of_notional": (hw_atm - black_atm) * 100,
        "otm_strike_pct": k_otm * 100,
        "black_otm_per100": black_otm, "hw_otm_per100": hw_otm,
        "otm_diff_bp_of_notional": (hw_otm - black_otm) * 100,
        "otm_diff_pct": (hw_otm / black_otm - 1) * 100 if black_otm else None,
    }

    # ---------------- Case C -------------------------------------------
    pca = curve_pca(hist, list(TENOR_YEARS.keys()))
    hedge = hedge_residual(curve)
    hedge100 = {k: (v * NOTIONAL if isinstance(v, float) else v) for k, v in hedge.items()}
    hedge100["hedge_ratio"] = hedge["hedge_ratio"]  # a ratio is not scaled by notional
    hedge100["residual_key_rate_dv01"] = {
        k: v * NOTIONAL for k, v in hedge["residual_key_rate_dv01"].items()}
    case_c = {"pca": pca, "hedge_2y_vs_10y_per100": hedge100}

    results = {"case_a": case_a, "case_b": case_b, "case_c": case_c}
    (ROOT / "docs" / "results.json").write_text(json.dumps(results, indent=2))

    # ---------------- print --------------------------------------------
    print(f"Rates Lab -- U.S. Treasury curve of {curve_date} (real, official data)")
    print("\n--- CASE A: par vs bootstrapped zero curve ---")
    print(f"{'tenor':>6} {'par%':>7} {'zero%':>7} {'zero(cubic)%':>12} {'DF':>8}")
    for r in table:
        print(f"{r['tenor']:>6} {r['par_pct']:>7.2f} {r['zero_pct']:>7.3f} "
              f"{r['zero_cubic_pct']:>12.3f} {r['df']:>8.4f}")
    print(f"2s10s: par {case_a['spread_2s10s_par_bp']:+.0f}bp | zero "
          f"{case_a['spread_2s10s_zero_bp']:+.0f}bp")
    print(f"10y payer swap: par {swap10*100:.3f}%  annuity {case_a['swap_10y_annuity']:.3f}  "
          f"DV01 {dv01_10:.4f} per 100 notional")
    print("Key-rate DV01 per 100:", {k: round(v, 4) for k, v in kr.items()})
    print(f"Seasoned 10y payer @4.00% fixed: NPV {seasoned:+.3f} per 100")
    print(f"Min forward on curve: log-linear {case_a['min_forward_loglin_pct']:.2f}% | "
          f"cubic-zero {case_a['min_forward_cubic_pct']:.2f}%")
    print(f"5y cap (K=4.50%, vol {BLACK_VOL_ASSUMPTION:.0%} ASSUMPTION): "
          f"{case_a['cap_5y_strike4p5_vol15_per100']:.3f} per 100")

    print("\n--- CASE B: Black-76 vs Hull-White, 1y into 10y swaption ---")
    print(f"Forward swap rate {S*100:.3f}%  | Black vol {BLACK_VOL_ASSUMPTION:.0%} (ASSUMPTION)")
    print(f"ATM: Black {black_atm:.3f} | Hull-White {hw_atm:.3f} per 100 "
          f"(HW sigma calibrated to {sigma_hw*1e4:.0f}bp, a={HW_A})")
    print(f"OTM (K={k_otm*100:.2f}%): Black {black_otm:.3f} | HW {hw_otm:.3f} per 100 "
          f"-> diff {case_b['otm_diff_bp_of_notional']:+.1f}bp of notional "
          f"({case_b['otm_diff_pct']:+.1f}%)")

    print("\n--- CASE C: curve PCA + the level-only hedge ---")
    sh = pca["variance_share_top3"]
    print(f"PCA on {pca['n_changes']} daily changes ({pca['n_days']} curves): "
          f"PC1 {sh[0]*100:.1f}%  PC2 {sh[1]*100:.1f}%  PC3 {sh[2]*100:.1f}%  "
          f"labels {pca['labels']}")
    print(f"Hedge 10y DV01 with 2y swaps only: ratio {hedge['hedge_ratio']:.2f}x, "
          f"net residual DV01 {hedge100['residual_net_dv01']:+.4f} per 100, "
          f"gross residual {hedge100['residual_gross']:.4f} per 100")
    print(f"2s10s twist (+1bp long bucket / -1bp short bucket) P&L on the 'hedged' book: "
          f"{hedge100['twist_pnl_per_bp']:+.4f} per 100 notional")
    print("\nWrote docs/results.json")


if __name__ == "__main__":
    main()
