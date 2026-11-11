# Rates Lab

![Python](https://img.shields.io/badge/Python-3.12-blue) ![Tests](https://img.shields.io/badge/tests-24%20passed-brightgreen) ![Data](https://img.shields.io/badge/data-U.S.%20Treasury%20official-orange) ![License](https://img.shields.io/badge/license-MIT-lightgrey)

**Yield-curve construction and interest-rate derivatives — swaps, swaptions and caps — built from scratch on the real U.S. Treasury curve.** Interest rates are the largest derivatives market on earth; this is the rates desk's core toolkit, with no pricing library anywhere in the stack: the bootstrap, the swap pricer, Black-76, a curve-calibrated Hull-White Monte Carlo, and curve PCA are all implemented here and cross-checked against each other.

Every headline number below comes from the **official Treasury par-yield file of 3 Nov 2026** and is reproduced by `python main.py`.

## Headline results (real data)

| Quantity | Value |
|---|---|
| Curve used | U.S. Treasury daily par yields, **2026-11-03** (710 real curves in repo, Jan 2024 – Nov 2026) |
| 10y par → zero | 4.95% → **4.926%** (30y zero 5.330%) |
| 2s10s | **+34bp** par / **+36bp** zero |
| 10y payer swap | par rate **4.950%**, annuity 7.858, **DV01 0.0799 per 100 notional** |
| Swaption 1y→10y | Black-76 **2.285** vs Hull-White **2.284** per 100 at the money (vol = labelled assumption); **−8.3%** apart 50bp out of the money — the smile, measured |
| Curve PCA | **level 79.8% / slope 10.1% / curvature 3.6%** of 709 daily changes — Litterman–Scheinkman on current data |
| Level-only hedge | 2y-only hedge zeroes net DV01 but leaves **0.157 gross key-rate residual per 100** and a **0.144 per 100** P&L per 1bp of 2s10s twist |

## What's inside

```
src/rates/
  curve.py     bootstrap (bills + semi-annual par-bond recursion, Brent solver),
               log-linear-on-DF and cubic-on-zero interpolation, DF/zero/forward APIs
  swaps.py     par swap rate, annuity, seasoned NPV, parallel DV01, key-rate DV01 ladder
  swaption.py  Black-76  +  Hull-White 1-factor Monte Carlo (curve-consistent alpha(t),
               analytic A(t,T)/B(t,T) bond prices, pathwise discounting, antithetic)
  caps.py      caps/floors as Black caplet portfolios on curve forwards
  dynamics.py  PCA of real curve history + DV01-hedge residual analysis
main.py        prints Cases A/B/C and writes docs/results.json
scripts/       fetch_data.py (official Treasury fetch) · build_docs.py (dashboard/cases)
docs/          CASES.md · dashboard.html (self-contained, zero external refs) · results.json
data/          raw Treasury CSV (710 curves) + FRED cross-check + PROVENANCE.md
tests/         24 tests -- bootstrap repricing to 1e-8, payer/receiver parity,
               HW bond price at t=0, Black-vs-HW agreement, PCA identities, hedge residuals
```

## The maths

**Bootstrap.** Bills (≤1y) are zero-coupon: `DF(T) = 1/(1+yT)`. Each longer par bond (semi-annual coupon `y`) must reprice to par:

```
1 = (y/2) * Σ_{t<M} DF(t) + (1 + y/2) * DF(M)
```

Coupon dates between pillars take DFs from log-linear interpolation against the unknown `DF(M)`, which is then solved exactly (Brent). Every input bond reprices to par to ~1e-15 on the finished curve.

**Swaps (single curve).** Floating forwards come from DF ratios; with matching fixed/float schedules the float leg telescopes, so the par rate is `(DF(0) − DF(T)) / annuity`. DV01 is a bumped-curve reprice; key-rate DV01 uses triangular hat bumps per pillar bucket, and the ladder sums to the parallel DV01 (tested).

**Black-76 swaption.** `Payer = A · [S·N(d1) − K·N(d2)]` on the forward swap rate `S` with annuity `A`.

**Hull-White.** `dr = (θ(t) − a·r)dt + σ dW` with the curve-consistent construction `r = x + α(t)`, `α(t) = f(0,t) + σ²/(2a²)(1 − e^{−at})²`, and bond prices `P(t,T) = A(t,T) e^{−B(t,T) r(t)}` in the standard Brigo–Mercurio form. It shares **no code and no formula** with the Black engine — their agreement at the money and disagreement in the wing is a genuine model-risk measurement.

**Curve PCA.** Eigendecomposition of the covariance of daily par-yield changes; factors labelled from loading shapes (all-positive = level, monotone = slope, humped = curvature).

## Cases (docs/CASES.md)

* **A — the current real curve:** par vs zero table under two interpolations, 2s10s both ways, the 10y swap's par rate and full key-rate ladder, a seasoned off-market swap, and a negative-forward audit (none occur on this curve).
* **B — Black vs Hull-White:** HW σ calibrated to the Black ATM price (96bp), then compared **out of sample** at +50bp strike: −8.1bp of notional (−8.3%), because a normal model's implied lognormal smile slopes down. Model risk, quantified.
* **C — PCA + the level-only hedge:** level/slope/curvature on 2024–26 history, then a 10y swap hedged with 2y swaps only: net DV01 ≈ 0, gross bucket residual ≈ **2× the unhedged gross**, and a 1bp steepening twist costs ~1.8× the DV01 that was "hedged".

## Data

Official U.S. Treasury Daily Par Yield Curve Rates (Resource Center), fetched 2026-11-04, 710 daily curves cached in `data/raw/` with full provenance, plus a FRED cross-check file (values identical on the spot-checked date). See `data/PROVENANCE.md` — including why the old static CSV URLs were not used (they now serve HTML).

**Volatilities are ASSUMPTIONS, labelled as such everywhere**: flat 15% lognormal for Black pricers; Hull-White a = 0.05 with σ = 96bp obtained by calibrating to that Black assumption. No market swaption vol is freely available and none is claimed.

## Run it

```bash
pip install -r requirements.txt
python main.py                 # Cases A/B/C + docs/results.json
python -m pytest tests -q      # 24 tests
python scripts/build_docs.py   # regenerate dashboard + cases from results
```

## Honest limitations

* **Single-curve framework** — projection and discounting on one curve (the standard teaching model, not post-2008 OIS/multi-curve practice).
* **Vol inputs are assumptions**, not market data — Case B is a model-comparison exercise, not a market quote.
* Pillar times use the nominal tenor grid (ACT/ACT in spirit); the Treasury file's 20y point and the 7y–10y gap make the pillar grid sparse, which visibly concentrates key-rate DV01 in the terminal bucket (discussed in Case A, not smoothed away).
* Hull-White is one-factor: it cannot produce a smile, which is precisely the disagreement Case B measures.
* Swap floating/fixed schedules are both semi-annual here for a clean telescoping float leg; quarterly float conventions are a documented simplification.

*Research and educational work on public data. Not investment advice.*
