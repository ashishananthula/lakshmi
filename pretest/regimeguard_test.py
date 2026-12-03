"""
RegimeGuard pre-test: walk-forward backtest on NSE 1-minute data (read-only source).

Pipeline: 5-min bars -> features -> regime (Statistical Jump Model, HMM for comparison)
-> cost-aware triple-barrier labels -> LightGBM primary -> LightGBM meta-label
-> risk sizing (regime + volatility targeting) -> intraday backtest with costs.

Usage:  python regimeguard_test.py            (full run)
        python regimeguard_test.py --quick    (2 stocks, 1 fold, smoke test)
"""
import os, sys, json, time, warnings
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from hmmlearn.hmm import GaussianHMM

warnings.filterwarnings("ignore")

DATA = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers\nifty500_full\2021-10-29_to_2026-10-29\three_years\1"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
QUICK = "--quick" in sys.argv

SYMS = ["RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS",
        "SBIN", "AXISBANK", "KOTAKBANK", "LT", "BHARTIARTL"]
if QUICK:
    SYMS = SYMS[:2]

def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


BAR = _arg("--bar", "5min")
H = int(_arg("--h", "6"))  # max holding bars (6 x 5min = 30 minutes)
OUT = os.path.join(OUT, f"{BAR}_h{H}" + ("_quick" if QUICK else ""))
K_BAR = 1.0           # barrier width = K * sigma * sqrt(H)
MIN_W = 0.0015        # barrier floor 15 bps  (> round-trip cost, "cost-aware")
COST = 0.0003         # per side: STT+exch+stamp+GST (~2 bps) + slippage (~1 bp)
LAST_ENTRY_TOD = 345  # minutes after 09:15 -> no new signals after 15:00
CAPITAL = 1_000_000   # Rs 10 lakh
FOLDS = [("2023-01-01", "2024-01-01"), ("2024-01-01", "2025-01-01"),
         ("2025-01-01", "2026-01-01"), ("2026-01-01", "2026-11-01")]
if QUICK:
    FOLDS = FOLDS[-1:]
EMBARGO_DAYS = 3

LGB_MC = dict(objective="multiclass", num_class=3, learning_rate=0.05, num_leaves=63,
              min_data_in_leaf=300, feature_fraction=0.8, bagging_fraction=0.7,
              bagging_freq=1, lambda_l2=1.0, verbose=-1, num_threads=0)
LGB_BIN = dict(objective="binary", learning_rate=0.05, num_leaves=31, min_data_in_leaf=300,
               feature_fraction=0.8, bagging_fraction=0.7, bagging_freq=1,
               lambda_l2=1.0, verbose=-1, num_threads=0)
ROUNDS = 80 if QUICK else 250


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ----------------------------------------------------------------------------- data
def load(sym):
    f = os.path.join(DATA, f"{sym}_1_2021-10-29_to_2026-10-29.csv.gz")
    df = pd.read_csv(f, usecols=[1, 2, 3, 4, 5, 6])
    df.columns = ["ts", "open", "high", "low", "close", "volume"]
    df["ts"] = pd.to_datetime(df["ts"].str.slice(0, 19))
    df = df.drop_duplicates("ts").set_index("ts").sort_index()
    t = df.index.hour * 60 + df.index.minute
    df = df[(t >= 555) & (t <= 929)]
    b = df.resample(BAR).agg({"open": "first", "high": "max", "low": "min",
                              "close": "last", "volume": "sum"}).dropna(subset=["close"])
    b = b[(b.close > 0) & (b.high >= b.low)]
    return b


def features(b):
    c, o, h, l, v = b.close, b.open, b.high, b.low, b.volume
    day = pd.Series(b.index.normalize(), index=b.index)
    lr = np.log(c).diff()
    d = pd.DataFrame(index=b.index)
    d["r1"] = lr
    d["r2"] = lr.shift(1)
    d["r3"] = lr.shift(2)
    d["ret6"] = lr.rolling(6).sum()
    d["ret12"] = lr.rolling(12).sum()
    d["ret24"] = lr.rolling(24).sum()
    d["vol12"] = lr.rolling(12).std()
    d["vol48"] = lr.rolling(48).std()
    d["vol_ratio"] = d.vol12 / d.vol48
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / 14).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn)
    macd = c.ewm(span=12).mean() - c.ewm(span=26).mean()
    d["macd_h"] = (macd - macd.ewm(span=9).mean()) / c
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    d["bbz"] = (c - ma) / sd
    lv = np.log1p(v)
    d["volz"] = (lv - lv.rolling(48).mean()) / lv.rolling(48).std()
    d["rng"] = (h - l) / c
    d["tod"] = b.index.hour * 60 + b.index.minute - 555
    g = b.groupby(day.values)
    dopen = g["open"].transform("first")
    d["day_ret"] = np.log(c / dopen)
    prev_close = g["close"].last().shift(1)
    d["gap"] = np.log(dopen.values / day.map(prev_close).values)
    pv = (c * v).groupby(day.values).cumsum()
    cv = v.groupby(day.values).cumsum()
    d["vwap_dist"] = (c / (pv / cv.replace(0, np.nan))) - 1
    hi, lo = g["high"].cummax(), g["low"].cummin()
    d["day_pos"] = (c - lo) / (hi - lo).replace(0, np.nan)
    return d.replace([np.inf, -np.inf], np.nan)


def outcomes(b, sigma):
    """Triple-barrier outcomes, entry at NEXT bar open (no look-ahead).
    Conservative: if both barriers touched in same bar -> stop-loss assumed."""
    O, Hh, L, C = (b[k].to_numpy() for k in ["open", "high", "low", "close"])
    dayc = pd.factorize(b.index.normalize())[0]
    n = len(C)
    i = np.arange(n)
    nxt = np.minimum(i + 1, n - 1)
    ok = (i + 1 < n) & (dayc[nxt] == dayc)
    p0 = O[nxt]
    w = np.maximum(K_BAR * sigma * np.sqrt(H), MIN_W)
    up, dn = p0 * np.exp(w), p0 * np.exp(-w)
    BIG = 99
    fu = np.full(n, BIG); fd = np.full(n, BIG)
    lstop = np.full(n, np.nan); sstop = np.full(n, np.nan)
    last = np.zeros(n, dtype=int)
    for j in range(1, H + 1):
        idx = np.minimum(i + j, n - 1)
        v = (i + j < n) & (dayc[idx] == dayc)
        last = np.where(v, j, last)
        hu = v & (Hh[idx] >= up) & (fu == BIG)
        sstop = np.where(hu, np.maximum(O[idx], up), sstop)
        fu = np.where(hu, j, fu)
        hd = v & (L[idx] <= dn) & (fd == BIG)
        lstop = np.where(hd, np.minimum(O[idx], dn), lstop)
        fd = np.where(hd, j, fd)
    pend = C[np.minimum(i + np.maximum(last, 1), n - 1)]
    timeout = pend / p0 - 1
    # long
    l_tp = fu < fd
    l_sl = (fd <= fu) & (fd < BIG)
    lret = np.where(l_tp, np.exp(w) - 1, np.where(l_sl, lstop / p0 - 1, timeout))
    lexit = np.where(l_tp, fu, np.where(l_sl, fd, last))
    # short
    s_tp = fd < fu
    s_sl = (fu <= fd) & (fu < BIG)
    sret = np.where(s_tp, 1 - np.exp(-w), np.where(s_sl, 1 - sstop / p0, -timeout))
    sexit = np.where(s_tp, fd, np.where(s_sl, fu, last))
    label = np.where(fu < fd, 1, np.where(fd < fu, -1, 0))
    tod = b.index.hour * 60 + b.index.minute - 555
    valid = ok & (last >= 1) & (tod <= LAST_ENTRY_TOD) & np.isfinite(w)
    return dict(label=label, lret=lret, sret=sret, lexit=lexit, sexit=sexit, w=w, valid=valid)


# ----------------------------------------------------------------------------- regimes
class JumpModel:
    """Statistical Jump Model: argmin_s sum ||x_t - mu_{s_t}||^2 + lam * #switches."""

    def __init__(self, K=2, lam=30.0, iters=10, seed=0):
        self.K, self.lam, self.iters, self.seed = K, lam, iters, seed

    def _loss(self, X):
        return ((X[:, None, :] - self.mu[None]) ** 2).sum(2)

    def _viterbi(self, X):
        Lo = self._loss(X); T, K = Lo.shape
        V = Lo[0].copy(); B = np.zeros((T, K), dtype=np.int64)
        ar = np.arange(K)
        for t in range(1, T):
            m, am = V.min(), V.argmin()
            sw = (m + self.lam) < V
            B[t] = np.where(sw, am, ar)
            V = Lo[t] + np.where(sw, m + self.lam, V)
        s = np.empty(T, dtype=np.int64); s[-1] = V.argmin()
        for t in range(T - 1, 0, -1):
            s[t - 1] = B[t, s[t]]
        return s

    def fit(self, X):
        rng = np.random.default_rng(self.seed)
        # k-means++ style init
        mu = [X[rng.integers(len(X))]]
        for _ in range(1, self.K):
            d2 = np.min([((X - m) ** 2).sum(1) for m in mu], axis=0)
            mu.append(X[rng.choice(len(X), p=d2 / d2.sum())])
        self.mu = np.array(mu)
        for _ in range(self.iters):
            s = self._viterbi(X)
            for k in range(self.K):
                if (s == k).any():
                    self.mu[k] = X[s == k].mean(0)
        self.train_states = s
        return self

    def filter(self, X):
        """Causal (online) state: uses only data up to t."""
        Lo = self._loss(X); V = Lo[0].copy(); out = np.empty(len(X), dtype=np.int64)
        out[0] = V.argmin()
        for t in range(1, len(X)):
            V = Lo[t] + np.minimum(V, V.min() + self.lam)
            out[t] = V.argmin()
        return out


def hmm_filter(model, X):
    """Causal forward-filtered HMM state (no smoothing / look-ahead)."""
    logB = model._compute_log_likelihood(X)
    A = model.transmat_; out = np.empty(len(X), dtype=np.int64)
    a = np.log(model.startprob_ + 1e-12) + logB[0]
    a = np.exp(a - a.max()); a /= a.sum(); out[0] = a.argmax()
    for t in range(1, len(X)):
        b = np.exp(logB[t] - logB[t].max())
        a = (a @ A) * b; a /= a.sum(); out[t] = a.argmax()
    return out


def regime_feats(mkt_r):
    x1 = mkt_r.ewm(halflife=12).mean()
    x2 = np.log(np.sqrt((mkt_r ** 2).ewm(halflife=12).mean()) + 1e-6)
    x3 = mkt_r.ewm(halflife=48).mean()
    return pd.concat([x1, x2, x3], axis=1).bfill().to_numpy()


# ----------------------------------------------------------------------------- backtest
def simulate(df_sym, sig, size, cost):
    """One position per stock at a time. Returns list of trades."""
    lret, sret = df_sym["lret"].to_numpy(), df_sym["sret"].to_numpy()
    lexit, sexit = df_sym["lexit"].to_numpy(), df_sym["sexit"].to_numpy()
    dates = df_sym["date"].to_numpy()
    out, free = [], -1
    for i in np.flatnonzero(sig != 0):
        if i < free:
            continue
        if sig[i] > 0:
            g, e = lret[i], i + lexit[i]
        else:
            g, e = sret[i], i + sexit[i]
        out.append((dates[i], sig[i], g, g - 2 * cost, size[i]))
        free = e
    return out


def metrics(daily, trades, days):
    r = daily.reindex(days).fillna(0.0).to_numpy()
    eq = np.cumprod(1 + r)
    n = len(r)
    tot = eq[-1] - 1
    sd = r.std(ddof=1)
    peak = np.maximum.accumulate(eq)
    mdd = ((peak - eq) / peak).max()
    cagr = (1 + tot) ** (252 / n) - 1 if n else 0
    res = dict(days=n, total_return=tot, cagr=cagr, ann_vol=sd * np.sqrt(252),
               sharpe=(r.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0,
               max_drawdown=mdd, calmar=(cagr / mdd) if mdd > 0 else np.nan,
               net_profit_rs=tot * CAPITAL)
    if trades is not None and len(trades):
        net = trades["net"].to_numpy()
        pos, neg = net[net > 0].sum(), -net[net < 0].sum()
        res.update(trades=len(net), trades_per_day=len(net) / n, win_rate=(net > 0).mean(),
                   profit_factor=pos / neg if neg > 0 else np.nan,
                   avg_net_bps=net.mean() * 1e4, avg_gross_bps=trades["gross"].mean() * 1e4)
    return res


# ----------------------------------------------------------------------------- main
def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    bars, feats = {}, {}
    for s in SYMS:
        b = load(s)
        bars[s] = b
        feats[s] = features(b)
        log(f"loaded {s}: {len(b):,} bars {b.index[0].date()} -> {b.index[-1].date()}")

    # market proxy (equal-weight mean 5-min return)
    mkt = pd.concat({s: feats[s]["r1"] for s in SYMS}, axis=1)
    mkt_r = mkt.mean(axis=1).fillna(0.0)
    mkt_ret6 = mkt_r.rolling(6).sum()
    mkt_vol12 = mkt_r.rolling(12).std()
    RX = regime_feats(mkt_r)
    mkt_index = mkt_r.index

    rows = []
    for s in SYMS:
        b, d = bars[s], feats[s].copy()
        oc = outcomes(b, d["vol48"].to_numpy())
        for k, v in oc.items():
            d[k] = v
        d["mkt_r1"] = mkt_r.reindex(d.index).to_numpy()
        d["mkt_ret6"] = mkt_ret6.reindex(d.index).to_numpy()
        d["mkt_vol12"] = mkt_vol12.reindex(d.index).to_numpy()
        d["mpos"] = mkt_index.get_indexer(d.index)
        d["sym"] = s
        d["date"] = d.index.normalize()
        d["li"] = np.arange(len(d))
        rows.append(d)
    data = pd.concat(rows)
    data = data[data.index >= "2021-11-15"]
    FEATS = ["r1", "r2", "r3", "ret6", "ret12", "ret24", "vol12", "vol48", "vol_ratio", "rsi",
             "macd_h", "bbz", "volz", "rng", "tod", "day_ret", "gap", "vwap_dist", "day_pos",
             "mkt_r1", "mkt_ret6", "mkt_vol12", "regime", "regime_d"]
    log(f"dataset rows: {len(data):,}  valid entries: {int(data.valid.sum()):,}  "
        f"label dist: {data.loc[data.valid, 'label'].value_counts(normalize=True).round(3).to_dict()}")

    all_trades = {k: [] for k in ["primary", "meta", "meta_regimeJM", "meta_regimeHMM", "full"]}
    sens_trades = {c: [] for c in [0.0, 0.0002, 0.0003, 0.0005, 0.001]}
    cls_true, cls_pred = [], []
    fold_info = []
    test_days_all = []
    train_time = 0.0

    for (ts, te) in FOLDS:
        ts_, te_ = pd.Timestamp(ts), pd.Timestamp(te)
        train_end = ts_ - pd.Timedelta(days=EMBARGO_DAYS)
        tr = data[(data.index < train_end) & data.valid].copy()
        te_df = data[(data.index >= ts_) & (data.index < te_)].copy()
        if len(te_df) == 0:
            continue
        # ---- regimes, fitted on training market data only
        mtrain = mkt_index < train_end
        mu, sdv = RX[mtrain].mean(0), RX[mtrain].std(0)
        Z = (RX - mu) / sdv
        jm = JumpModel(K=2, lam=30.0).fit(Z[mtrain][::1])
        jm_state = jm.filter(Z)
        bad_jm = int(np.argmax(jm.mu[:, 1]))          # higher-volatility centroid
        jm_bad = (jm_state == bad_jm).astype(int)
        dist = ((Z[:, None, :] - jm.mu[None]) ** 2).sum(2)
        jm_d = dist[:, 1 - bad_jm] - dist[:, bad_jm]
        hmm = GaussianHMM(n_components=2, covariance_type="full", n_iter=50, random_state=0)
        hmm.fit(Z[mtrain])
        hmm_state = hmm_filter(hmm, Z)
        bad_hmm = int(np.argmax(hmm.means_[:, 1]))
        hmm_bad = (hmm_state == bad_hmm).astype(int)
        sw = np.mean(np.diff(jm_bad[mtrain]) != 0)
        log(f"fold {ts}: JM bad-regime share {jm_bad[mtrain].mean():.2f}, avg regime length "
            f"{(1 / sw if sw > 0 else np.inf):.0f} bars; HMM bad share {hmm_bad[mtrain].mean():.2f}")
        for df_ in (tr, te_df):
            df_["regime"] = jm_bad[df_["mpos"].to_numpy()]
            df_["regime_d"] = jm_d[df_["mpos"].to_numpy()]
            df_["regime_hmm"] = hmm_bad[df_["mpos"].to_numpy()]

        # ---- A/B split of training dates for meta-labelling
        tdates = np.sort(tr["date"].unique())
        cut = tdates[int(len(tdates) * 0.75)]
        A = tr[tr["date"] < cut - pd.Timedelta(days=EMBARGO_DAYS)]
        B = tr[tr["date"] >= cut]
        t1 = time.time()
        pA = lgb.train(LGB_MC, lgb.Dataset(A[FEATS], A["label"] + 1), ROUNDS)
        probB = pA.predict(B[FEATS])
        dirB = probB.argmax(1) - 1
        cand = dirB != 0
        Bc = B[cand].copy()
        gB = np.where(dirB[cand] > 0, Bc["lret"], Bc["sret"])
        Bc["p_dn"], Bc["p_0"], Bc["p_up"] = probB[cand, 0], probB[cand, 1], probB[cand, 2]
        Bc["dir"] = dirB[cand]
        MFEATS = FEATS + ["p_dn", "p_0", "p_up", "dir", "w"]
        meta = lgb.train(LGB_BIN, lgb.Dataset(Bc[MFEATS], (gB - 2 * COST > 0).astype(int)), ROUNDS)
        pFull = lgb.train(LGB_MC, lgb.Dataset(tr[FEATS], tr["label"] + 1), ROUNDS)
        train_time += time.time() - t1
        sig_target = float(tr["vol48"].median())

        # ---- test predictions
        tv = te_df[te_df.valid]
        prob = pFull.predict(tv[FEATS])
        pred = prob.argmax(1) - 1
        cls_true.append(tv["label"].to_numpy()); cls_pred.append(pred)
        X2 = tv[FEATS].copy()
        X2["p_dn"], X2["p_0"], X2["p_up"] = prob[:, 0], prob[:, 1], prob[:, 2]
        X2["dir"] = pred; X2["w"] = tv["w"].to_numpy()
        pmeta = meta.predict(X2[MFEATS])
        te_df["pred"] = 0; te_df.loc[te_df.valid, "pred"] = pred
        te_df["pmeta"] = 0.0; te_df.loc[te_df.valid, "pmeta"] = pmeta
        test_days_all.extend(sorted(te_df["date"].unique()))
        fold_info.append(dict(test=f"{ts}..{te}", train_rows=len(tr), test_rows=len(tv),
                              meta_train_rows=len(Bc), meta_base_rate=float((gB - 2 * COST > 0).mean())))

        for s in SYMS:
            ds = te_df[te_df.sym == s]
            if len(ds) == 0:
                continue
            pred_s, pm = ds["pred"].to_numpy(), ds["pmeta"].to_numpy()
            w = ds["w"].to_numpy()
            ones = np.ones(len(ds))
            thr = 0.5 + COST / w                     # p > 0.5 + c/(2w) * 2 sides
            meta_ok = (pm > thr) & (pred_s != 0)
            sig_meta = np.where(meta_ok, pred_s, 0)
            half_jm = np.where(ds["regime"].to_numpy() == 1, 0.5, 1.0)
            half_hmm = np.where(ds["regime_hmm"].to_numpy() == 1, 0.5, 1.0)
            vt = np.clip(sig_target / ds["vol48"].to_numpy(), 0.25, 1.5)
            vt = np.nan_to_num(vt, nan=1.0)
            all_trades["primary"] += [t + (s,) for t in simulate(ds, pred_s, ones, COST)]
            all_trades["meta"] += [t + (s,) for t in simulate(ds, sig_meta, ones, COST)]
            all_trades["meta_regimeJM"] += [t + (s,) for t in simulate(ds, sig_meta, half_jm, COST)]
            all_trades["meta_regimeHMM"] += [t + (s,) for t in simulate(ds, sig_meta, half_hmm, COST)]
            all_trades["full"] += [t + (s,) for t in simulate(ds, sig_meta, half_jm * vt, COST)]
            for c in sens_trades:
                thr_c = 0.5 + c / w
                sig_c = np.where((pm > thr_c) & (pred_s != 0), pred_s, 0)
                sens_trades[c] += [t + (s,) for t in simulate(ds, sig_c, half_jm * vt, c)]
        log(f"fold {ts} done: test rows {len(tv):,}")

    days = pd.DatetimeIndex(sorted(set(test_days_all)))
    N = len(SYMS)

    def to_df(tr):
        df = pd.DataFrame(tr, columns=["date", "dir", "gross", "net", "size", "sym"])
        df["pnl"] = df["net"] * df["size"] / N
        return df

    results = {}
    for k, tr in all_trades.items():
        df = to_df(tr)
        daily = df.groupby("date")["pnl"].sum()
        results[k] = metrics(daily, df, days)
        if k == "full":
            df.to_csv(os.path.join(OUT, "trades_full.csv"), index=False)
            eq_full = (1 + daily.reindex(days).fillna(0)).cumprod()
        if k == "primary":
            eq_prim = (1 + daily.reindex(days).fillna(0)).cumprod()

    # buy & hold equal-weight (close-to-close daily)
    closes = pd.concat({s: bars[s]["close"].groupby(bars[s].index.normalize()).last() for s in SYMS}, axis=1)
    bh = closes.pct_change().mean(axis=1).reindex(days).fillna(0)
    results["buy_and_hold"] = metrics(bh, None, days)
    eq_bh = (1 + bh).cumprod()

    sens = {}
    for c, tr in sens_trades.items():
        df = to_df(tr)
        sens[f"{c * 1e4:.0f}bps_per_side"] = metrics(df.groupby("date")["pnl"].sum(), df, days)

    # prediction metrics
    yt, yp = np.concatenate(cls_true), np.concatenate(cls_pred)
    p, r, f, _ = precision_recall_fscore_support(yt, yp, labels=[-1, 0, 1], zero_division=0)
    pm_, rm_, fm_, _ = precision_recall_fscore_support(yt, yp, average="macro", zero_division=0)
    pred_metrics = dict(accuracy=accuracy_score(yt, yp), macro_precision=pm_, macro_recall=rm_,
                        macro_f1=fm_, per_class={c: dict(precision=float(a), recall=float(b_), f1=float(c_))
                                                 for c, a, b_, c_ in zip(["sell", "hold", "buy"], p, r, f)},
                        test_label_dist={int(k): float(v) for k, v in
                                         pd.Series(yt).value_counts(normalize=True).items()})

    # latency
    x1 = tv[FEATS].iloc[[0]].to_numpy(dtype=np.float64)
    xm = X2[MFEATS].iloc[[0]].to_numpy(dtype=np.float64)
    for _ in range(50):
        pFull.predict(x1); meta.predict(xm)
    lat = []
    for _ in range(2000):
        a = time.perf_counter_ns(); pFull.predict(x1); meta.predict(xm)
        lat.append((time.perf_counter_ns() - a) / 1000)
    lat = np.array(lat)
    Xb = tv[FEATS].to_numpy(dtype=np.float64)[:100000]
    a = time.perf_counter(); pFull.predict(Xb); bt = time.perf_counter() - a
    latency = dict(single_signal_us_median=float(np.median(lat)), single_signal_us_p99=float(np.percentile(lat, 99)),
                   batch_throughput_rows_per_sec=float(len(Xb) / bt), total_training_sec=train_time)

    summary = dict(config=dict(symbols=SYMS, bar=BAR, horizon_bars=H, barrier_k=K_BAR, barrier_floor=MIN_W,
                               cost_per_side=COST, capital=CAPITAL, folds=FOLDS),
                   strategies=results, cost_sensitivity=sens, prediction=pred_metrics,
                   latency=latency, folds=fold_info, runtime_sec=time.time() - t0)
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2, default=float)
    pd.DataFrame(results).T.to_csv(os.path.join(OUT, "strategies.csv"))
    pd.DataFrame(sens).T.to_csv(os.path.join(OUT, "cost_sensitivity.csv"))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw=dict(height_ratios=[3, 1]))
        ax[0].plot(eq_full.index, eq_full.values, label="RegimeGuard (full)")
        ax[0].plot(eq_prim.index, eq_prim.values, label="Primary model only", alpha=0.7)
        ax[0].plot(eq_bh.index, eq_bh.values, label="Buy & hold (EW)", alpha=0.7)
        ax[0].set_ylabel("Equity (x)"); ax[0].legend(); ax[0].grid(alpha=0.3)
        dd = 1 - eq_full / eq_full.cummax()
        ax[1].fill_between(dd.index, -dd.values, 0, color="tab:red", alpha=0.4)
        ax[1].set_ylabel("Drawdown"); ax[1].grid(alpha=0.3)
        fig.suptitle("Walk-forward out-of-sample, after costs")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "equity.png"), dpi=120)
    except Exception as e:
        log("plot failed:", e)

    pd.set_option("display.width", 200)
    print(pd.DataFrame(results).T.round(4).to_string())
    print(pd.DataFrame(sens).T.round(4).to_string())
    print(json.dumps(pred_metrics, indent=1, default=float))
    print(json.dumps(latency, indent=1))
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
