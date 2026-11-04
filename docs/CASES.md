# Cases -- Rates Lab (all numbers from `python main.py` on the real data)

## Case A -- The real Treasury curve, 2026-11-03

The latest curve in the official Treasury file is upward sloping
(1 Mo 4.03% -> 30 Yr 5.32%). Bootstrapping the par
yields into zero rates (semi-annual par-bond recursion, bills at the short end):

| Tenor | Par % | Zero % | Zero (cubic) % | DF |
|---|---|---|---|---|
| 1 Mo | 4.03 | 4.023 | 4.023 | 0.9967 |
| 2 Mo | 4.15 | 4.136 | 4.136 | 0.9931 |
| 3 Mo | 4.21 | 4.188 | 4.188 | 0.9896 |
| 4 Mo | 4.18 | 4.151 | 4.151 | 0.9863 |
| 6 Mo | 4.26 | 4.215 | 4.215 | 0.9791 |
| 1 Yr | 4.40 | 4.306 | 4.306 | 0.9579 |
| 2 Yr | 4.61 | 4.564 | 4.564 | 0.9128 |
| 3 Yr | 4.68 | 4.634 | 4.634 | 0.8702 |
| 5 Yr | 4.74 | 4.694 | 4.694 | 0.7908 |
| 7 Yr | 4.83 | 4.791 | 4.791 | 0.7151 |
| 10 Yr | 4.95 | 4.926 | 4.926 | 0.6110 |
| 20 Yr | 5.35 | 5.440 | 5.440 | 0.3369 |
| 30 Yr | 5.32 | 5.330 | 5.330 | 0.2021 |

* **2s10s**: +34bp on par yields, +36bp on zero rates.
* **10y payer swap**: par rate **4.950%**, annuity 7.858,
  **DV01 0.0799 per 100 notional**.
* **Key-rate DV01 ladder** (per 100, +1bp hat bumps): 0.5y 0.0001, 1y 0.0004, 2y 0.0009, 3y 0.0019, 5y 0.0039, 7y 0.0061, 10y 0.0666, 20y 0.0000, 30y 0.0000.
  The ladder sums to the parallel DV01. The 10y bucket dominates because the pillar grid is sparse
  and the floating leg telescopes (interior DFs cancel in the float leg; the terminal DF does not) --
  a real feature of pillar-wise key rates, and the reason a single DV01 hides curve risk.
* A seasoned 10y payer swap struck at 4.00% fixed is worth **+7.465 per 100**.
* Interpolation check: minimum forward rate on the curve is 4.24% (log-linear)
  and 4.24% (cubic on zeros) -- **no negative forwards** under either on this curve;
  the two interpolations agree to <1bp at the pillars (they are built from the same pillar DFs) and differ
  only between pillars, which is where interpolation choice actually lives.
* Toolkit completeness: a 5y quarterly cap struck at 4.50% with a flat 15% vol **ASSUMPTION**
  prices at **2.257 per 100** (sum of Black caplets on curve forwards).

## Case B -- Black-76 vs Hull-White: the 1y-into-10y swaption

Forward swap rate (1y into 10y): **5.113%**.

* Black-76 with a **15% lognormal vol ASSUMPTION** (no free source of market swaption vols exists;
  this number is an assumption everywhere it appears): ATM price **2.285 per 100**.
* Hull-White one-factor (a = 0.05), with sigma **calibrated** to that ATM price:
  sigma = **96bp** of short-rate vol reproduces the ATM price at
  **2.284 per 100** (difference -0.09bp of notional --
  Monte Carlo noise at 40k antithetic paths).
* The honest cross-check is out-of-sample: at strike 5.61% (+50bp OTM), Black says
  **0.976** and Hull-White says **0.894** -- a difference of
  **-8.1bp of notional (-8.3%)**. That gap is the smile:
  Hull-White is a normal (Bachelier-like) model whose implied lognormal vol falls as strike rises,
  while flat-vol Black keeps 15% at every strike. Two engines agreeing at the money and disagreeing
  8% in the wing is model risk you can measure, not a bug.

## Case C -- Curve PCA on real history, and the level-only hedge

PCA of **709 daily changes** in the real Treasury par curves
(710 curves, Jan 2024 - Nov 2026), Litterman-Scheinkman reproduced on current data:

| Factor | Variance explained | Shape |
|---|---|---|
| PC1 | 79.8% | **level** -- all loadings positive (front 0.02 -> belly 0.40 -> 30y 0.30) |
| PC2 | 10.1% | **slope** -- loadings fall monotonically (+0.39 at 1y to -0.46 at 30y) |
| PC3 | 3.6% | **curvature** -- front/back positive, belly negative |

Three factors explain 93.5% of all curve movement. But "level explains
80%" does **not** mean a one-number hedge is safe:

* Hedging a 10y payer swap's parallel DV01 (0.0799 per 100) with **2y swaps only** requires
  **4.13x** the notional and drives net parallel DV01 to +0.0000 per 100 -- hedged, on paper.
* The residual key-rate profile tells the truth: 1y -0.0010, 2y -0.0772, 3y +0.0019, 5y +0.0039, 7y +0.0061, 10y +0.0666
  (per 100). Gross residual exposure is **0.157 per 100 -- about twice the gross key-rate
  exposure of the unhedged swap (0.080)**, because the hedge concentrates risk in the 2y bucket.
* Scenario: a 1bp 2s10s steepening twist (+1bp at the 10y bucket, -1bp at the 2y bucket) moves the
  "fully DV01-hedged" book by **+0.144 per 100 notional** -- roughly
  1.8x the parallel DV01 the hedge was built to neutralise.

**Lesson:** DV01 is a level hedge. Curve risk lives in the buckets, and the PCA says slope alone is a
10% factor with its own life.
