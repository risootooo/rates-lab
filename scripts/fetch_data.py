"""
Fetch the official U.S. Treasury Daily Par Yield Curve Rates.

Source: U.S. Department of the Treasury, Resource Center --
Daily Treasury Par Yield Curve Rates, one page per month:

  https://home.treasury.gov/resource-center/data-chart-center/interest-rates/
      TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=YYYYMM

(The static /sites/default/files/interest-rates/yieldYYYY.csv files are
no longer served as CSV by treasury.gov -- they return the HTML portal
page -- so this script uses the same TextView pages a browser user
gets, and parses the published HTML table.  Exactly what was fetched,
and when, is recorded in data/PROVENANCE.md.)

Output: data/raw/treasury_par_yields.csv  (Date + one column per tenor)
"""
from __future__ import annotations

import io
import sys
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

BASE = ("https://home.treasury.gov/resource-center/data-chart-center/"
        "interest-rates/TextView?type=daily_treasury_yield_curve"
        "&field_tdr_date_value_month={yyyymm}")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126 Safari/537.36"}
KEEP = ["1 Mo", "2 Mo", "3 Mo", "4 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr",
        "5 Yr", "7 Yr", "10 Yr", "20 Yr", "30 Yr"]


def fetch_month(yyyymm: str) -> pd.DataFrame | None:
    req = urllib.request.Request(BASE.format(yyyymm=yyyymm), headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    tables = pd.read_html(io.StringIO(html))
    for t in tables:
        cols = [str(c) for c in t.columns]
        if any("Date" in c for c in cols) and any("10 Yr" in c for c in cols):
            t = t.copy()
            t.columns = cols
            date_col = [c for c in cols if "Date" in c][0]
            out = pd.DataFrame({"Date": t[date_col]})
            for k in KEEP:
                match = [c for c in cols if c.strip() == k]
                out[k] = pd.to_numeric(t[match[0]], errors="coerce") if match else pd.NA
            return out
    return None


def main(first="202401", last="202611"):
    frames, fetched = [], []
    y, m = int(first[:4]), int(first[4:])
    end_y, end_m = int(last[:4]), int(last[4:])
    while (y, m) <= (end_y, end_m):
        yyyymm = f"{y}{m:02d}"
        try:
            df = fetch_month(yyyymm)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"{yyyymm}: FAILED {exc}", file=sys.stderr)
            df = None
        if df is not None and len(df):
            frames.append(df)
            fetched.append(yyyymm)
            print(f"{yyyymm}: {len(df)} rows")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    all_df = pd.concat(frames, ignore_index=True)
    all_df["Date"] = pd.to_datetime(all_df["Date"], format="%m/%d/%Y")
    all_df = all_df.dropna(subset=["Date"]).sort_values("Date").drop_duplicates("Date")
    out = Path(__file__).resolve().parent.parent / "data" / "raw" / "treasury_par_yields.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(out, index=False, date_format="%Y-%m-%d")
    print(f"wrote {out}: {len(all_df)} rows, {all_df['Date'].min().date()} .. "
          f"{all_df['Date'].max().date()}, months fetched: {len(fetched)}")


if __name__ == "__main__":
    main()
