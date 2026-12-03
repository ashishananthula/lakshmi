"""Runs the trained ML + DL models on 30 unseen 2026 trading days and explains their predictions.

1. Scores every stock-day with LightGBM, MLP and LSTM (the saved production models, astraquant/live.py).
2. Model diversity: daily rank correlation between the three models - why blending them makes sense.
3. Hybrid score = 0.50 rank(LightGBM) + 0.25 rank(MLP) + 0.25 rank(LSTM).
4. Explainability: exact TreeSHAP contributions from LightGBM (pred_contrib=True). Checks additivity
   (bias + sum of contributions = prediction), global importance by feature and group, and one worked example.

Outputs -> outputs/: model_rank_correlation.csv, shap_global_features.csv, shap_global_groups.csv,
                     shap_example.csv, shap_additivity.json, fig_shap_groups.png, fig_shap_example.png
Run:  python review2/03_ai_ml_dl_model_development/explain_and_compare.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, PAL, group_of, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
from astraquant.live import LiveEngine  # noqa: E402

OUT = out_dir(__file__)
le = LiveEngine()
R, X, SEQ, feats = le.rows.copy(), le.X, le.SEQ, le.feats

# 1. predictions of the three models on all 30 unseen days
R["LightGBM"] = le.lgb.predict(X.astype(np.float64))
Xd = np.nan_to_num(np.clip(le.sc.transform(le.imp.transform(pd.DataFrame(X, columns=feats))), -6, 6)).astype(np.float32)
Sq = np.nan_to_num(np.clip((SEQ - le.seq_mu) / le.seq_sd, -6, 6)).astype(np.float32)
with torch.no_grad():
    R["MLP"] = le.mlp(torch.tensor(Xd)).numpy()
    R["LSTM"] = le.lstm(torch.tensor(Sq), torch.tensor(Xd[:, len(le.pf):])).numpy()

# 2. diversity: mean daily Spearman correlation between models
cors = {}
for a, b in [("LightGBM", "MLP"), ("LightGBM", "LSTM"), ("MLP", "LSTM")]:
    cors[f"{a} vs {b}"] = R.groupby("date").apply(lambda g: g[a].rank().corr(g[b].rank())).mean()
pd.Series(cors, name="mean_daily_rank_correlation").round(3).to_csv(OUT / "model_rank_correlation.csv")
print("rank correlation:", {k: round(v, 3) for k, v in cors.items()})

# 3. hybrid
rk = R.groupby("date")[list(C.HYBRID_WEIGHTS)].rank(pct=True)
R["hybrid"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())

# 4. TreeSHAP
contrib = le.lgb.predict(X.astype(np.float64), pred_contrib=True)       # n x (features + 1); last column = bias
phi, bias = contrib[:, :-1], contrib[:, -1]
err = np.abs(phi.sum(1) + bias - R["LightGBM"].to_numpy()).max()
json.dump(dict(rows=int(len(R)), max_abs_additivity_error=float(err), bias=float(bias[0]),
               meaning="prediction = bias + sum of feature contributions (exact TreeSHAP for tree ensembles)"),
          open(OUT / "shap_additivity.json", "w"), indent=2)
print(f"TreeSHAP additivity max error = {err:.2e}")
G = pd.DataFrame({"feature": feats, "mean_abs_shap": np.abs(phi).mean(0)})
G["group"] = G.feature.map(group_of)
G["share_pct"] = 100 * G.mean_abs_shap / G.mean_abs_shap.sum()
G.sort_values("mean_abs_shap", ascending=False).round(6).to_csv(OUT / "shap_global_features.csv", index=False)
GG = G.groupby("group").share_pct.sum().sort_values(ascending=False)
GG.round(2).to_csv(OUT / "shap_global_groups.csv")
print(GG.round(1).to_string())

# worked example: highest hybrid score on the last day
day = R.date.max()
i = R[R.date == day].hybrid.idxmax()
ex = pd.DataFrame({"feature": feats, "value": X[i], "contribution": phi[i]})
ex["group"] = ex.feature.map(group_of)
ex = ex.reindex(ex.contribution.abs().sort_values(ascending=False).index)
ex.head(12).round(6).to_csv(OUT / "shap_example.csv", index=False)
print(f"example {R.sym[i]} on {day}: LightGBM={R.LightGBM[i]:.5f} = bias {bias[i]:.5f} + contributions {phi[i].sum():.5f}")

fig, ax = plt.subplots(figsize=(8, 3.8))
ax.barh(GG.index[::-1], GG[::-1], color=PAL["sage"])
for y, v in enumerate(GG[::-1]):
    ax.text(v + 0.5, y, f"{v:.1f}%", va="center")
ax.set_xlabel("share of mean |SHAP| (%)"); ax.set_title("What drives LightGBM predictions (TreeSHAP, 2026 unseen days)")
save(fig, OUT / "fig_shap_groups.png")
top = ex.head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.barh(top.feature, 1e4 * top.contribution, color=[PAL["sage"] if v > 0 else PAL["red"] for v in top.contribution])
ax.set_xlabel("contribution to predicted net return (bps)")
ax.set_title(f"Why the model ranked {R.sym[i]} first on {day}")
save(fig, OUT / "fig_shap_example.png")
