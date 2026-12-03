"""Hyperparameter optimisation for the core LightGBM model - without touching the test years.

Tuning fold: train on 2022, validate on 2023 (the first walk-forward fold). Nothing from 2024-2026 is used here,
so the later test years stay unseen. Each configuration is trained on the same 62 features and the same target
(net return after costs) as production.

Grid: num_leaves {15, 31, 63} x min_data_in_leaf {100, 500, 2000} x learning_rate {0.03, 0.06}, 400 rounds,
      feature_fraction 0.8, bagging 0.8, lambda_l2 5.
Score on 2023:  mean daily rank IC (Spearman of prediction vs realised net return) and top-decile net return.
Also records the learning curve of the production setting (validation IC every 25 boosting rounds).

Data: the feature table cached by the original pipeline (read-only), restricted to the stock-days in the stored
walk-forward predictions (same universe as production).
Outputs -> outputs/: tuning_grid.csv, learning_curve.csv, tuning_summary.json, fig_tuning.png
Run:  python review2/05_model_training_testing_optimization/tune_lightgbm.py      (~2-4 min)
"""
import itertools, json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import MODELS, PAL, ZOO, out_dir, plt, save  # noqa: E402
import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = out_dir(__file__)
CACHE = Path(os.environ["TEMP"]) / "model_d_improve" / "round10_T.parquet"
feats = json.load(open(MODELS / "features.json"))["features"]
t0 = time.time()

T = pd.read_parquet(CACHE, columns=["date", "sym", "r_v2"] + feats)
keys = pd.read_parquet(ZOO / "scores.parquet", columns=["date", "sym"])
T = T.merge(keys, on=["date", "sym"], how="inner")
for c in feats:
    T[c] = T[c].astype(np.float64).replace([np.inf, -np.inf], np.nan).clip(-1e6, 1e6)
T["year"] = T.date // 10000
tr, va = T[T.year == 2022], T[T.year == 2023]
print(f"train 2022: {len(tr):,} rows   validate 2023: {len(va):,} rows   ({time.time() - t0:.0f}s to load)")


def score(pred):
    v = va.assign(p=pred)
    ic = v.groupby("date").apply(lambda g: g.p.rank().corr(g.r_v2.rank())).mean()
    top = v[v.groupby("date").p.rank(pct=True) > 0.9]
    return float(ic), float(1e4 * top.r_v2.mean())


base = dict(objective="regression", feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=0, num_threads=8)
rows = []
for nl, md, lr in itertools.product([15, 31, 63], [100, 500, 2000], [0.03, 0.06]):
    a = time.time()
    b = lgb.train(dict(base, num_leaves=nl, min_data_in_leaf=md, learning_rate=lr), lgb.Dataset(tr[feats], tr.r_v2), 400)
    ic, topbps = score(b.predict(va[feats]))
    rows.append(dict(num_leaves=nl, min_data_in_leaf=md, learning_rate=lr, val_rank_ic=round(ic, 4), val_top_decile_bps=round(topbps, 2),
                     train_sec=round(time.time() - a, 1), production=(nl, md, lr) == (31, 500, 0.03)))
    print(rows[-1])
G = pd.DataFrame(rows).sort_values("val_rank_ic", ascending=False).reset_index(drop=True)
G["rank_by_ic"] = range(1, len(G) + 1)
G.to_csv(OUT / "tuning_grid.csv", index=False)

prod = lgb.train(dict(base, num_leaves=31, min_data_in_leaf=500, learning_rate=0.03), lgb.Dataset(tr[feats], tr.r_v2), 400)
lc = [dict(rounds=k, val_rank_ic=round(score(prod.predict(va[feats], num_iteration=k))[0], 4)) for k in range(25, 401, 25)]
L = pd.DataFrame(lc); L.to_csv(OUT / "learning_curve.csv", index=False)

p = G[G.production].iloc[0]
summary = dict(grid_size=len(G), best=G.iloc[0].to_dict(), production=p.to_dict(), production_rank_by_ic=int(p.rank_by_ic),
               ic_range=[float(G.val_rank_ic.min()), float(G.val_rank_ic.max())],
               mean_ic_by_setting={c: {str(k): round(float(v), 4) for k, v in G.groupby(c).val_rank_ic.mean().items()}
                                   for c in ["num_leaves", "min_data_in_leaf", "learning_rate"]},
               learning_curve_still_rising_at_400=bool(L.val_rank_ic.iloc[-1] >= L.val_rank_ic.max() - 1e-4),
               runtime_sec=round(time.time() - t0, 1))
json.dump(summary, open(OUT / "tuning_summary.json", "w"), indent=2, default=str)
print(json.dumps(summary, indent=1, default=str))

fig, ax = plt.subplots(1, 2, figsize=(12, 4))
for md, col in zip([100, 500, 2000], [PAL["red"], PAL["teal"], PAL["gold"]]):
    x = G[(G.min_data_in_leaf == md) & (G.learning_rate == 0.03)].sort_values("num_leaves")
    ax[0].plot(x.num_leaves, x.val_rank_ic, marker="o", color=col, lw=2, label=f"min_data_in_leaf={md}")
ax[0].set_xlabel("num_leaves"); ax[0].set_ylabel("validation rank IC (2023)"); ax[0].set_title("Grid search (learning rate 0.03)"); ax[0].legend(frameon=False)
ax[1].plot(L.rounds, L.val_rank_ic, marker="o", color=PAL["sage"], lw=2)
ax[1].set_xlabel("boosting rounds"); ax[1].set_title("Learning curve of the production setting")
save(fig, OUT / "fig_tuning.png")
