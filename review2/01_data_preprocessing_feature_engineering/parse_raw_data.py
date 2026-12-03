"""STEP 1 - How the raw NSE files are parsed, validated and cleaned.

What it does (all reads are read-only):
  1. Inventories the raw Fyers NSE files (1-minute, daily, weekly, monthly) and the alternative-data tables.
  2. Shows the raw file format (first lines of a minute and a daily file).
  3. Parses 1-minute files with an explicit parser: schema check, IST timestamps, sort, de-duplicate, session filter,
     OHLC consistency, missing values. Runs it on a random 20-stock sample and reports quality per stock.
  4. Builds the daily panel (date x stock) and finds stray sessions (dates where almost no stock has a bar).
  5. Reconciles daily bars with 1-minute bars aggregated to a day (open/high/low/close/volume).

Outputs -> outputs/: raw_samples.txt, file_inventory.csv, alt_data_inventory.csv, minute_parsing_report.csv,
                     daily_panel_report.json, daily_minute_reconciliation.csv, fig_daily_coverage.png
Run:  python review2/01_data_preprocessing_feature_engineering/parse_raw_data.py
"""
import glob, gzip, json, os, random, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, DAILY_DIR, FYERS, MINUTE_DIR, NEWS, PAL, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = out_dir(__file__)
t0 = time.time()
EXPECTED_COLS = ["symbol", "timestamp_ist", "open", "high", "low", "close", "volume", "resolution", "data_type"]
SESSION_START, SESSION_END = "09:15", "15:29"      # NSE cash market, last 1-minute bar starts 15:29


# ------------------------------------------------------------------ 1. inventory
inv = []
for res in ["1", "1D", "1W", "1M"]:
    files = glob.glob(str(FYERS / res / "*.csv.gz"))
    inv.append(dict(resolution={"1": "1-minute", "1D": "daily", "1W": "weekly", "1M": "monthly"}[res], files=len(files),
                    size_mb=round(sum(os.path.getsize(f) for f in files) / 1e6, 1),
                    example=os.path.basename(files[0]) if files else ""))
pd.DataFrame(inv).to_csv(OUT / "file_inventory.csv", index=False)
print(pd.DataFrame(inv).to_string(index=False))

alt = []
for f in sorted(glob.glob(str(NEWS / "*.parquet"))):
    try:
        d = pd.read_parquet(f)
        alt.append(dict(table=os.path.basename(f), rows=len(d), columns=len(d.columns), fields=", ".join(map(str, d.columns[:10]))))
    except Exception as e:
        alt.append(dict(table=os.path.basename(f), rows=None, columns=None, fields=f"unreadable: {e}"[:80]))
pd.DataFrame(alt).to_csv(OUT / "alt_data_inventory.csv", index=False)

# ------------------------------------------------------------------ 2. raw format
minute_files = sorted(glob.glob(str(MINUTE_DIR / "*.csv.gz")))
daily_files = sorted(glob.glob(str(DAILY_DIR / "*.csv.gz")))
with open(OUT / "raw_samples.txt", "w", encoding="utf-8") as fh:
    for label, f in [("1-MINUTE FILE", minute_files[0]), ("DAILY FILE", daily_files[0])]:
        fh.write(f"===== {label}: {os.path.basename(f)}\n")
        with gzip.open(f, "rt", encoding="utf-8-sig") as g:
            for _ in range(4):
                fh.write(g.readline())
        fh.write("\n")
    fh.write("Notes: timestamps carry the +05:30 (IST) offset. Daily candles are stamped 05:30 IST (= 00:00 UTC), so the\n"
             "parser keeps only the calendar date for daily bars. 'data_type' confirms these are OHLCV candles, not depth.\n")


# ------------------------------------------------------------------ 3. minute parser
def parse_minute(path: str) -> tuple[pd.DataFrame, dict]:
    """Parse one Fyers 1-minute file into a clean frame + a quality report. Never modifies the source file."""
    raw = pd.read_csv(path, encoding="utf-8-sig")
    rep = dict(file=os.path.basename(path), sym=os.path.basename(path).split("_1_")[0], raw_rows=len(raw),
               schema_ok=list(raw.columns) == EXPECTED_COLS)
    df = raw[["timestamp_ist", "open", "high", "low", "close", "volume"]].copy()
    ts = pd.to_datetime(df.pop("timestamp_ist"), utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    df.insert(0, "ts", ts)
    rep["missing_values"] = int(df.isna().sum().sum())
    df = df.dropna().sort_values("ts")
    rep["duplicate_timestamps"] = int(df.ts.duplicated().sum())
    df = df.drop_duplicates("ts", keep="last")
    hm = df.ts.dt.strftime("%H:%M")
    outside = ~hm.between(SESSION_START, SESSION_END)
    rep["outside_session_bars"] = int(outside.sum())
    df = df[~outside]
    bad = (df.high < df[["open", "close"]].max(axis=1)) | (df.low > df[["open", "close"]].min(axis=1)) | (df.high < df.low) | (df[["open", "high", "low", "close"]] <= 0).any(axis=1)
    rep["ohlc_inconsistent_bars"] = int(bad.sum())
    rep["zero_volume_bars"] = int((df.volume == 0).sum())
    df = df[~bad]
    per_day = df.groupby(df.ts.dt.date).size()
    rep.update(clean_rows=len(df), sessions=len(per_day), complete_sessions_pct=round(100 * (per_day >= 375).mean(), 2),
               median_bars_per_session=float(per_day.median()), first=str(df.ts.min()), last=str(df.ts.max()))
    return df, rep


random.seed(7)
sample = random.sample(minute_files, 20)
reports, parsed = [], {}
for f in sample:
    df, rep = parse_minute(f)
    reports.append(rep)
    parsed[rep["sym"]] = df
R = pd.DataFrame(reports)
R.to_csv(OUT / "minute_parsing_report.csv", index=False)
print(f"\n[minute] {len(R)} stocks, {R.raw_rows.sum():,} raw rows -> {R.clean_rows.sum():,} clean rows; "
      f"complete sessions {R.complete_sessions_pct.mean():.1f}%; duplicates {R.duplicate_timestamps.sum()}; "
      f"bad OHLC {R.ohlc_inconsistent_bars.sum()}; schema ok {R.schema_ok.all()}")
first_sym = R.sym.iloc[0]
parsed[first_sym].head(400).to_csv(OUT / f"sample_parsed_minute_{first_sym}.csv", index=False)

# ------------------------------------------------------------------ 4. daily panel
from astraquant import data  # noqa: E402
P = data.load_daily()                       # parses every daily file once and caches data_cache/daily_ohlcv.parquet
close = P["close"]
cnt = close.notna().sum(axis=1)
stray = cnt < 0.5 * cnt.median()
panel_rep = dict(stocks=int(close.shape[1]), raw_days=int(len(close)), first=str(close.index[0].date()), last=str(close.index[-1].date()),
                 cells=int(close.size), missing_cells_pct=round(100 * close.isna().mean().mean(), 2),
                 median_stocks_per_day=float(cnt.median()), stray_sessions=[str(d.date()) for d in close.index[stray]],
                 stray_rule="a date is dropped when fewer than 50% of the median number of stocks have a bar",
                 days_after_cleaning=int((~stray).sum()),
                 extreme_jumps_gt_50pct=int((np.log(close).diff().abs() > 0.5).sum().sum()),
                 note="Missing cells are mostly stocks that listed or joined the index after Oct 2021 (not errors).")
json.dump(panel_rep, open(OUT / "daily_panel_report.json", "w"), indent=2)
print("[daily]", {k: v for k, v in panel_rep.items() if k not in ("note", "stray_rule")})

fig, ax = plt.subplots(figsize=(11, 3.4))
ax.plot(cnt.index, cnt, color=PAL["sage"], lw=1)
ax.scatter(cnt.index[stray], cnt[stray], color=PAL["red"], zorder=3, label="stray session (removed)")
ax.set_title("Stocks with a daily bar on each date"); ax.set_ylabel("stocks"); ax.legend(frameon=False)
save(fig, OUT / "fig_daily_coverage.png")

# ------------------------------------------------------------------ 5. reconcile minute -> daily
rec = []
for sym in list(parsed)[:5]:
    m = parsed[sym]
    agg = m.groupby(m.ts.dt.normalize()).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                              close=("close", "last"), volume=("volume", "sum"))
    d = pd.DataFrame({k: P[k][sym] for k in ["open", "high", "low", "close", "volume"]}).dropna()
    j = agg.join(d, rsuffix="_daily", how="inner")
    for k in ["open", "high", "low", "close", "volume"]:
        rel = (j[k] / j[k + "_daily"] - 1).abs()
        rec.append(dict(sym=sym, field=k, days=len(j), median_abs_diff_pct=round(100 * rel.median(), 4),
                        pct_days_within_0_5pct=round(100 * (rel < 0.005).mean(), 2)))
pd.DataFrame(rec).to_csv(OUT / "daily_minute_reconciliation.csv", index=False)
print(pd.DataFrame(rec).groupby("field")[["median_abs_diff_pct", "pct_days_within_0_5pct"]].mean().round(3))
print(f"done in {time.time() - t0:.0f}s -> {OUT}")
