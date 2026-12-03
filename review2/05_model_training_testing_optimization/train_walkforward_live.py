"""LIVE TRAINING DEMO - trains all six ML / DL models walk-forward, in front of the audience.

For each test year Y (expanding window):
   train on 2022 .. Y-1  ->  fit imputer + scaler on train only  ->  train LogReg, Random Forest, XGBoost, LightGBM,
   MLP (PyTorch, epoch losses printed), LSTM (PyTorch, 5-day sequences)  ->  predict year Y (never seen)  ->  print
   accuracy, precision, recall, F1, ROC-AUC, daily rank IC, top-decile net return and training time.

Same features (62), same target (net return after costs) and same settings as production (pretest/models_zoo.py),
but everything is written to outputs/live_training/ - the production models in pretest/models/ are NOT touched.

Run:   python review2/05_model_training_testing_optimization/train_walkforward_live.py            (all 4 folds, ~4-6 min)
       python review2/05_model_training_testing_optimization/train_walkforward_live.py --quick    (2026 fold only, ~1-2 min)
"""
import json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import MODELS, ZOO, out_dir  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import lightgbm as lgb  # noqa: E402
import xgboost as xgb  # noqa: E402
import torch  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from astraquant.live import LSTMNet, MLP  # noqa: E402

os.system("")                                                       # enable colours in Windows cmd
B, G, Y_, C_, DIM, R0 = "\033[1m", "\033[32m", "\033[33m", "\033[36m", "\033[2m", "\033[0m"
QUICK = "--quick" in sys.argv
SUFFIX = "_quick" if QUICK else ""          # quick runs never overwrite the full 4-year results
OUT = out_dir(__file__) / "live_training"
OUT.mkdir(exist_ok=True)
torch.manual_seed(0); np.random.seed(0)
torch.set_num_threads(os.cpu_count() or 8)
meta = json.load(open(MODELS / "features.json"))
FEATS, PF, SEQ = meta["features"], meta["price_features"], meta["seq_len"]
CACHE = Path(os.environ["TEMP"]) / "model_d_improve" / "round10_T.parquet"


def hdr(t):
    print(f"\n{B}{C_}{'=' * 100}\n  {t}\n{'=' * 100}{R0}")


hdr("STEP 1 - LOAD THE PRE-PROCESSED DATASET")
t0 = time.time()
T = pd.read_parquet(CACHE, columns=["date", "sym", "r_v2"] + FEATS).sort_values(["sym", "date"]).reset_index(drop=True)
for c in FEATS:
    T[c] = T[c].astype(np.float64).replace([np.inf, -np.inf], np.nan).clip(-1e6, 1e6).astype(np.float32)
g = T.groupby("sym")
seq = np.stack([g[PF].shift(k).to_numpy(np.float32) for k in range(SEQ - 1, -1, -1)], axis=1)      # oldest -> newest
keys = pd.read_parquet(ZOO / "scores.parquet", columns=["date", "sym"])                         # production universe
keys["in_uni"] = True
T = T.merge(keys, on=["date", "sym"], how="left")
m = T.in_uni.fillna(False).to_numpy(dtype=bool) & np.isfinite(T.r_v2.to_numpy(dtype=float))
X, SQ = T[m].reset_index(drop=True), seq[m]
del seq
X["y"] = (X.r_v2 > 0).astype(int)
X["year"] = X.date // 10000
print(f"  rows {len(X):,}  |  features {len(FEATS)} ({len(PF)} price + {len(FEATS) - len(PF)} alternative-data)  |  "
      f"LSTM input {SEQ} days x {len(PF)}  |  positive labels {100 * X.y.mean():.1f}%  |  loaded in {time.time() - t0:.1f}s")
print(f"  rows per year: {X.groupby('year').size().to_dict()}")


def fit_torch(model, inputs, y, epochs, name, bs=2048, lr=1e-3):
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
    yt = torch.tensor(y, dtype=torch.float32)
    ins = [torch.tensor(a) for a in inputs]
    n = len(yt)
    model.train()
    for ep in range(epochs):
        perm = torch.randperm(n); tot = 0.0
        for i in range(0, n, bs):
            idx = perm[i:i + bs]
            opt.zero_grad()
            loss = ((model(*[a[idx] for a in ins]) - yt[idx] * 100) ** 2).mean()      # target in % for stable scale
            loss.backward(); opt.step(); tot += loss.item() * len(idx)
        print(f"      {DIM}{name} epoch {ep + 1}/{epochs}  train MSE {tot / n:.4f}{R0}")
    model.eval()
    return model


def predict_torch(model, inputs):
    with torch.no_grad():
        return np.concatenate([model(*[torch.tensor(a[i:i + 8192]) for a in inputs]).numpy() for i in range(0, len(inputs[0]), 8192)])


def evaluate(te, s, regression):
    pred = (s > 0).astype(int) if regression else (s > 0.5).astype(int)
    d = te.assign(s=s)
    ic = d.groupby("date").apply(lambda q: q.s.rank().corr(q.r_v2.rank())).mean()
    top = d[d.groupby("date").s.rank(pct=True) > 0.9]
    return dict(accuracy=accuracy_score(te.y, pred), precision=precision_score(te.y, pred, zero_division=0),
                recall=recall_score(te.y, pred, zero_division=0), f1=f1_score(te.y, pred, zero_division=0),
                roc_auc=roc_auc_score(te.y, s), rank_ic=ic, top_decile_net_bps=1e4 * top.r_v2.mean())


hdr("STEP 2 - WALK-FORWARD TRAINING (each test year is predicted by models that never saw it)")
years = [2026] if QUICK else [2023, 2024, 2025, 2026]
rows = []
for Yr in years:
    tr_m, te_m = (X.year < Yr).to_numpy(), (X.year == Yr).to_numpy()
    tr, te = X[tr_m], X[te_m]
    print(f"\n  {B}{Y_}FOLD: train {tr.year.min()}-{Yr - 1} ({len(tr):,} rows)  ->  test {Yr} ({len(te):,} rows, "
          f"{te.date.nunique()} days){R0}")
    imp = SimpleImputer(strategy="median").fit(tr[FEATS]); sc = StandardScaler().fit(imp.transform(tr[FEATS]))
    prep = lambda d: np.nan_to_num(np.clip(sc.transform(imp.transform(d[FEATS])), -6, 6)).astype(np.float32)  # noqa: E731
    Xtr, Xte = prep(tr), prep(te)
    mu, sd = np.nanmean(SQ[tr_m], axis=(0, 1)), np.nanstd(SQ[tr_m], axis=(0, 1)) + 1e-9
    nseq = lambda a: np.nan_to_num(np.clip((a - mu) / sd, -6, 6)).astype(np.float32)  # noqa: E731
    Str, Ste = nseq(SQ[tr_m]), nseq(SQ[te_m])
    print(f"    preprocessing fitted on training rows only (median impute, standard scale, clip +-6 sigma)")

    specs = [
        ("LogReg", False, lambda: LogisticRegression(C=0.05, max_iter=500).fit(Xtr, tr.y), lambda mdl: mdl.predict_proba(Xte)[:, 1]),
        ("RandomForest", False, lambda: RandomForestClassifier(n_estimators=200, max_depth=10, min_samples_leaf=200, max_samples=0.25,
                                                              max_features=0.3, n_jobs=-1, random_state=0).fit(Xtr, tr.y),
         lambda mdl: mdl.predict_proba(Xte)[:, 1]),
        ("XGBoost", False, lambda: xgb.XGBClassifier(n_estimators=400, max_depth=5, learning_rate=0.04, subsample=0.8, colsample_bytree=0.8,
                                                     min_child_weight=50, tree_method="hist", n_jobs=-1, random_state=0).fit(tr[FEATS], tr.y),
         lambda mdl: mdl.predict_proba(te[FEATS])[:, 1]),
        ("LightGBM", True, lambda: lgb.train(dict(objective="regression", learning_rate=0.03, num_leaves=31, min_data_in_leaf=500,
                                                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=0),
                                             lgb.Dataset(tr[FEATS], tr.r_v2), 400), lambda mdl: mdl.predict(te[FEATS])),
        ("MLP", True, lambda: fit_torch(MLP(len(FEATS)), [Xtr], tr.r_v2.to_numpy(), 3 if QUICK else 8, "MLP"),
         lambda mdl: predict_torch(mdl, [Xte])),
        ("LSTM", True, lambda: fit_torch(LSTMNet(len(PF), len(FEATS) - len(PF)), [Str, Xtr[:, len(PF):]], tr.r_v2.to_numpy(), 2 if QUICK else 6, "LSTM"),
         lambda mdl: predict_torch(mdl, [Ste, Xte[:, len(PF):]])),
    ]
    for name, regression, fit, pred in specs:
        a = time.time()
        print(f"    training {B}{name:<13}{R0}...", flush=True)
        mdl = fit(); secs = time.time() - a
        s = pred(mdl)
        r = dict(test_year=Yr, model=name, train_rows=len(tr), test_rows=len(te), train_sec=round(secs, 1), **evaluate(te, s, regression))
        rows.append(r)
        print(f"    {G}done{R0} {name:<13} {secs:6.1f}s | acc {r['accuracy']:.3f}  F1 {r['f1']:.3f}  AUC {r['roc_auc']:.3f}  "
              f"rank IC {r['rank_ic']:+.3f}  top-decile {r['top_decile_net_bps']:+.1f} bps")

M = pd.DataFrame(rows)
M.round(4).to_csv(OUT / f"live_walkforward_metrics{SUFFIX}.csv", index=False)
hdr("STEP 3 - RESULTS ON UNSEEN TEST YEARS (averaged over folds)")
S = M.groupby("model")[["accuracy", "precision", "recall", "f1", "roc_auc", "rank_ic", "top_decile_net_bps", "train_sec"]].mean()
S = S.sort_values("rank_ic", ascending=False)
print(S.round(3).to_string())
S.round(4).to_csv(OUT / f"live_walkforward_summary{SUFFIX}.csv")
print(f"\n  {G}Saved{R0} -> {OUT}   (production models in pretest/models/ were not changed)")
print(f"  total time {time.time() - t0:.0f}s")
