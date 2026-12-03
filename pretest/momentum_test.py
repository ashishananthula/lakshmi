"""
Monthly momentum portfolio on NIFTY 500 (read-only kotakn daily data).

Rules fixed BEFORE running (no parameter search):
  - Score  = average z-score of (6m return / 1y vol) and (12m return / 1y vol), skipping the
             last month (21 days)  [Jegadeesh-Titman 1993; NSE Momentum index methodology]
  - Hold   = top 20 stocks, equal weight, rebalanced on the first trading day of each month.
  - Trade  = signal from close of day t-1, executed at close of day t (1-day lag, no look-ahead).
  - Costs  = 12 bps per side on turnover (delivery: STT 0.1% + charges + slippage).
  - Regime = (a) none, (b) 200-day MA on the equal-weight market, (c) Statistical Jump Model.
             In the bad regime the portfolio holds 50% cash.
Robustness: top-10 and top-30 reported alongside (not used to pick the headline).
"""
import os, sys, json, time, warnings
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import JumpModel, metrics  # noqa: E402

warnings.filterwarnings("ignore")
D1 = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers\nifty500_full\2021-10-29_to_2026-10-29\three_years\1D"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "momentum")
COST = 0.0012
CAPITAL = 1_000_000


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_closes():
    cl, vol = {}, {}
    for f in os.listdir(D1):
        if not f.endswith(".csv.gz"):
            continue
        s = f.split("_1D_")[0]
        d = pd.read_csv(os.path.join(D1, f), usecols=[1, 5, 6])
        d.columns = ["ts", "close", "volume"]
        d["date"] = pd.to_datetime(d["ts"].str.slice(0, 10))
        d = d.drop_duplicates("date").set_index("date")
        cl[s], vol[s] = d["close"], d["close"] * d["volume"]
    return pd.DataFrame(cl).sort_index(), pd.DataFrame(vol).sort_index()


def run(C, TV, topn, regime_scale):
    R = C.pct_change(fill_method=None)
    lr = np.log(C).diff()
    vol1y = lr.rolling(252, min_periods=200).std() * np.sqrt(252)
    m6 = C.shift(21) / C.shift(126) - 1
    m12 = C.shift(21) / C.shift(252) - 1
    def z(x):
        return x.sub(x.mean(1), axis=0).div(x.std(1), axis=0)
    score = (z(m6 / vol1y) + z(m12 / vol1y)) / 2
    liq = TV.rolling(63, min_periods=40).median()
    liq_ok = liq.rank(axis=1, pct=True) >= 0.2          # drop the 20% least liquid
    score = score.where(liq_ok)

    dates = C.index
    per = dates.to_period("M")
    month_first = set(dates[np.r_[True, per[1:] != per[:-1]]])
    W = pd.DataFrame(0.0, index=dates, columns=C.columns)
    cur = pd.Series(0.0, index=C.columns)
    holdings = {}
    for i, d in enumerate(dates):
        if d in month_first and i > 0:
            sc = score.iloc[i - 1].dropna()                # signal known at previous close
            if len(sc) >= topn:
                top = sc.nlargest(topn).index
                cur = pd.Series(0.0, index=C.columns); cur[top] = 1.0 / topn
                holdings[d] = list(top)
        W.iloc[i] = cur
    # portfolio: weights set at close of rebalance day -> earn from next day
    Wl = W.shift(1).fillna(0.0)
    scale = regime_scale.reindex(dates).fillna(1.0)
    Wl = Wl.mul(scale.shift(1).fillna(1.0), axis=0)
    gross = (Wl * R.fillna(0)).sum(1)
    turn = (Wl - Wl.shift(1)).abs().sum(1).fillna(0)
    net = gross - turn * COST
    return net, turn, holdings


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    C, TV = load_closes()
    log(f"loaded {C.shape[1]} stocks, {C.index[0].date()} -> {C.index[-1].date()}")
    mkt = C.pct_change(fill_method=None).mean(1).fillna(0)
    mkt_idx = (1 + mkt).cumprod()
    start = C.index[260]                       # first date with full 1-year lookback
    days = C.index[C.index >= start]

    # regimes (causal)
    ma = (mkt_idx > mkt_idx.rolling(200).mean()).astype(float)
    reg_ma = ma.map({1.0: 1.0, 0.0: 0.5})
    RX = np.column_stack([mkt.ewm(halflife=5).mean(),
                          np.log(np.sqrt((mkt ** 2).ewm(halflife=10).mean()) + 1e-6),
                          mkt.ewm(halflife=20).mean()])
    fit_mask = C.index < start                 # fit JM only on pre-test year
    mu, sd = RX[fit_mask].mean(0), RX[fit_mask].std(0)
    Z = (RX - mu) / sd
    jm = JumpModel(K=2, lam=15.0).fit(Z[fit_mask])
    st = jm.filter(Z)
    bad = int(np.argmax(jm.mu[:, 1]))
    reg_jm = pd.Series(np.where(st == bad, 0.5, 1.0), index=C.index)
    none = pd.Series(1.0, index=C.index)

    results, curves, yearly = {}, {}, {}
    for name, topn, reg in [("mom20", 20, none), ("mom20_ma200", 20, reg_ma), ("mom20_jm", 20, reg_jm),
                            ("mom10", 10, none), ("mom30", 30, none)]:
        net, turn, hold = run(C, TV, topn, reg)
        net = net.reindex(days)
        m = metrics(net, None, days)
        m["annual_turnover_x"] = float(turn.reindex(days).sum() / (len(days) / 252))
        results[name] = m
        curves[name] = (1 + net).cumprod()
        yearly[name] = net.groupby(net.index.year).apply(lambda x: (1 + x).prod() - 1)
        if name == "mom20":
            last = max(hold)
            results[name]["latest_holdings"] = f"{last.date()}: " + ", ".join(hold[last])
    bh = mkt.reindex(days)
    results["nifty500_ew_buyhold"] = metrics(bh, None, days)
    curves["nifty500_ew_buyhold"] = (1 + bh).cumprod()
    yearly["nifty500_ew_buyhold"] = bh.groupby(bh.index.year).apply(lambda x: (1 + x).prod() - 1)

    Y = pd.DataFrame(yearly)
    json.dump(dict(strategies=results, yearly=Y.to_dict(), test_start=str(start.date()),
                   runtime_sec=time.time() - t0), open(os.path.join(OUT, "summary.json"), "w"),
              indent=2, default=float)
    pd.DataFrame(results).T.to_csv(os.path.join(OUT, "strategies.csv"))
    Y.to_csv(os.path.join(OUT, "yearly_returns.csv"))
    pd.DataFrame(curves).to_csv(os.path.join(OUT, "equity_curves.csv"))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 6))
        for k, v in curves.items():
            ax.plot(v.index, v.values, label=k)
        ax.legend(); ax.grid(alpha=0.3); ax.set_title("Monthly momentum, after 12 bps/side costs")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "equity.png"), dpi=120)
    except Exception as e:
        log("plot failed", e)
    pd.set_option("display.width", 220)
    print(pd.DataFrame(results).T.drop(columns=["latest_holdings"], errors="ignore").round(4).to_string())
    print((Y * 100).round(1).to_string())
    print(results["mom20"].get("latest_holdings"))
    log(f"test period {start.date()} -> {C.index[-1].date()}, done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
