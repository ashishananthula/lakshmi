"""Walk-forward testing results for every model, computed from the stored out-of-sample predictions.

Protocol (pretest/models_zoo.py): expanding window. Test year Y is predicted by models trained ONLY on data before
1 Jan Y:  2022 -> 2023,  2022-23 -> 2024,  2022-24 -> 2025,  2022-25 -> 2026 (to 29 Oct). Preprocessing (imputer,
scaler, sequence normalisation) is refit inside every fold on the training years only.

Metrics per model and per test year:
  classification  accuracy, precision, recall, F1, ROC-AUC   (label = trade profitable after costs)
  ranking         daily rank IC (Spearman of score vs realised net return), top-decile hit rate
  economics       average net return by score decile (should rise from decile 1 to 10)
Decision rule for the class label: predicted positive if score > 0 for regression outputs (LightGBM, MLP, LSTM, net
return forecast) or probability > 0.5 for classifiers (LogReg, Random Forest, XGBoost).

Outputs -> outputs/: walk_forward_folds.csv, metrics_by_year.csv, metrics_overall.csv, deciles.csv,
                     confusion_matrices.json, leaderboard_portfolio.csv, integrated_model.csv, fig_deciles.png, fig_ic_by_year.png
Run:  python review2/05_model_training_testing_optimization/evaluate_models.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, INTEG, PAL, ZOO, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score  # noqa: E402

OUT = out_dir(__file__)
MODELS = ["LogReg", "RandomForest", "XGBoost", "LightGBM", "MLP", "LSTM"]
REGRESSION = {"LightGBM", "MLP", "LSTM"}
S = pd.read_parquet(ZOO / "scores.parquet")
S["year"] = S.date // 10000
S["y"] = (S.r_v2 > 0).astype(int)
rk = S.groupby("date")[["LightGBM", "MLP", "LSTM"]].rank(pct=True)
S["Hybrid"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())

folds = [dict(test_year=y, train_years=f"2022-{y - 1}", train_rows=int((S.year < y).sum()), test_rows=int((S.year == y).sum()),
              test_days=int(S[S.year == y].date.nunique())) for y in [2023, 2024, 2025, 2026]]
pd.DataFrame(folds).to_csv(OUT / "walk_forward_folds.csv", index=False)
print(pd.DataFrame(folds).to_string(index=False))

T = S[S.year >= 2023]


def cls_metrics(d, m):
    s = d[m]
    pred = (s > 0).astype(int) if m in REGRESSION else (s > 0.5).astype(int)
    return dict(accuracy=accuracy_score(d.y, pred), precision=precision_score(d.y, pred, zero_division=0),
                recall=recall_score(d.y, pred, zero_division=0), f1=f1_score(d.y, pred, zero_division=0), roc_auc=roc_auc_score(d.y, s)), pred


def rank_metrics(d, m):
    ic = d.groupby("date").apply(lambda g: g[m].rank().corr(g.r_v2.rank()))
    dec = d.groupby("date")[m].rank(pct=True)
    top = d[dec > 0.9]
    return dict(rank_ic=ic.mean(), ic_tstat=ic.mean() / ic.std() * np.sqrt(len(ic)), top_decile_hit=(top.r_v2 > 0).mean(),
                top_decile_net_pct=100 * top.r_v2.mean())


rows, overall, cms = [], [], {}
for m in MODELS + ["Hybrid"]:
    d = T.dropna(subset=[m])
    for y, g in d.groupby("year"):
        r = dict(model=m, year=int(y), rows=len(g))
        if m != "Hybrid":
            r.update(cls_metrics(g, m)[0])
        r.update(rank_metrics(g, m)); rows.append(r)
    o = dict(model=m, rows=len(d))
    if m != "Hybrid":
        met, pred = cls_metrics(d, m); o.update(met)
        cms[m] = dict(zip(["true_neg", "false_pos", "false_neg", "true_pos"], map(int, confusion_matrix(d.y, pred).ravel())))
    o.update(rank_metrics(d, m)); overall.append(o)
BY = pd.DataFrame(rows).round(4); BY.to_csv(OUT / "metrics_by_year.csv", index=False)
OV = pd.DataFrame(overall).round(4); OV.to_csv(OUT / "metrics_overall.csv", index=False)
json.dump(cms, open(OUT / "confusion_matrices.json", "w"), indent=2)
print(OV.to_string(index=False))

dec_rows = []
for m in ["LightGBM", "MLP", "LSTM", "Hybrid", "LogReg"]:
    d = T.dropna(subset=[m]).copy()
    d["decile"] = (d.groupby("date")[m].rank(pct=True) * 10).clip(upper=9.999).astype(int) + 1
    for k, g in d.groupby("decile"):
        dec_rows.append(dict(model=m, decile=k, avg_net_return_bps=1e4 * g.r_v2.mean(), hit_rate=(g.r_v2 > 0).mean()))
D = pd.DataFrame(dec_rows).round(3); D.to_csv(OUT / "deciles.csv", index=False)

lb = pd.read_csv(ZOO / "leaderboard.csv")
lb[lb.model.isin(MODELS)].round(4).to_csv(OUT / "leaderboard_portfolio.csv", index=False)
ig = pd.read_csv(INTEG / "summary.csv")
ig[~ig.model.str.contains("Model D")].round(4).to_csv(OUT / "integrated_model.csv", index=False)
json.dump(json.load(open(INTEG / "meta.json"))["prediction"], open(OUT / "integrated_prediction_metrics.json", "w"), indent=2)

fig, ax = plt.subplots(figsize=(10, 4))
for m, col in [("Hybrid", PAL["teal"]), ("LightGBM", PAL["sage"]), ("MLP", PAL["gold"]), ("LogReg", PAL["red"])]:
    x = D[D.model == m]
    ax.plot(x.decile, x.avg_net_return_bps, marker="o", color=col, lw=2, label=m)
ax.axhline(0, color=PAL["ink"], lw=0.8)
ax.set_xlabel("score decile within each day (10 = highest score)"); ax.set_ylabel("avg net return (bps)")
ax.set_title("Higher model score → higher realised net return (walk-forward 2023 → Oct 2026)"); ax.legend(frameon=False)
ax.set_xticks(range(1, 11))
save(fig, OUT / "fig_deciles.png")

fig, ax = plt.subplots(figsize=(10, 3.8))
w = 0.12
for i, m in enumerate(MODELS + ["Hybrid"]):
    x = BY[BY.model == m]
    ax.bar(x.year + (i - 3) * w, x.rank_ic, w, label=m)
ax.axhline(0, color=PAL["ink"], lw=0.8); ax.set_title("Daily rank IC by unseen test year"); ax.legend(frameon=False, ncol=7, fontsize=8)
save(fig, OUT / "fig_ic_by_year.png")
