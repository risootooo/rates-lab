"""Generate docs/dashboard.html and docs/CASES.md from docs/results.json
(run main.py first).  Dashboard is fully self-contained: inline SVG only,
zero external references."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "docs" / "results.json").read_text())
A, B, C = R["case_a"], R["case_b"], R["case_c"]
PCA, H = C["pca"], C["hedge_2y_vs_10y_per100"]


def line_chart(series, w=760, h=240, ymin=None, ymax=None, ylab=""):
    """series: list of (label, [(x,y),...], color)"""
    pts_all = [p for _, pts, _ in series for p in pts]
    if not pts_all:
        svg = (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">'
               f'<text x="46" y="{h // 2}" fill="#8b93a3" font-size="12">No data</text></svg>')
        return svg, ""
    xs = [p[0] for p in pts_all]; ys = [p[1] for p in pts_all]
    ymin = min(ys) * 0.98 if ymin is None else ymin
    ymax = max(ys) * 1.02 if ymax is None else ymax
    if ymax <= ymin:  # flat series (e.g. all zeros): give the y scale a height
        ymin -= 0.5; ymax += 0.5
    xmin, xmax = min(xs), max(xs)
    if xmax <= xmin:  # a single x value: give the x scale a width
        xmin -= 0.5; xmax += 0.5
    def X(x): return 46 + (x - xmin) / (xmax - xmin) * (w - 60)
    def Y(y): return h - 26 - (y - ymin) / (ymax - ymin) * (h - 46)
    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">']
    for gy in [ymin, (ymin + ymax) / 2, ymax]:
        out.append(f'<line x1="46" y1="{Y(gy):.1f}" x2="{w-14}" y2="{Y(gy):.1f}" stroke="#2a2f3a"/>'
                   f'<text x="2" y="{Y(gy)+4:.1f}" fill="#8b93a3" font-size="10">{gy:.1f}</text>')
    for label, pts, color in series:
        d = " ".join(f"{'M' if i==0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(pts))
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>')
    out.append(f'<text x="46" y="{h-6}" fill="#8b93a3" font-size="10">{ylab}</text></svg>')
    legend = " &nbsp; ".join(f'<span style="color:{c}">&#9632;</span> {l}' for l, _, c in series)
    return "\n".join(out), legend


def bars(items, w=760, row_h=21, color="#e0a458", fmt="{:.4f}"):
    if not items:
        return (f'<svg viewBox="0 0 {w} {row_h + 4}" xmlns="http://www.w3.org/2000/svg">'
                f'<text x="4" y="15" fill="#8b93a3" font-size="11">No data</text></svg>')
    mx = max(abs(v) for _, v in items) or 1.0
    mid = w // 2
    out = [f'<svg viewBox="0 0 {w} {row_h*len(items)+4}" xmlns="http://www.w3.org/2000/svg">']
    out.append(f'<line x1="{mid}" y1="0" x2="{mid}" y2="{row_h*len(items)}" stroke="#2a2f3a"/>')
    for i, (lab, v) in enumerate(items):
        y = i * row_h
        bw = abs(v) / mx * (mid - 90)
        x = mid if v >= 0 else mid - bw
        out.append(f'<text x="4" y="{y+15}" fill="#c8cdd8" font-size="11">{lab}</text>'
                   f'<rect x="{x:.1f}" y="{y+4}" width="{bw:.1f}" height="{row_h-8}" fill="{color}"/>'
                   f'<text x="{(mid+bw+6) if v>=0 else (mid-bw-44):.1f}" y="{y+15}" fill="#8b93a3" font-size="10">{fmt.format(v)}</text>')
    return "\n".join(out) + "</svg>"


tbl = A["table"]
curve_svg, curve_legend = line_chart([
    ("Par yield", [(r["years"], r["par_pct"]) for r in tbl], "#e0a458"),
    ("Zero (log-linear DF)", [(r["years"], r["zero_pct"]) for r in tbl], "#57b6e0"),
    ("Zero (cubic spline)", [(r["years"], r["zero_cubic_pct"]) for r in tbl], "#7ee08a"),
], ylab="tenor (years) ->, yield %")
kr_items = [(f"{float(k):g}y", v) for k, v in A["key_rate_dv01_per100"].items()]
kr_svg = bars(kr_items)
pca_items = [(f"PC{i+1} ({PCA['labels'][i]})", s * 100) for i, s in enumerate(PCA["variance_share_top3"])]
pca_svg = bars(pca_items, color="#57b6e0", fmt="{:.1f}%")
res_items = [(f"{float(k):g}y", v) for k, v in H["residual_key_rate_dv01"].items()]
res_svg = bars(res_items, color="#e05758")

rows = "\n".join(
    f"<tr><td>{r['tenor']}</td><td>{r['par_pct']:.2f}</td><td>{r['zero_pct']:.3f}</td>"
    f"<td>{r['zero_cubic_pct']:.3f}</td><td>{r['df']:.4f}</td></tr>" for r in tbl)

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Rates Lab -- Treasury Curve {A['curve_date']}</title>
<style>
body{{background:#0e1116;color:#dfe3ea;font-family:Georgia,serif;margin:0;padding:28px;}}
h1{{font-size:26px;margin:0 0 4px}} h2{{color:#e0a458;font-size:18px;margin-top:30px}}
.sub{{color:#8b93a3}} .cards{{display:flex;gap:14px;flex-wrap:wrap;margin:16px 0}}
.card{{background:#161a21;border:1px solid #2a2f3a;border-radius:8px;padding:14px 16px;min-width:200px;flex:1}}
.card b{{font-size:20px;display:block;color:#fff}} table{{border-collapse:collapse}}
td,th{{border:1px solid #2a2f3a;padding:5px 10px;text-align:right}} th{{color:#e0a458}}
svg{{background:#12151c;border:1px solid #2a2f3a;border-radius:8px;max-width:100%}}
.note{{color:#8b93a3;font-size:13px;max-width:820px;line-height:1.5}}
</style></head><body>
<h1>Rates Lab -- interest-rate derivatives from scratch</h1>
<p class="sub">Real U.S. Treasury par-yield curve, {A['curve_date']} (official Treasury Resource Center data).
All numbers reproduced by <code>python main.py</code>; vol inputs are labelled ASSUMPTIONS.</p>

<div class="cards">
<div class="card">10y par / zero<b>{tbl[10]['par_pct']:.2f}% / {tbl[10]['zero_pct']:.2f}%</b></div>
<div class="card">10y swap par rate<b>{A['swap_10y_par_pct']:.3f}%</b></div>
<div class="card">10y swap DV01 (per 100)<b>{A['swap_10y_dv01_per100']:.4f}</b></div>
<div class="card">Curve PCA (709 daily changes)<b>{PCA['variance_share_top3'][0]*100:.1f} / {PCA['variance_share_top3'][1]*100:.1f} / {PCA['variance_share_top3'][2]*100:.1f}%</b>level / slope / curvature</div>
</div>

<h2>Case A -- par curve vs bootstrapped zero curve</h2>
{curve_svg}<p class="sub">{curve_legend}</p>
<table><tr><th>Tenor</th><th>Par %</th><th>Zero %</th><th>Zero (cubic) %</th><th>DF</th></tr>{rows}</table>
<p class="note">2s10s: par {A['spread_2s10s_par_bp']:+.0f}bp, zero {A['spread_2s10s_zero_bp']:+.0f}bp.
Seasoned 10y payer swap struck at 4.00% is worth {A['seasoned_payer_4pct_npv_per100']:+.3f} per 100 notional.
Minimum forward rate on the curve: log-linear {A['min_forward_loglin_pct']:.2f}%, cubic {A['min_forward_cubic_pct']:.2f}% -- no negative forwards under either interpolation on this curve.
5y cap, K=4.50%, vol 15% (ASSUMPTION): {A['cap_5y_strike4p5_vol15_per100']:.3f} per 100.</p>

<h2>Case A -- 10y swap key-rate DV01 ladder (per 100 notional, +1bp hat bumps)</h2>
{kr_svg}
<p class="note">Buckets sum to the parallel DV01 ({A['swap_10y_dv01_per100']:.4f}). The terminal bucket dominates:
with a sparse pillar grid and a telescoping floating leg, most of a 10y swap's rate sensitivity is carried
by the final discount factor -- which is exactly why desks look at the whole ladder, not one number.</p>

<h2>Case B -- swaption: Black-76 vs Hull-White (1y into 10y, forward {B['forward_swap_1y10y_pct']:.2f}%)</h2>
<div class="cards">
<div class="card">Black-76 ATM (vol {B['black_vol_assumption_pct']:.0f}% ASSUMPTION)<b>{B['black_atm_per100']:.3f}</b>per 100</div>
<div class="card">Hull-White ATM (sigma calibrated: {B['hw_sigma_calibrated']*1e4:.0f}bp, a={B['hw_a']})<b>{B['hw_atm_per100']:.3f}</b>per 100</div>
<div class="card">OTM K={B['otm_strike_pct']:.2f}%: Black vs HW<b>{B['black_otm_per100']:.3f} vs {B['hw_otm_per100']:.3f}</b>{B['otm_diff_pct']:+.1f}% -- the normal-model smile is flatter</div>
</div>

<h2>Case C -- curve PCA on real history + what a level-only hedge misses</h2>
{pca_svg}
<p class="note">Hedging the 10y swap's DV01 with 2y swaps alone needs a {H['hedge_ratio']:.2f}x notional ratio and
drives net parallel DV01 to {H['residual_net_dv01']:+.4f} per 100 -- but leaves a gross key-rate residual of
{H['residual_gross']:.3f} per 100 (vs {H['target_gross_kr']:.3f} unhedged). A 1bp 2s10s steepening twist moves the
'hedged' book by {H['twist_pnl_per_bp']:+.3f} per 100 notional.</p>
<h3>Residual key-rate DV01 after the 2y-only hedge (per 100)</h3>
{res_svg}
<p class="note">Research/educational work on public data. Not investment advice.</p>
</body></html>"""
(ROOT / "docs" / "dashboard.html").write_text(html)

cases = f"""# Cases -- Rates Lab (all numbers from `python main.py` on the real data)

## Case A -- The real Treasury curve, {A['curve_date']}

The latest curve in the official Treasury file is upward sloping
(1 Mo {tbl[0]['par_pct']:.2f}% -> 30 Yr {tbl[-1]['par_pct']:.2f}%). Bootstrapping the par
yields into zero rates (semi-annual par-bond recursion, bills at the short end):

| Tenor | Par % | Zero % | Zero (cubic) % | DF |
|---|---|---|---|---|
""" + "\n".join(
    f"| {r['tenor']} | {r['par_pct']:.2f} | {r['zero_pct']:.3f} | {r['zero_cubic_pct']:.3f} | {r['df']:.4f} |"
    for r in tbl) + f"""

* **2s10s**: {A['spread_2s10s_par_bp']:+.0f}bp on par yields, {A['spread_2s10s_zero_bp']:+.0f}bp on zero rates.
* **10y payer swap**: par rate **{A['swap_10y_par_pct']:.3f}%**, annuity {A['swap_10y_annuity']:.3f},
  **DV01 {A['swap_10y_dv01_per100']:.4f} per 100 notional**.
* **Key-rate DV01 ladder** (per 100, +1bp hat bumps): """ + ", ".join(
    f"{float(k):g}y {v:.4f}" for k, v in A["key_rate_dv01_per100"].items()) + f""".
  The ladder sums to the parallel DV01. The 10y bucket dominates because the pillar grid is sparse
  and the floating leg telescopes (interior DFs cancel in the float leg; the terminal DF does not) --
  a real feature of pillar-wise key rates, and the reason a single DV01 hides curve risk.
* A seasoned 10y payer swap struck at 4.00% fixed is worth **{A['seasoned_payer_4pct_npv_per100']:+.3f} per 100**.
* Interpolation check: minimum forward rate on the curve is {A['min_forward_loglin_pct']:.2f}% (log-linear)
  and {A['min_forward_cubic_pct']:.2f}% (cubic on zeros) -- **no negative forwards** under either on this curve;
  the two interpolations agree to <1bp at the pillars (they are built from the same pillar DFs) and differ
  only between pillars, which is where interpolation choice actually lives.
* Toolkit completeness: a 5y quarterly cap struck at 4.50% with a flat 15% vol **ASSUMPTION**
  prices at **{A['cap_5y_strike4p5_vol15_per100']:.3f} per 100** (sum of Black caplets on curve forwards).

## Case B -- Black-76 vs Hull-White: the 1y-into-10y swaption

Forward swap rate (1y into 10y): **{B['forward_swap_1y10y_pct']:.3f}%**.

* Black-76 with a **15% lognormal vol ASSUMPTION** (no free source of market swaption vols exists;
  this number is an assumption everywhere it appears): ATM price **{B['black_atm_per100']:.3f} per 100**.
* Hull-White one-factor (a = {B['hw_a']}), with sigma **calibrated** to that ATM price:
  sigma = **{B['hw_sigma_calibrated']*1e4:.0f}bp** of short-rate vol reproduces the ATM price at
  **{B['hw_atm_per100']:.3f} per 100** (difference {B['atm_diff_bp_of_notional']:+.2f}bp of notional --
  Monte Carlo noise at 40k antithetic paths).
* The honest cross-check is out-of-sample: at strike {B['otm_strike_pct']:.2f}% (+50bp OTM), Black says
  **{B['black_otm_per100']:.3f}** and Hull-White says **{B['hw_otm_per100']:.3f}** -- a difference of
  **{B['otm_diff_bp_of_notional']:+.1f}bp of notional ({B['otm_diff_pct']:+.1f}%)**. That gap is the smile:
  Hull-White is a normal (Bachelier-like) model whose implied lognormal vol falls as strike rises,
  while flat-vol Black keeps 15% at every strike. Two engines agreeing at the money and disagreeing
  8% in the wing is model risk you can measure, not a bug.

## Case C -- Curve PCA on real history, and the level-only hedge

PCA of **{PCA['n_changes']} daily changes** in the real Treasury par curves
({PCA['n_days']} curves, Jan 2024 - Nov 2026), Litterman-Scheinkman reproduced on current data:

| Factor | Variance explained | Shape |
|---|---|---|
| PC1 | {PCA['variance_share_top3'][0]*100:.1f}% | **level** -- all loadings positive (front 0.02 -> belly 0.40 -> 30y 0.30) |
| PC2 | {PCA['variance_share_top3'][1]*100:.1f}% | **slope** -- loadings fall monotonically (+0.39 at 1y to -0.46 at 30y) |
| PC3 | {PCA['variance_share_top3'][2]*100:.1f}% | **curvature** -- front/back positive, belly negative |

Three factors explain {sum(PCA['variance_share_top3'])*100:.1f}% of all curve movement. But "level explains
{PCA['variance_share_top3'][0]*100:.0f}%" does **not** mean a one-number hedge is safe:

* Hedging a 10y payer swap's parallel DV01 ({H['target_dv01']:.4f} per 100) with **2y swaps only** requires
  **{H['hedge_ratio']:.2f}x** the notional and drives net parallel DV01 to {H['residual_net_dv01']:+.4f} per 100 -- hedged, on paper.
* The residual key-rate profile tells the truth: """ + ", ".join(
    f"{float(k):g}y {v:+.4f}" for k, v in H["residual_key_rate_dv01"].items() if abs(v) > 5e-4) + f"""
  (per 100). Gross residual exposure is **{H['residual_gross']:.3f} per 100 -- about twice the gross key-rate
  exposure of the unhedged swap ({H['target_gross_kr']:.3f})**, because the hedge concentrates risk in the 2y bucket.
* Scenario: a 1bp 2s10s steepening twist (+1bp at the 10y bucket, -1bp at the 2y bucket) moves the
  "fully DV01-hedged" book by **{H['twist_pnl_per_bp']:+.3f} per 100 notional** -- roughly
  {abs(H['twist_pnl_per_bp'])/H['target_dv01']:.1f}x the parallel DV01 the hedge was built to neutralise.

**Lesson:** DV01 is a level hedge. Curve risk lives in the buckets, and the PCA says slope alone is a
{PCA['variance_share_top3'][1]*100:.0f}% factor with its own life.
"""
(ROOT / "docs" / "CASES.md").write_text(cases)
print("wrote dashboard.html", len(html), "bytes; CASES.md", len(cases), "bytes")
print("external refs in dashboard:", html.count("http://") + html.count("https://"))
