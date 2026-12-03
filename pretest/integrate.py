"""
Integrated model: LightGBM core + DL (MLP, LSTM) + RL position sizing, on Model D's trade setup.
All design choices fixed BEFORE looking at results:
  1. Score   H = 0.50 * rank(LightGBM) + 0.25 * rank(MLP) + 0.25 * rank(LSTM)   (per-day percentile ranks)
  2. Picks   pool 30 by H -> keep stocks gapping up at 09:15 -> short top 8, equal weight
  3. Sizing  DQN agent picks exposure {0.25, 0.5, 0.75, 1.0} x capital each morning (never > 1x).
             Reward = log(1 + exposure * return)  (growth-optimal / Kelly).
             Walk-forward: agent for year Y trained only on years < Y (2023 has no history -> 1x).
State (known at 09:15): market gap mean/dispersion, avg volatility, Jump-Model regime,
yesterday / 5-day / 20-day-vol of the strategy's own returns.
Inputs: results/zoo/scores.parquet (walk-forward model scores from models_zoo.py).
"""
import os, sys, json, time
import numpy as np, pandas as pd, torch, torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from regimeguard_test import JumpModel  # noqa: E402

Z = os.path.join(HERE, "results", "zoo")
OUT = os.path.join(HERE, "results", "integrated"); os.makedirs(OUT, exist_ok=True)
MOD = os.path.join(HERE, "models")
torch.manual_seed(0); np.random.seed(0)
POOL, N = 30, 8
ACT = np.array([0.25, 0.5, 0.75, 1.0])
WEIGHTS = {"LightGBM": 0.50, "MLP": 0.25, "LSTM": 0.25}

S = pd.read_parquet(os.path.join(Z, "scores.parquet"))
S = S[S.date >= 20230101].reset_index(drop=True)
rk = S.groupby("date")[list(WEIGHTS)].rank(pct=True)
S["Hybrid"] = sum(w * rk[m] for m, w in WEIGHTS.items())
S["y"] = (S.r_v2 > 0).astype(int)
days = np.sort(S.date.unique()); didx = pd.to_datetime(days.astype(str))


def portfolio(col):
    D = S[np.isfinite(S[col])]
    D = D[D.groupby("date")[col].rank(ascending=False, method="first") <= POOL]
    D = D[D.gap > 0]
    P = D[D.groupby("date")[col].rank(ascending=False, method="first") <= N]
    r = (P.r_v2.groupby(P.date).sum() / N).reindex(days).fillna(0.0)
    return pd.Series(r.to_numpy(), index=didx), P


def perf(r, P=None, expo=None):
    r = np.asarray(r); e = np.cumprod(1 + r); pk = np.maximum.accumulate(np.r_[1, e])[1:]
    d = dict(return_pct=100 * (e[-1] - 1), cagr_pct=100 * (e[-1] ** (252 / len(r)) - 1),
             vol_pct=100 * r.std(ddof=1) * np.sqrt(252), sharpe=r.mean() / r.std(ddof=1) * np.sqrt(252),
             sortino=r.mean() / r[r < 0].std(ddof=1) * np.sqrt(252), max_dd_pct=100 * ((pk - e) / pk).max(),
             win_days_pct=100 * (r[r != 0] > 0).mean(), worst_day_pct=100 * r.min(), end_of_10k=10000 * e[-1])
    if P is not None:
        x = P.r_v2.to_numpy()
        d.update(trades=len(x), pick_win_pct=100 * (x > 0).mean(), avg_trade_pct=100 * x.mean(),
                 profit_factor=x[x > 0].sum() / -x[x < 0].sum())
    if expo is not None:
        d["avg_exposure"] = float(np.mean(expo))
    return d


base, P_h = portfolio("Hybrid")
lgb_r, P_l = portfolio("LightGBM")
mlp_r, P_m = portfolio("MLP")
lstm_r, P_s = portfolio("LSTM")

# ---------------------------------------------------------------- RL state
mk = S.groupby("date").agg(m_gap=("gap", "mean"), m_disp=("gap", "std"), m_sig=("sigma", "mean"),
                           m_ret=("yday", "mean")).reindex(days)
mk.index = didx
mret = mk.m_ret.fillna(0)
RX = np.column_stack([mret.ewm(halflife=5).mean(), np.log(np.sqrt((mret ** 2).ewm(halflife=10).mean()) + 1e-6),
                      mret.ewm(halflife=20).mean()])
ST = pd.DataFrame({"m_gap": mk.m_gap, "m_disp": mk.m_disp, "m_sig": mk.m_sig,
                   "r1": base.shift(1), "r5": base.shift(1).rolling(5).sum(),
                   "v20": base.shift(1).rolling(20).std()}, index=didx).fillna(0.0)


def train_dqn(Sn, rb, idx_tr, epochs=60, gamma=0.9):
    q = nn.Sequential(nn.Linear(Sn.shape[1], 32), nn.ReLU(), nn.Linear(32, len(ACT)))
    qt = nn.Sequential(nn.Linear(Sn.shape[1], 32), nn.ReLU(), nn.Linear(32, len(ACT))); qt.load_state_dict(q.state_dict())
    opt = torch.optim.Adam(q.parameters(), lr=1e-3)
    idx_tr = idx_tr[idx_tr + 1 < len(Sn)]
    for ep in range(epochs):
        eps = max(0.05, 1.0 - ep / 40)
        for i in np.random.permutation(idx_tr):
            s = torch.tensor(Sn[i])
            a = np.random.randint(len(ACT)) if np.random.rand() < eps else int(q(s).argmax())
            rew = 100 * np.log1p(ACT[a] * rb[i])                       # Kelly / log-growth reward
            with torch.no_grad():
                target = rew + gamma * qt(torch.tensor(Sn[i + 1])).max()
            loss = (q(s)[a] - target) ** 2
            opt.zero_grad(); loss.backward(); opt.step()
        qt.load_state_dict(q.state_dict())
    return q


expo = np.ones(len(days)); regime_all = np.zeros(len(days))
rb = base.to_numpy()
t0 = time.time()
for Y in (2024, 2025, 2026):
    tr = np.asarray(didx.year < Y); te = np.asarray(didx.year == Y)
    mu, sd = RX[tr].mean(0), RX[tr].std(0) + 1e-9
    Zr = (RX - mu) / sd
    jm = JumpModel(K=2, lam=15.0).fit(Zr[tr]); st = jm.filter(Zr)
    reg = (st == int(np.argmax(jm.mu[:, 1]))).astype(float)
    regime_all[te] = reg[te]
    F = ST.assign(regime=reg)
    smu, ssd = F[tr].mean(), F[tr].std() + 1e-9
    Sn = ((F - smu) / ssd).clip(-5, 5).to_numpy(np.float32)
    q = train_dqn(Sn, rb, np.flatnonzero(tr))
    with torch.no_grad():
        expo[te] = ACT[q(torch.tensor(Sn[te])).argmax(1).numpy()]
    if Y == 2026:
        torch.save(dict(state=q.state_dict(), mu=smu.to_dict(), sd=ssd.to_dict(), actions=ACT.tolist()),
                   os.path.join(MOD, "dqn_kelly_sizer.pt"))
        with torch.no_grad():
            x1 = torch.tensor(Sn[:1]); [q(x1) for _ in range(20)]
            tl = []
            for _ in range(500):
                a = time.perf_counter_ns(); q(x1); tl.append((time.perf_counter_ns() - a) / 1000)
        rl_lat = float(np.median(tl))
    print(f"RL year {Y}: trained on {tr.sum()} days, avg exposure {expo[te].mean():.2f}, bad-regime share {reg[te].mean():.2f}", flush=True)
rl_sec = time.time() - t0
integ = pd.Series(expo * rb, index=didx)

# ---------------------------------------------------------------- results
variants = {"LightGBM alone (1x)": (lgb_r, P_l, None), "MLP alone (1x)": (mlp_r, P_m, None),
            "LSTM alone (1x)": (lstm_r, P_s, None), "LightGBM + DL hybrid (1x)": (base, P_h, None),
            "INTEGRATED: LightGBM + DL + RL": (integ, P_h, expo)}
rows, yrows = [], []
for k, (r, P, ex) in variants.items():
    rows.append(dict(model=k, **perf(r, P, ex)))
    for y in (2023, 2024, 2025, 2026):
        m = np.asarray(r.index.year == y)
        Py = P[P.date // 10000 == y]
        yrows.append(dict(model=k, year=y, **perf(r[m], Py, None if ex is None else ex[m])))
ref = os.path.join(HERE, "results", "model_d_1x", "daily_1x.csv")
if os.path.exists(ref):
    d = pd.read_csv(ref, index_col=0, parse_dates=True)["ret"].reindex(didx).fillna(0)
    rows.append(dict(model="Model D v6 full rules (reference)", **perf(d)))
    for y in (2023, 2024, 2025, 2026):
        yrows.append(dict(model="Model D v6 full rules (reference)", year=y, **perf(d[d.index.year == y])))

# stress test on the integrated model: extra slippage per side
stress = []
for bps in (0, 5, 10, 20):
    rr = expo * np.where(rb != 0, rb - 2 * bps / 1e4 * (P_h.groupby("date").size().reindex(days).fillna(0).to_numpy() / N), 0)
    stress.append(dict(extra_bps_per_side=bps, **perf(rr)))

# prediction metrics of the hybrid score
from sklearn.metrics import roc_auc_score, accuracy_score, f1_score, precision_score, recall_score  # noqa: E402
ok = np.isfinite(S.Hybrid)
pred = (S.Hybrid[ok] > 0.5).astype(int)
cls = dict(accuracy=accuracy_score(S.y[ok], pred), precision=precision_score(S.y[ok], pred),
           recall=recall_score(S.y[ok], pred), f1=f1_score(S.y[ok], pred), roc_auc=roc_auc_score(S.y[ok], S.Hybrid[ok]))
lat = json.load(open(os.path.join(Z, "latency.json")))
pipeline_us = lat["LightGBM"][0] + lat["MLP"][0] + lat["LSTM"][0] + rl_lat

L, Yr, Ss = pd.DataFrame(rows), pd.DataFrame(yrows), pd.DataFrame(stress)
L.to_csv(os.path.join(OUT, "summary.csv"), index=False); Yr.to_csv(os.path.join(OUT, "yearly.csv"), index=False)
Ss.to_csv(os.path.join(OUT, "stress.csv"), index=False)
pd.DataFrame({"hybrid_1x": base, "integrated": integ, "lightgbm": lgb_r, "exposure": expo, "regime": regime_all},
             index=didx).to_csv(os.path.join(OUT, "daily.csv"))
json.dump(dict(weights=WEIGHTS, actions=ACT.tolist(), prediction=cls, rl_train_sec=rl_sec, rl_latency_us=rl_lat,
               pipeline_latency_us=pipeline_us, component_latency_us={k: lat[k][0] for k in ("LightGBM", "MLP", "LSTM")}),
          open(os.path.join(OUT, "meta.json"), "w"), indent=1, default=float)
pd.set_option("display.width", 260, "display.max_columns", 30, "display.float_format", lambda x: f"{x:,.2f}")
print(L.to_string(index=False))
print(Yr.pivot(index="model", columns="year", values="return_pct").to_string())
print(Yr[Yr.model.str.startswith("INTEGRATED")].drop(columns="model").to_string(index=False))
print(Ss[["extra_bps_per_side", "cagr_pct", "sharpe", "max_dd_pct", "end_of_10k"]].to_string(index=False))
print(json.dumps(cls, indent=1, default=float))
print(f"pipeline latency per stock: {pipeline_us:.0f} us (LightGBM+MLP+LSTM+DQN); RL train {rl_sec:.0f}s")
