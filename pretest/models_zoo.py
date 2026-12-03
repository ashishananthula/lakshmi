"""
AstraQuant X 2026 - PS16 model zoo on top of Model D (gap-up short strategy, NSE, no leverage).

Every model sees the SAME 62 pre-open features and the SAME portfolio rule, so they are
directly comparable:   score -> pool of 30 -> keep stocks gapping up at 09:15 -> short top 8,
equal weight, 1x capital, exit 14:48:30 with 2-sigma/1-sigma stop (r_v2 = net short return).

Models
  Statistical : Statistical Jump Model regime (market state), used by the RL agent
  ML          : Logistic Regression, Random Forest, XGBoost, LightGBM, Model D's own HistGB tree
  DL          : MLP (PyTorch), LSTM over each stock's last 5 days + static features
  Ensemble    : average per-day rank of all ML/DL scores (stacking by rank)
  RL          : DQN exposure agent (0 / 0.5 / 1x) on top of the ensemble portfolio

Validation: yearly walk-forward. Test year Y is predicted by models trained only on data
before 1 Jan Y (2022 -> test 2023, 2022-23 -> test 2024, ...). RL trained 2023-24, tested 2025-26.
Data: kotakn caches, read-only. Outputs: pretest/results/zoo, pretest/models.
"""
import os, sys, json, time, warnings
sys.dont_write_bytecode = True
warnings.filterwarnings("ignore")
K = r"C:\Users\sreeu\OneDrive\Desktop\kotakn"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "zoo")
MOD = os.path.join(HERE, "models")
os.makedirs(OUT, exist_ok=True); os.makedirs(MOD, exist_ok=True)
sys.path.insert(0, K); sys.path.insert(0, HERE)
os.chdir(OUT)

import numpy as np, pandas as pd  # noqa: E402
import joblib, lightgbm as lgb, xgboost as xgb, torch, torch.nn as nn  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score  # noqa: E402
import improve_model_d4 as m4, improve_model_d13 as r13  # noqa: E402
from d10_build import CACHE  # noqa: E402
from regimeguard_test import JumpModel  # noqa: E402

torch.set_num_threads(os.cpu_count() or 8)
torch.manual_seed(0); np.random.seed(0)
QUICK = "--quick" in sys.argv
POOL, N, SEQ = 30, 8, 5
TEST_YEARS = [2026] if QUICK else [2023, 2024, 2025, 2026]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------ data
T, U, extra = r13.load()
W = pd.read_parquet(os.path.join(CACHE, "round13_wf.parquet"))
T = T.merge(W[W.src == "T"][["sym", "date", "s_lq"]], on=["sym", "date"], how="left")
PF = list(m4.FEATS)
FEATS = PF + list(extra)
T = T.sort_values(["sym", "date"]).reset_index(drop=True)
for c in FEATS:
    T[c] = T[c].astype(np.float64).replace([np.inf, -np.inf], np.nan).clip(-1e6, 1e6).astype(np.float32)
g = T.groupby("sym")
seq = np.stack([g[PF].shift(k).to_numpy(np.float32) for k in range(SEQ - 1, -1, -1)], axis=1)  # oldest -> today
uni = (T.ytv_rank <= 200) & (T.date >= 20220101) & np.isfinite(T.r_v2)
X = T[uni].reset_index(drop=True)
SQ = seq[uni.to_numpy()]
del seq
X["y"] = (X.r_v2 > 0).astype(int)
X["year"] = X.date // 10000
if QUICK:
    keep = X.year >= 2024
    X, SQ = X[keep].reset_index(drop=True), SQ[keep.to_numpy()]
log(f"universe rows {len(X):,}, days {X.date.nunique()}, features {len(FEATS)} (+ LSTM seq {SEQ}x{len(PF)}), "
    f"label base rate {X.y.mean():.3f}")


# ------------------------------------------------------------------ deep models
class MLP(nn.Module):
    def __init__(s, d):
        super().__init__()
        s.f = nn.Sequential(nn.Linear(d, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1))

    def forward(s, x):
        return s.f(x).squeeze(-1)


class LSTMNet(nn.Module):
    def __init__(s, d_seq, d_static):
        super().__init__()
        s.lstm = nn.LSTM(d_seq, 32, batch_first=True)
        s.head = nn.Sequential(nn.Linear(32 + d_static, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1))

    def forward(s, xs, xt):
        _, (h, _) = s.lstm(xs)
        return s.head(torch.cat([h[-1], xt], 1)).squeeze(-1)


def fit_torch(model, inputs, y, epochs, bs=2048, lr=1e-3):
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
    loss_f = nn.HuberLoss(delta=1.0)
    n = len(y)
    yt = torch.tensor(y * 100, dtype=torch.float32)          # returns in % for stable scale
    ts = [torch.tensor(a) for a in inputs]
    model.train()
    for _ in range(epochs):
        perm = torch.randperm(n)
        for i in range(0, n, bs):
            idx = perm[i:i + bs]
            opt.zero_grad()
            loss = loss_f(model(*[t[idx] for t in ts]), yt[idx])
            loss.backward(); opt.step()
    model.eval()
    return model


def predict_torch(model, inputs, bs=20000):
    out = []
    with torch.no_grad():
        for i in range(0, len(inputs[0]), bs):
            out.append(model(*[torch.tensor(a[i:i + bs]) for a in inputs]).numpy())
    return np.concatenate(out)


# ------------------------------------------------------------------ helpers
def prep_dense(tr, te, cols):
    imp = SimpleImputer(strategy="median").fit(tr[cols])
    sc = StandardScaler().fit(imp.transform(tr[cols]))
    f = lambda d: np.nan_to_num(np.clip(sc.transform(imp.transform(d[cols])), -6, 6)).astype(np.float32)
    return f(tr), f(te), (imp, sc)


def prep_seq(a_tr, a_te):
    mu = np.nanmean(a_tr.reshape(-1, a_tr.shape[-1]), 0); sd = np.nanstd(a_tr.reshape(-1, a_tr.shape[-1]), 0) + 1e-9
    f = lambda a: np.nan_to_num(np.clip((a - mu) / sd, -6, 6)).astype(np.float32)
    return f(a_tr), f(a_te), (mu, sd)


def latency(fn, x1, xb, reps=200):
    for _ in range(10):
        fn(x1)
    t = []
    for _ in range(reps):
        a = time.perf_counter_ns(); fn(x1); t.append((time.perf_counter_ns() - a) / 1000)
    a = time.perf_counter(); fn(xb); bt = time.perf_counter() - a
    return float(np.median(t)), float(np.percentile(t, 99)), float(len(xb[0] if isinstance(xb, tuple) else xb) / bt)


MODELS = ["LogReg", "RandomForest", "XGBoost", "LightGBM", "ModelD_HGB", "MLP", "LSTM", "Ensemble"]
scores = {m: np.full(len(X), np.nan) for m in MODELS}
train_time = {m: 0.0 for m in MODELS}
lat_rows = {}

for Y in TEST_YEARS:
    tr_m = (X.year < Y).to_numpy(); te_m = (X.year == Y).to_numpy()
    tr, te = X[tr_m], X[te_m]
    log(f"--- fold test {Y}: train {tr.date.min()}..{tr.date.max()} ({len(tr):,} rows), test {len(te):,} rows")
    Xtr, Xte, (imp, sc) = prep_dense(tr, te, FEATS)
    Str, Ste, seq_norm = prep_seq(SQ[tr_m], SQ[te_m])
    xs_tr, xs_te = Xtr[:, len(PF):], Xte[:, len(PF):]           # static (non-price) part for LSTM head
    last = Y == TEST_YEARS[-1]

    t0 = time.time()
    lr_m = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.05, max_iter=500))
    lr_m.fit(tr[FEATS], tr.y); train_time["LogReg"] += time.time() - t0
    scores["LogReg"][te_m] = lr_m.predict_proba(te[FEATS])[:, 1]

    t0 = time.time()
    rf = RandomForestClassifier(n_estimators=200, max_depth=10, min_samples_leaf=200, max_samples=0.25,
                                max_features=0.3, n_jobs=-1, random_state=0)
    rf.fit(Xtr, tr.y); train_time["RandomForest"] += time.time() - t0
    scores["RandomForest"][te_m] = rf.predict_proba(Xte)[:, 1]

    t0 = time.time()
    xg = xgb.XGBClassifier(n_estimators=400, max_depth=5, learning_rate=0.04, subsample=0.8, colsample_bytree=0.8,
                           min_child_weight=50, tree_method="hist", n_jobs=-1, random_state=0)
    xg.fit(tr[FEATS], tr.y); train_time["XGBoost"] += time.time() - t0
    scores["XGBoost"][te_m] = xg.predict_proba(te[FEATS])[:, 1]

    t0 = time.time()
    lg = lgb.train(dict(objective="regression", learning_rate=0.03, num_leaves=31, min_data_in_leaf=500,
                        feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1),
                   lgb.Dataset(tr[FEATS], tr.r_v2), 400)
    train_time["LightGBM"] += time.time() - t0
    scores["LightGBM"][te_m] = lg.predict(te[FEATS])

    scores["ModelD_HGB"][te_m] = te.s_lq.to_numpy()           # Model D's own quarterly walk-forward tree

    t0 = time.time()
    mlp = fit_torch(MLP(Xtr.shape[1]), [Xtr], tr.r_v2.to_numpy(), epochs=6 if QUICK else 8)
    train_time["MLP"] += time.time() - t0
    scores["MLP"][te_m] = predict_torch(mlp, [Xte])

    t0 = time.time()
    lstm = fit_torch(LSTMNet(len(PF), xs_tr.shape[1]), [Str, xs_tr], tr.r_v2.to_numpy(), epochs=4 if QUICK else 6)
    train_time["LSTM"] += time.time() - t0
    scores["LSTM"][te_m] = predict_torch(lstm, [Ste, xs_te])
    log(f"fold {Y} trained. cumulative train sec: " + ", ".join(f"{k} {v:.0f}" for k, v in train_time.items() if v))

    if last:   # save final models + latency on the last fold
        joblib.dump(dict(model=lr_m, feats=FEATS), os.path.join(MOD, "logreg.joblib"))
        joblib.dump(dict(model=rf, imp=imp, sc=sc, feats=FEATS), os.path.join(MOD, "random_forest.joblib"))
        xg.save_model(os.path.join(MOD, "xgboost.json")); lg.save_model(os.path.join(MOD, "lightgbm.txt"))
        torch.save(dict(state=mlp.state_dict(), imp=imp, sc=sc), os.path.join(MOD, "mlp.pt"))
        torch.save(dict(state=lstm.state_dict(), seq_norm=seq_norm), os.path.join(MOD, "lstm.pt"))
        json.dump(dict(features=FEATS, price_features=PF, seq_len=SEQ), open(os.path.join(MOD, "features.json"), "w"), indent=1)
        b = te.iloc[:200]; i1 = te.iloc[[0]]
        Xb, X1 = Xte[:200], Xte[:1]
        lat_rows["LogReg"] = latency(lambda d: lr_m.predict_proba(d), i1[FEATS], b[FEATS])
        lat_rows["RandomForest"] = latency(lambda d: rf.predict_proba(d), X1, Xb)
        lat_rows["XGBoost"] = latency(lambda d: xg.predict_proba(d), i1[FEATS], b[FEATS])
        lat_rows["LightGBM"] = latency(lambda d: lg.predict(d), i1[FEATS].to_numpy(np.float64), b[FEATS].to_numpy(np.float64))
        with torch.no_grad():
            lat_rows["MLP"] = latency(lambda d: mlp(torch.tensor(d)), X1, Xb)
            lat_rows["LSTM"] = latency(lambda d: lstm(torch.tensor(d[0]), torch.tensor(d[1])),
                                       (Ste[:1], xs_te[:1]), (Ste[:200], xs_te[:200]))
        imp_df = pd.Series(lg.feature_importance("gain"), index=FEATS).sort_values(ascending=False)
        imp_df.to_csv("lightgbm_feature_importance.csv")

# ensemble = mean per-day percentile rank of all model scores
R = pd.DataFrame({m: scores[m] for m in MODELS[:-1]})
R["date"] = X.date.to_numpy()
ranks = R.groupby("date")[MODELS[:-1]].rank(pct=True)
scores["Ensemble"] = ranks.mean(1, skipna=True).where(R[MODELS[:-1]].notna().sum(1) >= 4).to_numpy()
train_time["Ensemble"] = sum(train_time[m] for m in MODELS[:-1])
pd.DataFrame({"date": X.date, "sym": X.sym, "gap": X.gap, "sigma": X.sigma, "yday": X.yday, "r_v2": X.r_v2,
              **{m: scores[m] for m in MODELS}}).to_parquet("scores.parquet")
json.dump(train_time, open("train_time.json", "w"), indent=1)
json.dump({k: list(v) for k, v in lat_rows.items()}, open("latency.json", "w"), indent=1)

# ------------------------------------------------------------------ portfolio + metrics
test_mask = X.year.isin(TEST_YEARS).to_numpy()
days = np.sort(X.date[test_mask].unique())
didx = pd.to_datetime(days.astype(str))


def portfolio(s):
    D = X.loc[test_mask, ["date", "sym", "gap", "r_v2"]].assign(s=s[test_mask])
    D = D[np.isfinite(D.s)]
    D = D[D.groupby("date").s.rank(ascending=False, method="first") <= POOL]
    D = D[D.gap > 0]
    P = D[D.groupby("date").s.rank(ascending=False, method="first") <= N]
    r = (P.r_v2.groupby(P.date).sum() / N).reindex(days).fillna(0.0)
    return pd.Series(r.to_numpy(), index=didx), P


def perf(r):
    r = np.asarray(r); e = np.cumprod(1 + r); pk = np.maximum.accumulate(np.r_[1, e])[1:]
    return dict(cagr_pct=100 * (e[-1] ** (252 / len(r)) - 1), ann_vol_pct=100 * r.std(ddof=1) * np.sqrt(252),
                sharpe=r.mean() / r.std(ddof=1) * np.sqrt(252), max_dd_pct=100 * ((pk - e) / pk).max(),
                win_days_pct=100 * (r[r != 0] > 0).mean(), end_of_10k=10000 * e[-1])


lead, yearly, daily, picks_all = [], [], {}, {}
yt = X.y[test_mask].to_numpy()
for m in MODELS:
    s = scores[m]
    r, P = portfolio(s)
    daily[m] = r; picks_all[m] = P
    st = s[test_mask]; ok = np.isfinite(st)
    thr = 0.5 if m in ("LogReg", "RandomForest", "XGBoost", "Ensemble") else 0.0
    pred = (st[ok] > thr).astype(int)
    pnet = P.r_v2.to_numpy()
    row = dict(model=m, family={"LogReg": "ML (linear)", "RandomForest": "ML (bagging)", "XGBoost": "ML (boosting)",
                                "LightGBM": "ML (boosting)", "ModelD_HGB": "ML (Model D tree)", "MLP": "DL",
                                "LSTM": "DL (sequence)", "Ensemble": "Ensemble"}[m],
               accuracy=accuracy_score(yt[ok], pred), precision=precision_score(yt[ok], pred, zero_division=0),
               recall=recall_score(yt[ok], pred, zero_division=0), f1=f1_score(yt[ok], pred, zero_division=0),
               roc_auc=roc_auc_score(yt[ok], st[ok]),
               pick_win_rate=100 * (pnet > 0).mean(), avg_pick_net_pct=100 * pnet.mean(),
               profit_factor=pnet[pnet > 0].sum() / -pnet[pnet < 0].sum(), trades=len(pnet),
               **perf(r), train_sec=train_time[m])
    if m in lat_rows:
        row.update(latency_us_median=lat_rows[m][0], latency_us_p99=lat_rows[m][1], throughput_rows_s=lat_rows[m][2])
    lead.append(row)
    for y in TEST_YEARS:
        yy = r[r.index.year == y]
        yearly.append(dict(model=m, year=y, return_pct=100 * ((1 + yy).prod() - 1), **{k: v for k, v in perf(yy).items() if k != "end_of_10k"}))

# reference: full Model D v6 (vote + filing tilt) at 1x from model_d_1x.py if present
ref = os.path.join(HERE, "results", "model_d_1x", "daily_1x.csv")
if os.path.exists(ref):
    d = pd.read_csv(ref, index_col=0, parse_dates=True)["ret"].reindex(didx).fillna(0)
    daily["ModelD_v6_full"] = d
    lead.append(dict(model="ModelD_v6_full", family="Reference (live rules)", **perf(d)))

# ------------------------------------------------------------------ RL: DQN exposure agent
log("training DQN exposure agent ...")
base = daily["Ensemble"]
mk = X.groupby("date").agg(m_gap=("gap", "mean"), m_disp=("gap", "std"), m_sig=("sigma", "mean"),
                           m_ret=("yday", "mean")).reindex(days)
mk.index = didx
mret = mk.m_ret.fillna(0)
RX = np.column_stack([mret.ewm(halflife=5).mean(), np.log(np.sqrt((mret ** 2).ewm(halflife=10).mean()) + 1e-6),
                      mret.ewm(halflife=20).mean()])
trn = (didx.year <= 2024) if not QUICK else (np.arange(len(didx)) < int(0.6 * len(didx)))
mu_, sd_ = RX[trn].mean(0), RX[trn].std(0) + 1e-9
Z = (RX - mu_) / sd_
jm = JumpModel(K=2, lam=15.0).fit(Z[trn]); st_ = jm.filter(Z); bad = int(np.argmax(jm.mu[:, 1]))
regime = (st_ == bad).astype(float)
S = pd.DataFrame({"m_gap": mk.m_gap, "m_disp": mk.m_disp, "m_sig": mk.m_sig, "regime": regime,
                  "r1": base.shift(1), "r5": base.shift(1).rolling(5).sum(), "v20": base.shift(1).rolling(20).std()},
                 index=didx).fillna(0.0)
smu, ssd = S[trn].mean(), S[trn].std() + 1e-9
Sn = ((S - smu) / ssd).clip(-5, 5).to_numpy(np.float32)
ACT = np.array([0.0, 0.5, 1.0])
q = nn.Sequential(nn.Linear(Sn.shape[1], 32), nn.ReLU(), nn.Linear(32, 3))
qt = nn.Sequential(nn.Linear(Sn.shape[1], 32), nn.ReLU(), nn.Linear(32, 3)); qt.load_state_dict(q.state_dict())
opt = torch.optim.Adam(q.parameters(), lr=1e-3)
GAMMA, LAM = 0.9, 20.0
rb = base.to_numpy()
tr_idx = np.flatnonzero(trn)[:-1]
t0 = time.time()
for ep in range(60):
    eps = max(0.05, 1.0 - ep / 40)
    for i in np.random.permutation(tr_idx):
        s = torch.tensor(Sn[i])
        a = np.random.randint(3) if np.random.rand() < eps else int(q(s).argmax())
        pr = ACT[a] * rb[i]
        rew = 100 * (pr - LAM * pr ** 2)                    # mean-variance reward
        with torch.no_grad():
            target = rew + GAMMA * qt(torch.tensor(Sn[i + 1])).max()
        loss = (q(s)[a] - target) ** 2
        opt.zero_grad(); loss.backward(); opt.step()
    qt.load_state_dict(q.state_dict())
rl_train_sec = time.time() - t0
with torch.no_grad():
    acts = ACT[q(torch.tensor(Sn)).argmax(1).numpy()]
rl = pd.Series(acts * rb, index=didx)
torch.save(dict(state=q.state_dict(), mu=smu.to_dict(), sd=ssd.to_dict()), os.path.join(MOD, "dqn_exposure.pt"))
tst = ~trn
rl_rows = [dict(model="Ensemble always 1x (test)", **perf(base[tst])),
           dict(model="DQN exposure agent (test)", avg_exposure=float(acts[tst].mean()), **perf(rl[tst])),
           dict(model="Regime rule: 0.5x in bad regime (test)", **perf((np.where(regime == 1, 0.5, 1.0) * rb)[tst]))]
pd.DataFrame({"exposure": acts, "base_ret": rb, "rl_ret": rl.to_numpy(), "regime": regime}, index=didx).to_csv("rl_exposure.csv")
with torch.no_grad():
    s1 = torch.tensor(Sn[:1])
    lat_rl = latency(lambda d: q(d), s1, torch.tensor(Sn))

# ------------------------------------------------------------------ save + print
L = pd.DataFrame(lead); Yr = pd.DataFrame(yearly); RLt = pd.DataFrame(rl_rows)
L.to_csv("leaderboard.csv", index=False); Yr.to_csv("yearly.csv", index=False); RLt.to_csv("rl_results.csv", index=False)
pd.DataFrame(daily).to_csv("daily_returns.csv")
picks_all["Ensemble"].to_csv("ensemble_picks.csv", index=False)
json.dump(dict(test_years=TEST_YEARS, rl_train_sec=rl_train_sec, rl_latency_us=lat_rl[0],
               jm_bad_share=float(regime.mean())), open("meta.json", "w"), indent=1)
pd.set_option("display.width", 260, "display.max_columns", 30, "display.float_format", lambda x: f"{x:,.3f}")
print(L.drop(columns=["family"]).to_string(index=False))
print(Yr.pivot(index="model", columns="year", values="return_pct").round(1).to_string())
print(RLt.to_string(index=False))
log("done")
