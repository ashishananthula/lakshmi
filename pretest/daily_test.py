"""
Lower-frequency RegimeGuard test: ONE decision per stock per day (NIFTY 50 universe).

Strategies (all intraday, flat by 15:20, costs charged on every leg):
  1. intraday_momentum : Gao-Han-Li-Zhou style. Sign of market's first 30-min return
                          (incl. gap) -> trade the equal-weight basket 15:00 -> 15:29.
  2. ts_ml             : LightGBM predicts each stock's 09:45 -> 15:20 return; trade only
                          if |prediction| > round-trip cost (cost-aware filter).
  3. cs_ml             : market-neutral cross-sectional ranking. Long top-5 / short bottom-5
                          by predicted relative return, 09:45 -> 15:20.
  4. cs_ml_regime      : + Jump-Model regime (halve gross exposure in high-vol regime).
  5. cs_ml_full        : + portfolio volatility targeting (trailing 20-day, causal).
Benchmark: equal-weight buy & hold (close to close).
"""
import os, sys, json, time, warnings
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import accuracy_score, precision_recall_fscore_support

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import JumpModel, metrics  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers"
DATA = ROOT + r"\nifty500_full\2021-10-29_to_2026-10-29\three_years\1"
UNIV = ROOT + r"\nifty50_full\2023-10-27_to_2026-10-27\nifty50_constituents.csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "daily")
COST = 0.0003          # per side
CAPITAL = 1_000_000
FOLDS = [("2023-01-01", "2024-01-01"), ("2024-01-01", "2025-01-01"),
         ("2025-01-01", "2026-01-01"), ("2026-01-01", "2026-11-01")]
TOPK = 5
LGB_REG = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=200,
               feature_fraction=0.8, bagging_fraction=0.7, bagging_freq=1, lambda_l2=5.0,
               verbose=-1, num_threads=0)
ROUNDS = 300


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def daily_from_minutes(sym):
    f = os.path.join(DATA, f"{sym}_1_2021-10-29_to_2026-10-29.csv.gz")
    if not os.path.exists(f):
        return None
    df = pd.read_csv(f, usecols=[1, 2, 3, 4, 5, 6])
    df.columns = ["ts", "open", "high", "low", "close", "volume"]
    df["ts"] = pd.to_datetime(df["ts"].str.slice(0, 19))
    df = df.drop_duplicates("ts").sort_values("ts")
    df["date"] = df["ts"].dt.normalize()
    tod = df["ts"].dt.hour.to_numpy() * 60 + df["ts"].dt.minute.to_numpy()
    df = df[(tod >= 555) & (tod <= 929)]
    tod = df["ts"].dt.hour.to_numpy() * 60 + df["ts"].dt.minute.to_numpy()
    df["lr"] = np.log(df["close"]).groupby(df["date"]).diff()
    g = df.groupby("date")
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "volume": g["volume"].sum()})
    w30 = df[(tod >= 555) & (tod < 585)].groupby("date")       # 09:15-09:44
    d["c30"] = w30["close"].last()
    d["v30"] = w30["volume"].sum()
    d["hi30"], d["lo30"] = w30["high"].max(), w30["low"].min()
    d["sd30"] = w30["lr"].std()
    d["entry"] = df[(tod >= 585) & (tod < 590)].groupby("date")["open"].first()      # 09:45 open
    d["exit"] = df[(tod >= 914) & (tod < 920)].groupby("date")["close"].last()     # ~15:19 close
    d["p1500"] = df[(tod >= 900) & (tod < 905)].groupby("date")["open"].first()    # 15:00 open
    d["c1430"] = df[(tod >= 870) & (tod < 900)].groupby("date")["close"].last()
    d["sym"] = sym
    return d


def build_features(D):
    """D: dict sym -> daily frame. Returns panel (date, sym) with past-only features."""
    rows = []
    for s, d in D.items():
        d = d.copy()
        pc = d["close"].shift(1)
        f = pd.DataFrame(index=d.index)
        f["gap"] = np.log(d["open"] / pc)
        f["r30"] = np.log(d["c30"] / d["open"])
        f["pre"] = np.log(d["entry"] / pc)                       # total move before entry
        f["rng30"] = (d["hi30"] - d["lo30"]) / d["open"]
        f["sd30"] = d["sd30"]
        f["vr30"] = np.log(d["v30"] / d["v30"].shift(1).rolling(20).mean())
        dr = np.log(d["close"] / pc)
        f["r1d"] = dr.shift(1)
        f["r5d"] = dr.shift(1).rolling(5).sum()
        f["r20d"] = dr.shift(1).rolling(20).sum()
        f["vol20"] = dr.shift(1).rolling(20).std()
        f["pos_prev"] = ((d["close"] - d["low"]) / (d["high"] - d["low"])).shift(1)
        f["last30_prev"] = np.log(d["close"] / d["c1430"]).shift(1)
        f["pre_z"] = f["pre"] / f["vol20"]
        f["dow"] = d.index.dayofweek
        # targets
        f["y"] = np.log(d["exit"] / d["entry"])                    # 09:45 -> 15:20
        f["y_last30"] = np.log(d["close"] / d["p1500"])            # 15:00 -> 15:29
        f["ret_cc"] = dr
        f["sym"] = s
        rows.append(f)
    P = pd.concat(rows).reset_index().rename(columns={"index": "date"})
    P = P.replace([np.inf, -np.inf], np.nan)
    # market + cross-sectional context
    for c in ["gap", "r30", "pre", "r1d", "r5d", "vol20"]:
        P["mkt_" + c] = P.groupby("date")[c].transform("mean")
    for c in ["gap", "r30", "pre", "r5d", "r20d", "vr30", "pre_z"]:
        P["rk_" + c] = P.groupby("date")[c].rank(pct=True)
    P["y_rel"] = P["y"] - P.groupby("date")["y"].transform("mean")
    return P


FEATS = ["gap", "r30", "pre", "rng30", "sd30", "vr30", "r1d", "r5d", "r20d", "vol20", "pos_prev",
         "last30_prev", "pre_z", "dow", "mkt_gap", "mkt_r30", "mkt_pre", "mkt_r1d", "mkt_r5d",
         "mkt_vol20", "rk_gap", "rk_r30", "rk_pre", "rk_r5d", "rk_r20d", "rk_vr30", "rk_pre_z", "regime"]


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    syms = pd.read_csv(UNIV, encoding="utf-8-sig")["symbol"].tolist()
    D = {}
    for s in syms:
        d = daily_from_minutes(s)
        if d is not None and len(d) > 500:
            D[s] = d
    log(f"universe: {len(D)} of {len(syms)} NIFTY 50 symbols loaded "
        f"(missing: {sorted(set(syms) - set(D))})")
    P = build_features(D)
    P = P[P["date"] >= "2021-12-15"].dropna(subset=["y"])

    # daily market series for regime
    mkt = P.groupby("date")["ret_cc"].mean().fillna(0.0)
    RX = np.column_stack([mkt.ewm(halflife=5).mean(),
                          np.log(np.sqrt((mkt ** 2).ewm(halflife=10).mean()) + 1e-6),
                          mkt.ewm(halflife=20).mean()])
    mdates = mkt.index

    res_daily = {k: [] for k in ["intraday_momentum", "ts_ml", "cs_ml", "cs_ml_regime"]}
    yt_all, yp_all, ic_all = [], [], []
    fold_info, train_time = [], 0.0
    sh_all = []

    for ts, te in FOLDS:
        ts_, te_ = pd.Timestamp(ts), pd.Timestamp(te)
        tr_end = ts_ - pd.Timedelta(days=3)
        mtr = mdates < tr_end
        mu, sd = RX[mtr].mean(0), RX[mtr].std(0)
        Z = (RX - mu) / sd
        jm = JumpModel(K=2, lam=15.0).fit(Z[mtr])
        st = jm.filter(Z)
        bad = int(np.argmax(jm.mu[:, 1]))
        # regime known at prior close -> shift by one day (no look-ahead)
        reg = pd.Series((st == bad).astype(int), index=mdates).shift(1).fillna(0)
        P["regime"] = P["date"].map(reg)

        tr = P[(P["date"] < tr_end)].dropna(subset=["y_rel"])
        tst = P[(P["date"] >= ts_) & (P["date"] < te_)].copy()
        t1 = time.time()
        m_rel = lgb.train(LGB_REG, lgb.Dataset(tr[FEATS], tr["y_rel"]), ROUNDS)
        m_abs = lgb.train(LGB_REG, lgb.Dataset(tr[FEATS], tr["y"]), ROUNDS)
        train_time += time.time() - t1
        tst["p_rel"] = m_rel.predict(tst[FEATS])
        tst["p_abs"] = m_abs.predict(tst[FEATS])
        tst = tst.dropna(subset=["y"])
        fold_info.append(dict(test=f"{ts}..{te}", train_rows=len(tr), test_rows=len(tst),
                              bad_regime_share_train=float(reg[mdates < tr_end].mean())))

        for dt, g in tst.groupby("date"):
            n = len(g)
            # 1. intraday momentum (equal-weight basket, last 30 min)
            sgn = np.sign(g["pre"].mean())
            r_im = sgn * g["y_last30"].mean() - 2 * COST if sgn != 0 else 0.0
            res_daily["intraday_momentum"].append((dt, r_im, 1))
            # 2. time-series ML with cost-aware filter
            sel = g[np.abs(g["p_abs"]) > 2 * COST]
            if len(sel):
                r_ts = (np.sign(sel["p_abs"]) * sel["y"] - 2 * COST).sum() / n
                res_daily["ts_ml"].append((dt, r_ts, len(sel)))
            # 3/4. cross-sectional long-short
            if n >= 2 * TOPK:
                o = g.sort_values("p_rel")
                lo, hi = o.head(TOPK), o.tail(TOPK)
                r_cs = 0.5 * (hi["y"].mean() - lo["y"].mean()) - 2 * COST
                res_daily["cs_ml"].append((dt, r_cs, 2 * TOPK))
                scale = 0.5 if g["regime"].iloc[0] == 1 else 1.0
                res_daily["cs_ml_regime"].append((dt, r_cs * scale, 2 * TOPK))
                sh_all.append((dt, hi["y"].mean() - lo["y"].mean()))
            # prediction metrics: direction of relative return
            yt_all.append(np.sign(g["y_rel"].to_numpy()))
            yp_all.append(np.sign(g["p_rel"].to_numpy()))
            if n > 5:
                ic_all.append(g[["p_rel", "y_rel"]].corr(method="spearman").iloc[0, 1])
        log(f"fold {ts} done  train={len(tr):,} test={len(tst):,}")

    days = pd.DatetimeIndex(sorted(P[(P["date"] >= FOLDS[0][0]) & (P["date"] < FOLDS[-1][1])]["date"].unique()))
    results, series = {}, {}
    for k, lst in res_daily.items():
        s = pd.Series({d: r for d, r, _ in lst})
        series[k] = s
        tr_df = pd.DataFrame(lst, columns=["date", "net", "n"])
        tr_df["gross"] = tr_df["net"] + 2 * COST
        results[k] = metrics(s, tr_df, days)
        results[k]["positions_per_day"] = float(tr_df["n"].mean())

    # 5. vol targeting on regime strategy (trailing 20d realised vol, causal)
    base = series["cs_ml_regime"].reindex(days).fillna(0)
    tv = 0.10 / np.sqrt(252)  # fixed 10% annual vol target (no look-ahead)
    trail = base.rolling(20, min_periods=10).std().shift(1)
    lev = (tv / trail).clip(0.5, 1.5).fillna(1.0)
    full = base * lev
    series["cs_ml_full"] = full
    results["cs_ml_full"] = metrics(full, None, days)

    closes = pd.concat({s: D[s]["close"] for s in D}, axis=1)
    bh = closes.pct_change().mean(axis=1).reindex(days).fillna(0)
    results["buy_and_hold"] = metrics(bh, None, days)
    series["buy_and_hold"] = bh

    # cost sensitivity for cs_ml_regime
    sens = {}
    gross = series["cs_ml_regime"].reindex(days).fillna(0)
    reg_scale = P.drop_duplicates("date").set_index("date")["regime"].reindex(days).map({1: 0.5, 0: 1.0}).fillna(1.0)
    for c in [0.0, 0.0002, 0.0003, 0.0005, 0.001]:
        adj = gross + (2 * COST - 2 * c) * reg_scale * (gross != 0)
        sens[f"{c * 1e4:.0f}bps_per_side"] = metrics(adj, None, days)

    yt, yp = np.concatenate(yt_all), np.concatenate(yp_all)
    mask = yt != 0
    p, r, f, _ = precision_recall_fscore_support(yt[mask], yp[mask], average="binary", pos_label=1, zero_division=0)
    pred = dict(direction_accuracy=float(accuracy_score(yt[mask], yp[mask])), precision=float(p),
                recall=float(r), f1=float(f), mean_rank_IC=float(np.nanmean(ic_all)),
                IC_t_stat=float(np.nanmean(ic_all) / np.nanstd(ic_all) * np.sqrt(np.sum(~np.isnan(ic_all)))))
    gs = pd.Series(dict(sh_all)).reindex(days).dropna()
    pred["cs_avg_gross_spread_bps_per_day"] = float(gs.mean() * 0.5 * 1e4)

    x = tst[FEATS].iloc[[0]].to_numpy(dtype=np.float64)
    for _ in range(50):
        m_rel.predict(x)
    lat = []
    for _ in range(2000):
        a = time.perf_counter_ns(); m_rel.predict(x); lat.append((time.perf_counter_ns() - a) / 1000)
    xb = tst[FEATS].to_numpy(dtype=np.float64)
    a = time.perf_counter(); m_rel.predict(xb); bt = time.perf_counter() - a
    latency = dict(single_us_median=float(np.median(lat)), single_us_p99=float(np.percentile(lat, 99)),
                   throughput_rows_per_sec=float(len(xb) / bt), training_sec_total=train_time)

    summary = dict(universe=list(D), strategies=results, cost_sensitivity_cs_ml_regime=sens,
                   prediction=pred, latency=latency, folds=fold_info, runtime_sec=time.time() - t0)
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2, default=float)
    pd.DataFrame(results).T.to_csv(os.path.join(OUT, "strategies.csv"))
    pd.DataFrame(sens).T.to_csv(os.path.join(OUT, "cost_sensitivity.csv"))
    pd.DataFrame({k: (1 + v.reindex(days).fillna(0)).cumprod() for k, v in series.items()}).to_csv(
        os.path.join(OUT, "equity_curves.csv"))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 6))
        for k in ["cs_ml_full", "cs_ml_regime", "cs_ml", "ts_ml", "intraday_momentum", "buy_and_hold"]:
            ax.plot(days, (1 + series[k].reindex(days).fillna(0)).cumprod(), label=k)
        ax.legend(); ax.grid(alpha=0.3); ax.set_title("Daily strategies, walk-forward OOS, after costs")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "equity.png"), dpi=120)
    except Exception as e:
        log("plot failed", e)
    pd.set_option("display.width", 220)
    print(pd.DataFrame(results).T.round(4).to_string())
    print(pd.DataFrame(sens).T.round(4).to_string())
    print(json.dumps(pred, indent=1), json.dumps(latency, indent=1))
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
