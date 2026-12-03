"""
ML-ranked monthly stock selection on NIFTY 500 (read-only kotakn daily data).

Factors (all from research papers, computed at the month-end close, past data only):
  mom12_1, mom6_1, mom3_1   Jegadeesh & Titman (1993) momentum (skip last month)
  rev1m                     Jegadeesh (1990) short-term reversal
  hi52                      George & Hwang (2004) 52-week-high proximity
  vol1y, vol3m              Ang et al. (2006) idiosyncratic/low-volatility anomaly
  maxret1m                  Bali, Cakici & Whitelaw (2011) lottery / MAX effect
  beta1y                    Frazzini & Pedersen (2014) betting against beta
  liq                       Amihud (2002) illiquidity, traded-value rank
  rs_mkt                    residual momentum vs market (Blitz, Huij & Martens 2011)
Model: LightGBM regressor on next-month cross-sectional return rank (Gu, Kelly & Xiu 2020),
walk-forward: retrain every month on all previous months (12-month minimum), 1-month embargo.
Portfolio: top 20 equal weight, 12 bps/side. Also: ensemble = average rank(ML, momentum score).
"""
import os, sys, json, time, warnings
import numpy as np
import pandas as pd
import lightgbm as lgb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import metrics  # noqa: E402
from momentum_test import load_closes  # noqa: E402

warnings.filterwarnings("ignore")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "ml_momentum_split2026" if "--split" in sys.argv else "ml_momentum")
COST = 0.0012
TOPN = 20
PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=100,
              feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0,
              verbose=-1, num_threads=0)


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    C, TV = load_closes()
    R = C.pct_change(fill_method=None)
    mkt = R.mean(1)
    lr = np.log(C).diff()
    dates = C.index
    per = dates.to_period("M")
    month_end = dates[np.r_[per[1:] != per[:-1], True]]

    F = {}
    F["mom12_1"] = C.shift(21) / C.shift(252) - 1
    F["mom6_1"] = C.shift(21) / C.shift(126) - 1
    F["mom3_1"] = C.shift(21) / C.shift(63) - 1
    F["rev1m"] = C / C.shift(21) - 1
    F["hi52"] = C / C.rolling(252, min_periods=200).max()
    F["vol1y"] = lr.rolling(252, min_periods=200).std()
    F["vol3m"] = lr.rolling(63, min_periods=50).std()
    F["maxret1m"] = R.rolling(21).max()
    cov = R.rolling(252, min_periods=200).cov(mkt) if False else None
    mv = mkt.rolling(252, min_periods=200).var()
    F["beta1y"] = R.rolling(252, min_periods=200).corr(mkt).mul(R.rolling(252, min_periods=200).std(), axis=0).div(np.sqrt(mv), axis=0)
    F["liq"] = TV.rolling(63, min_periods=40).median()
    F["rs_mkt"] = (lr.sub(np.log1p(mkt), axis=0)).shift(21).rolling(231, min_periods=180).sum() / F["vol1y"]
    vol_adj = (F["mom6_1"] / (F["vol1y"] * np.sqrt(252))).rank(axis=1, pct=True) + \
              (F["mom12_1"] / (F["vol1y"] * np.sqrt(252))).rank(axis=1, pct=True)
    F["mom_score"] = vol_adj

    rows = []
    fwd = C.shift(-21) / C - 1          # next ~month return (label only)
    for d in month_end:
        x = pd.DataFrame({k: v.loc[d] for k, v in F.items()})
        x["fwd"] = fwd.loc[d]
        x["date"] = d
        rows.append(x)
    P = pd.concat(rows).reset_index().rename(columns={"index": "sym"})
    P = P.dropna(subset=["mom12_1", "vol1y", "hi52", "beta1y", "liq"])
    P = P[P.groupby("date")["liq"].rank(pct=True) >= 0.2]      # drop least liquid 20%
    feats = [c for c in F if c != "mom_score"]
    for c in feats:                                            # cross-sectional ranks (robust)
        P[c] = P.groupby("date")[c].rank(pct=True)
    P["y"] = P.groupby("date")["fwd"].rank(pct=True)
    mdates = sorted(P["date"].unique())
    print(f"{len(mdates)} month-ends with features, {P.sym.nunique()} stocks, rows {len(P):,}")

    picks = {"ml": {}, "momentum": {}, "ensemble": {}}
    ics, imp = [], np.zeros(len(feats))
    SPLIT = "--split" in sys.argv          # train 2024-2025 once, test 2026 only
    m_fixed = None
    for i, d in enumerate(mdates):
        if SPLIT:
            if d < pd.Timestamp("2025-12-01"):
                continue
            if m_fixed is None:
                tr = P[(P["date"] >= "2024-01-01") & (P["date"] <= mdates[i - 1])].dropna(subset=["y"])
                tr = tr[tr["date"] < "2025-12-01"]   # last label (Nov month-end) ends ~31 Dec 2025
                print(f"train {tr.date.min().date()} -> {tr.date.max().date()}, {tr.date.nunique()} months, {len(tr):,} rows")
                m_fixed = lgb.train(PARAMS, lgb.Dataset(tr[feats], tr["y"]), 300)
            m = m_fixed
            te = P[P["date"] == d].copy()
        else:
            if i < 13:
                continue
            tr = P[P["date"] <= mdates[i - 2]].dropna(subset=["y"])   # label of month i-1 not yet known
            te = P[P["date"] == d].copy()
            m = lgb.train(PARAMS, lgb.Dataset(tr[feats], tr["y"]), 300)
        imp += m.feature_importance("gain")
        te["p"] = m.predict(te[feats])
        te["ens"] = te["p"].rank(pct=True) + te["mom_score"].rank(pct=True)
        picks["ml"][d] = te.nlargest(TOPN, "p")["sym"].tolist()
        picks["momentum"][d] = te.nlargest(TOPN, "mom_score")["sym"].tolist()
        picks["ensemble"][d] = te.nlargest(TOPN, "ens")["sym"].tolist()
        if te["fwd"].notna().sum() > 20:
            ics.append(te[["p", "fwd"]].corr("spearman").iloc[0, 1])

    test_start = sorted(picks["ml"])[0]
    days = dates[dates > test_start]
    res, curves, yearly = {}, {}, {}
    for k, pk in picks.items():
        W = pd.DataFrame(0.0, index=dates, columns=C.columns)
        for d, syms in pk.items():
            i = dates.get_loc(d)
            W.iloc[i:, :] = 0.0
            W.iloc[i:, W.columns.get_indexer(syms)] = 1.0 / TOPN
        Wl = W.shift(1).fillna(0.0)
        gross = (Wl * R.fillna(0)).sum(1)
        turn = (Wl - Wl.shift(1)).abs().sum(1).fillna(0)
        net = (gross - turn * COST).reindex(days)
        res[k] = metrics(net, None, days)
        curves[k] = (1 + net).cumprod()
        yearly[k] = net.groupby(net.index.year).apply(lambda x: (1 + x).prod() - 1)
    bh = mkt.reindex(days).fillna(0)
    res["nifty500_ew_buyhold"] = metrics(bh, None, days)
    curves["nifty500_ew_buyhold"] = (1 + bh).cumprod()
    yearly["nifty500_ew_buyhold"] = bh.groupby(bh.index.year).apply(lambda x: (1 + x).prod() - 1)

    Y = pd.DataFrame(yearly)
    fi = pd.Series(imp / imp.sum(), index=feats).sort_values(ascending=False)
    out = dict(strategies=res, yearly=Y.to_dict(), mean_rank_IC=float(np.mean(ics)),
               IC_t=float(np.mean(ics) / np.std(ics) * np.sqrt(len(ics))),
               feature_importance=fi.to_dict(), test_start=str(test_start.date()),
               latest_ml_picks=picks["ml"][max(picks["ml"])])
    json.dump(out, open(os.path.join(OUT, "summary.json"), "w"), indent=2, default=float)
    pd.DataFrame(curves).to_csv(os.path.join(OUT, "equity_curves.csv"))
    pd.set_option("display.width", 200)
    print(pd.DataFrame(res).T.round(4).to_string())
    print((Y * 100).round(1).to_string())
    print("mean rank IC", round(out["mean_rank_IC"], 4), "t", round(out["IC_t"], 2))
    print("feature importance:\n", fi.round(3).to_string())
    print(f"test from {test_start.date()}, done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
