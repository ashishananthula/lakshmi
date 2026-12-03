"""
Disciplined variant search: fixed list of research-backed stock-selection rules.
Selection ONLY on 2023-01-01 .. 2025-12-31 (by Sharpe). 2026 is the untouched hold-out.

Variants
  V1 mom_vol20_m   vol-adjusted 6m+12m momentum, top 20, monthly         (NSE Momentum index style)
  V2 mom_vol10_m   same, top 10 (concentrated)
  V3 mom_vol20_w   same, top 20, weekly rebalance
  V4 hi52_20_m     52-week-high proximity, top 20                        (George & Hwang 2004)
  V5 resid20_m     residual (market-adjusted) momentum / vol, top 20     (Blitz, Huij & Martens 2011)
  V6 fip20_m       12m momentum + frog-in-the-pan continuity, top 20     (Da, Gurun & Warachka 2014)
  V7 mom_hi52_20_m momentum rank + 52w-high rank, top 20
  V8 mom3_vol20_m  3m vol-adjusted momentum, top 20 (short-horizon)
  each also with a 200-day-MA filter on the market (50% cash when below)  -> 16 variants
Costs 12 bps/side. Survivorship bias: universe = today's NIFTY 500 list.
"""
import os, sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import metrics  # noqa: E402
from momentum_test import load_closes  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "variant_search")
COST = 0.0012


def backtest(C, R, score, topn, freq, scale):
    dates = C.index
    per = dates.to_period("W" if freq == "w" else "M")
    rebal = set(dates[np.r_[True, per[1:] != per[:-1]]])
    W = np.zeros(C.shape)
    cur = np.zeros(C.shape[1])
    S = score.to_numpy()
    for i, d in enumerate(dates):
        if i > 0 and d in rebal:
            s = S[i - 1]
            ok = ~np.isnan(s)
            if ok.sum() >= topn:
                idx = np.where(ok)[0][np.argsort(-s[ok])[:topn]]
                cur = np.zeros(C.shape[1]); cur[idx] = 1.0 / topn
        W[i] = cur
    W = pd.DataFrame(W, index=dates, columns=C.columns).shift(1).fillna(0.0)
    W = W.mul(scale.shift(1).fillna(1.0), axis=0)
    gross = (W * R.fillna(0)).sum(1)
    turn = (W - W.shift(1)).abs().sum(1).fillna(0)
    return gross - turn * COST


def main():
    os.makedirs(OUT, exist_ok=True)
    C, TV = load_closes()
    R = C.pct_change(fill_method=None)
    lr = np.log(C).diff()
    mkt = R.mean(1).fillna(0)
    idx = (1 + mkt).cumprod()
    ma = pd.Series(np.where(idx > idx.rolling(200).mean(), 1.0, 0.5), index=C.index)
    one = pd.Series(1.0, index=C.index)
    liq = TV.rolling(63, min_periods=40).median().rank(axis=1, pct=True) >= 0.2
    vol = lr.rolling(252, min_periods=200).std()
    rk = lambda x: x.where(liq).rank(axis=1, pct=True)
    m6, m12 = C.shift(21) / C.shift(126) - 1, C.shift(21) / C.shift(252) - 1
    m3 = C.shift(21) / C.shift(63) - 1
    momvol = rk(m6 / vol) + rk(m12 / vol)
    hi52 = rk(C / C.rolling(252, min_periods=200).max())
    resid = rk(lr.sub(np.log1p(mkt), axis=0).shift(21).rolling(231, min_periods=180).sum() / vol)
    pos = (R > 0).astype(float).where(R.notna()).shift(21).rolling(231, min_periods=180).mean()
    neg = (R < 0).astype(float).where(R.notna()).shift(21).rolling(231, min_periods=180).mean()
    ID = np.sign(m12) * (neg - pos)                 # information discreteness: low = continuous
    fip = rk(m12) + rk(-ID)
    V = {"mom_vol20_m": (momvol, 20, "m"), "mom_vol10_m": (momvol, 10, "m"),
         "mom_vol20_w": (momvol, 20, "w"), "hi52_20_m": (hi52, 20, "m"),
         "resid20_m": (resid, 20, "m"), "fip20_m": (fip.where(m12 > 0), 20, "m"),
         "mom_hi52_20_m": (momvol + hi52, 20, "m"), "mom3_vol20_m": (rk(m3 / vol), 20, "m")}
    start = C.index[260]
    sel_days = C.index[(C.index >= max(start, pd.Timestamp("2023-01-01"))) & (C.index <= "2025-12-31")]
    hold_days = C.index[C.index >= "2026-01-01"]
    rows = []
    for name, (sc, n, fq) in V.items():
        for filt, scale in [("", one), ("+ma200", ma)]:
            net = backtest(C, R, sc, n, fq, scale)
            a, b = metrics(net.reindex(sel_days), None, sel_days), metrics(net.reindex(hold_days), None, hold_days)
            yr = net[net.index >= "2023-01-01"].groupby(net[net.index >= "2023-01-01"].index.year).apply(lambda x: (1 + x).prod() - 1)
            rows.append(dict(variant=name + filt, sel_cagr=a["cagr"], sel_sharpe=a["sharpe"], sel_mdd=a["max_drawdown"],
                             y2023=yr.get(2023), y2024=yr.get(2024), y2025=yr.get(2025),
                             ytd2026=b["total_return"], sharpe2026=b["sharpe"], mdd2026=b["max_drawdown"]))
    bh_sel, bh_h = metrics(mkt.reindex(sel_days), None, sel_days), metrics(mkt.reindex(hold_days), None, hold_days)
    T = pd.DataFrame(rows).sort_values("sel_sharpe", ascending=False)
    best = T.iloc[0]
    T.to_csv(os.path.join(OUT, "variants.csv"), index=False)
    json.dump(dict(selected=best.to_dict(), buyhold_sel=bh_sel, buyhold_2026=bh_h),
              open(os.path.join(OUT, "summary.json"), "w"), indent=2, default=float)
    pd.set_option("display.width", 220)
    f = T.copy()
    for c in ["sel_cagr", "sel_mdd", "y2023", "y2024", "y2025", "ytd2026", "mdd2026"]:
        f[c] = (f[c] * 100).round(1)
    print(f.round(2).to_string(index=False))
    print(f"\nSELECTED on 2023-25 Sharpe: {best.variant}")
    print(f"buy&hold 2023-25: CAGR {bh_sel['cagr']:.1%} Sharpe {bh_sel['sharpe']:.2f} | 2026 YTD {bh_h['total_return']:.1%}")


if __name__ == "__main__":
    main()
