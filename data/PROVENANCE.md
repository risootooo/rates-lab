# Data provenance

## Primary source (required, official)

**U.S. Department of the Treasury, Resource Center — Daily Treasury Par
Yield Curve Rates**, fetched **2026-11-04** via `scripts/fetch_data.py`.

* Page pattern (one per month, the same page a browser user gets):
  `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=YYYYMM`
* Months fetched: 202401–202611 (35 monthly pages).
* Result: `data/raw/treasury_par_yields.csv` — **710 daily curves,
  2024-01-02 to 2026-11-03**, tenors 1 Mo … 30 Yr, values in percent,
  exactly as published (no adjustment, no interpolation at fetch time).
* Fetch note: the older static files
  (`home.treasury.gov/sites/default/files/interest-rates/yieldYYYY.csv`)
  no longer return CSV — they serve the HTML portal page — so the
  TextView pages above were used instead, and their published HTML
  tables parsed. This is documented here rather than silently changed.

## Cross-check source

**FRED (Federal Reserve Bank of St. Louis)**, public graph CSV
(`fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO,DGS2,DGS10,DGS30`,
no API key required), fetched 2026-11-04, trimmed to 2024+:
`data/raw/fred_dgs_crosscheck.csv`. Spot check 2026-11-02: FRED
3Mo 4.21 / 2Y 4.59 / 10Y 4.91 / 30Y 5.28 — **identical** to the Treasury
file for that date. FRED is used for nothing else; all pricing runs on
the Treasury data.

## What is NOT real data

* Swaption/cap volatilities: **ASSUMPTIONS** (flat 15% lognormal Black
  vol; Hull-White a = 0.05 with sigma either assumed or calibrated to
  the Black assumption, as labelled). No free source of market
  swaption vols exists, and none is claimed.
* Everything else — curves, swaps, PCA, hedges — is computed from the
  Treasury file above.
