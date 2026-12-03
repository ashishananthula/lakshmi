"""
Replication of Yaqin et al. (2026), VUBETA 3(3) 646-667:
"FinBERT sentiment + RSI + MA" buy signals, applied to NSE stocks.

Paper rules (copied exactly):
  - Daily sentiment per stock = majority vote of FinBERT labels of that day's headlines
    (weekend/holiday news forwarded to next trading day).
  - BUY signal on day i if: sentiment positive AND RSI(14) < 40 AND close 0.5%-5% below MA20
    AND close above MA50 and within 10% above MA50.
  - Enter at OPEN of day i+1. Exit at the FIRST CLOSE above the entry price
    ("profit-triggered exit"); positions still open at the end are liquidated.
  - Long only. Idle days count as 0 return in Sharpe.
Our data: Google News headlines (kotakn), Nov 2025 - Oct 2026, NIFTY 500, daily OHLC.
Costs: 0.12% per side (delivery). Paper itself tested up to 0.3% per trade.

Variants:
  paper_exact      : sentiment day = headline date (same as paper; admits minor look-ahead)
  strict_no_lookahead : headline dated d only usable from day d+1 (our point-in-time rule)
  tech_only        : same RSI/MA rules, no sentiment (paper's MA/RSI baseline)
  paper_exact_stop5: + 5% stop-loss (paper's SL/TP variant idea)
"""
import os, sys, json, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import metrics  # noqa: E402

NEWS = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\news\gnews_headlines.parquet"
D1 = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers\nifty500_full\2021-10-29_to_2026-10-29\three_years\1D"
SC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "finbert", "finbert_scores.parquet")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "finbert_rsi_ma")
COST = 0.0012


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).rolling(n).mean()   # paper: simple average gain over 14 days
    dn = (-d.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + up / dn)


def load(sym):
    f = os.path.join(D1, f"{sym}_1D_2021-10-29_to_2026-10-29.csv.gz")
    if not os.path.exists(f):
        return None
    d = pd.read_csv(f, usecols=[1, 2, 5])
    d.columns = ["ts", "open", "close"]
    d["date"] = pd.to_datetime(d["ts"].str.slice(0, 10))
    d = d.drop_duplicates("date").set_index("date")[["open", "close"]]
    d["rsi"] = rsi(d["close"])
    d["ma20"] = d["close"].rolling(20).mean()
    d["ma50"] = d["close"].rolling(50).mean()
    pb = (d["ma20"] - d["close"]) / d["ma20"]
    d["tech"] = (d["rsi"] < 40) & (pb >= 0.005) & (pb <= 0.05) & \
                (d["close"] > d["ma50"]) & (d["close"] <= d["ma50"] * 1.10)
    return d


def simulate(px, signals, stop=None, end=None):
    """signals: dict sym -> DatetimeIndex of signal days. Returns daily portfolio returns, trades."""
    rets = {}   # date -> list of position daily returns
    trades = []
    for s, sig_days in signals.items():
        d = px[s]
        dates = d.index
        O, Cc = d["open"].to_numpy(), d["close"].to_numpy()
        free_from = 0
        for sd in sig_days:
            i = dates.searchsorted(sd)
            if i >= len(dates) or dates[i] != sd or i + 1 >= len(dates) or i + 1 < free_from:
                continue
            e = i + 1
            entry = O[e]
            j = e
            while True:
                hit_stop = stop is not None and Cc[j] <= entry * (1 - stop)
                if Cc[j] > entry or hit_stop or j == len(dates) - 1 or (end is not None and dates[j] >= end):
                    break
                j += 1
            # daily returns of this position
            prev = entry
            for k in range(e, j + 1):
                r = Cc[k] / prev - 1
                if k == e:
                    r -= COST
                if k == j:
                    r -= COST
                rets.setdefault(dates[k], []).append(r)
                prev = Cc[k]
            trades.append(dict(sym=s, signal=sd, entry_date=dates[e], exit_date=dates[j],
                               days=j - e + 1, ret=Cc[j] / entry - 1 - 2 * COST,
                               forced_end=(j == len(dates) - 1 and Cc[j] <= entry)))
            free_from = j + 1
    daily = pd.Series({k: np.mean(v) for k, v in rets.items()}).sort_index()
    return daily, pd.DataFrame(trades)


def main():
    os.makedirs(OUT, exist_ok=True)
    g = pd.read_parquet(NEWS)
    sc = pd.read_parquet(SC)
    g = g.merge(sc, on="title", how="inner")
    lab = np.array(["pos", "neg", "neu"])[np.argmax(g[["p_pos", "p_neg", "p_neu"]].to_numpy(), 1)]
    g["lab"] = lab
    g["d0"] = g["published_utc"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.normalize()

    px = {s: load(s) for s in g["sym"].unique()}
    px = {s: d for s, d in px.items() if d is not None}
    cal = pd.DatetimeIndex(sorted(set().union(*[d.index for d in px.values()])))
    cal = cal[cal >= "2025-11-01"]
    days = cal[(cal >= "2025-11-17") & (cal <= "2026-10-29")]

    def sentiment_days(shift_days):
        x = g[g["sym"].isin(px)].copy()
        avail = x["d0"] + pd.Timedelta(days=shift_days)
        pos = cal.searchsorted(pd.DatetimeIndex(avail))
        ok = pos < len(cal)
        x = x[ok]; x["date"] = cal[pos[ok]]
        cnt = x.groupby(["sym", "date", "lab"]).size().unstack(fill_value=0)
        for c in ["pos", "neg", "neu"]:
            if c not in cnt:
                cnt[c] = 0
        posday = cnt[(cnt["pos"] > cnt["neg"]) & (cnt["pos"] > cnt["neu"])].reset_index()
        return posday.groupby("sym")["date"].apply(lambda v: pd.DatetimeIndex(sorted(v))).to_dict()

    def with_tech(sent):
        out = {}
        for s, dd in sent.items():
            t = px[s]["tech"]
            dd = dd[dd.isin(t.index)]
            keep = dd[t.reindex(dd).fillna(False).to_numpy()]
            if len(keep):
                out[s] = keep
        return out

    tech_all = {s: d.index[d["tech"] & (d.index >= "2025-11-17")] for s, d in px.items()}
    variants = {
        "paper_exact": (with_tech(sentiment_days(0)), None),
        "strict_no_lookahead": (with_tech(sentiment_days(1)), None),
        "paper_exact_stop5": (with_tech(sentiment_days(0)), 0.05),
        "tech_only_rsi_ma": (tech_all, None),
    }
    res, yr = {}, {}
    for k, (sig, stop) in variants.items():
        daily, tr = simulate(px, sig, stop)
        print(k, "stocks with signals:", len(sig), "signal days:", sum(len(v) for v in sig.values()), "trades:", len(tr), flush=True)
        if len(tr) == 0:
            continue
        m = metrics(daily, tr.rename(columns={"ret": "net"}).assign(gross=tr["ret"] + 2 * COST), days)
        m["avg_hold_days"] = float(tr["days"].mean()) if len(tr) else 0
        m["open_losers_at_end"] = int(tr["forced_end"].sum()) if len(tr) else 0
        m["active_day_share"] = float(daily.reindex(days).notna().mean())
        res[k] = m
        tr.to_csv(os.path.join(OUT, f"trades_{k}.csv"), index=False)
    all_close = pd.concat({s: d["close"] for s, d in px.items()}, axis=1)
    bh = all_close.pct_change(fill_method=None).mean(1).reindex(days)
    res["buy_and_hold_ew"] = metrics(bh, None, days)
    json.dump(res, open(os.path.join(OUT, "summary.json"), "w"), indent=2, default=float)
    pd.set_option("display.width", 250)
    T = pd.DataFrame(res).T
    print(T[["total_return", "cagr", "sharpe", "max_drawdown", "ann_vol", "trades", "win_rate",
             "profit_factor", "avg_net_bps", "avg_hold_days", "open_losers_at_end", "active_day_share"]].round(3).to_string())


if __name__ == "__main__":
    main()
