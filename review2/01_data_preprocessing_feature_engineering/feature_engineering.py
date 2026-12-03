"""STEP 2 - Feature engineering, validation and selection.

What it does:
  1. Re-computes the 17 raw price features + 7 cross-sectional ranks (24 price features) from the cleaned daily panel,
     using only data available before the open of the trading day (yesterday and earlier).
  2. Validates them against the production feature matrix the models actually use (data_cache/live_features.npz,
     30 unseen 2026 trading days) - correlation and median difference per feature.
  3. Writes the full 62-feature catalogue: group, definition, and statistics (missing %, mean, std, 1% / 99% quantiles).
  4. Shows how the LSTM input sequences are built (stock x 5 days x 24 price features).
  5. Feature selection evidence: LightGBM gain per feature and per group, and highly correlated (redundant) pairs.

Outputs -> outputs/: feature_catalogue.csv, feature_validation.csv, feature_importance.csv, group_importance.csv,
                     redundant_pairs.csv, lstm_sequence_example.csv, fig_feature_correlation.png, fig_group_importance.png
Run:  python review2/01_data_preprocessing_feature_engineering/feature_engineering.py
"""
import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, MODELS, PAL, ZOO, group_of, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from astraquant import data  # noqa: E402

OUT = out_dir(__file__)
t0 = time.time()
RAW = ["peak", "yday", "giveback", "clv", "range", "y_gap", "y_intra", "dip", "r2", "run5", "peak2d", "hi20", "sigma",
       "peak_s", "yday_s", "give_s", "range_s"]
RANKED = ["peak", "yday", "giveback", "range", "sigma", "y_intra", "clv"]

DEF = {  # definitions; suffix 1 = previous trading day, 2 = two days ago, ...  (O,H,L,C = open, high, low, close)
    "peak": "ln(H1 / C2): how far yesterday's high rose above the close before it",
    "yday": "ln(C1 / C2): yesterday's close-to-close return",
    "giveback": "ln(H1 / C1): how much of yesterday's high was given back by the close",
    "clv": "(C1 - L1) / (H1 - L1): where yesterday closed inside its range (0 = low, 1 = high)",
    "range": "ln(H1 / L1): yesterday's high-low range",
    "y_gap": "ln(O1 / C2): yesterday's opening jump versus the close before",
    "y_intra": "ln(C1 / O1): yesterday's open-to-close move",
    "dip": "ln(L1 / C2): yesterday's low versus the close before",
    "r2": "ln(C2 / C3): return two days ago",
    "run5": "ln(C2 / C7): 5-day run-up ending two days ago",
    "peak2d": "ln(max(H1, H2) / C3): two-day peak versus three days ago",
    "hi20": "ln(H1 / max(H over days 2..21)): distance from the 20-day high",
    "sigma": "daily volatility estimate known the evening before",
    "peak_s": "peak / sigma (volatility-scaled)", "yday_s": "yday / sigma (volatility-scaled)",
    "give_s": "giveback / sigma (volatility-scaled)", "range_s": "range / sigma (volatility-scaled)",
    "f_mat_pre": "material announcements in the days before", "f_mat_day": "material announcements on the day",
    "f_mat_post": "material announcements after the previous close", "f_res_pre": "results filings before",
    "f_res_day": "results filing on the day", "f_res_post": "results filing after the previous close",
    "f_sent_all": "tone of all recent filings", "f_order_any": "order-win announcement flag", "f_query_any": "exchange query / clarification flag",
    "f_neg_any": "negative-tagged filing flag", "f_pos_any": "positive-tagged filing flag", "f_mat_5d": "material filings in last 5 days",
    "f_days_since_res": "days since last results filing", "e_days_to_res": "trading days to next scheduled results",
    "e_res_today": "results scheduled today flag", "e_days_since_res": "trading days since last results",
    "q_profit_yoy": "net profit growth year on year (latest results)", "q_rev_yoy": "revenue growth year on year",
    "q_loss": "loss-making flag (latest results)", "q_age": "age of latest results data (days)",
    "d_per": "delivery percentage yesterday", "d_per_dev": "delivery % minus its 20-day average",
    "d_qty_rel": "delivered quantity vs 20-day average", "d_vol_rel": "traded volume vs 20-day average",
    "d_trd_rel": "number of trades vs 20-day average", "d_tsize_rel": "average trade size vs 20-day average",
    "o_fo": "stock has F&O contracts flag", "o_oi_chg": "futures open-interest change", "o_oi_rel": "open interest vs 20-day average",
    "o_fvol_rel": "futures volume vs average", "o_pcr": "put-call ratio (options open interest)", "o_optvol_rel": "option volume vs average",
    "o_callshare": "call share of option volume", "o_basis": "futures basis vs spot",
    "b_any": "bulk / block deal in recent days flag", "b_n": "number of recent deals", "b_block": "block deal flag",
    "b_net_sign": "net buy (+) or sell (-) direction of recent deals",
}
for c in RANKED:
    DEF["rk_" + c] = f"cross-sectional percentile rank of {c} among stocks on the same day"

# ------------------------------------------------------------------ 1. recompute price features from the panel
P = data.load_daily()
close = P["close"]
cnt = close.notna().sum(axis=1)
keep = cnt >= 0.5 * cnt.median()                                   # drop stray sessions (see parse_raw_data.py)
o, h, l, c = (P[k][keep] for k in ["open", "high", "low", "close"])
sh = lambda df, k: df.shift(k)                                     # noqa: E731  shift(1) = yesterday
with np.errstate(all="ignore"):
    o1, h1, l1, c1, c2, c3, c7, h2 = sh(o, 1), sh(h, 1), sh(l, 1), sh(c, 1), sh(c, 2), sh(c, 3), sh(c, 7), sh(h, 2)
    F = {"peak": np.log(h1 / c2), "yday": np.log(c1 / c2), "giveback": np.log(h1 / c1), "clv": (c1 - l1) / (h1 - l1),
         "range": np.log(h1 / l1), "y_gap": np.log(o1 / c2), "y_intra": np.log(c1 / o1), "dip": np.log(l1 / c2),
         "r2": np.log(c2 / c3), "run5": np.log(c2 / c7), "peak2d": np.log(np.maximum(h1, h2) / c3),
         "hi20": np.log(h1 / h.rolling(20, min_periods=10).max().shift(2))}
    F["sigma"] = np.log(c / c.shift(1)).rolling(20, min_periods=10).std().shift(1)    # our transparent re-implementation
    for a, b in (("peak_s", "peak"), ("yday_s", "yday"), ("give_s", "giveback"), ("range_s", "range")):
        F[a] = F[b] / F["sigma"]
long = pd.concat({k: v.stack() for k, v in F.items()}, axis=1)
long.index.names = ["dt", "sym"]
long = long.replace([np.inf, -np.inf], np.nan)
for col in RANKED:
    long["rk_" + col] = long.groupby(level="dt")[col].rank(pct=True)
print(f"[features] recomputed {long.shape[1]} price features for {len(long):,} stock-days")

# ------------------------------------------------------------------ 2. validate against the production matrix
rows, X, SEQ, feats, pf = data.load_live_features()
live = pd.DataFrame(X, columns=feats)
live["dt"] = pd.to_datetime(rows.date.astype(str)).values
live["sym"] = rows.sym.values
j = live.set_index(["dt", "sym"]).join(long, rsuffix="_ours", how="inner")
val = []
for f in pf:
    a, b = j[f], j[f + "_ours"]
    m = a.notna() & b.notna()
    val.append(dict(feature=f, rows=int(m.sum()), correlation=round(float(np.corrcoef(a[m], b[m])[0, 1]), 4) if m.sum() > 2 else None,
                    median_abs_diff=float((a[m] - b[m]).abs().median()) if m.any() else None))
V = pd.DataFrame(val)
V.to_csv(OUT / "feature_validation.csv", index=False)
print(V.to_string(index=False))

# ------------------------------------------------------------------ 3. catalogue of all 62 production features
cat = []
for k, f in enumerate(feats):
    x = live[f]
    cat.append(dict(n=k + 1, feature=f, group=group_of(f), price_feature=f in pf, definition=DEF.get(f, ""),
                    missing_pct=round(100 * x.isna().mean(), 2), mean=x.mean(), std=x.std(), p01=x.quantile(0.01), p99=x.quantile(0.99)))
CAT = pd.DataFrame(cat)
CAT.round(5).to_csv(OUT / "feature_catalogue.csv", index=False)
print(CAT.groupby("group").size().rename("features"))

# ------------------------------------------------------------------ 4. LSTM sequence example
i0 = 0
ex = pd.DataFrame(SEQ[i0], columns=pf)
ex.insert(0, "day_offset", [f"t-{5 - k}" for k in range(5)])
ex.insert(0, "sym", rows.sym.iloc[i0])
ex.round(5).to_csv(OUT / "lstm_sequence_example.csv", index=False)
json.dump(dict(sequence_tensor_shape=list(SEQ.shape), meaning="stocks x 5 days x 24 price features (oldest -> newest)",
               static_inputs=len(feats) - len(pf)), open(OUT / "lstm_sequence_shape.json", "w"), indent=2)

# ------------------------------------------------------------------ 5. selection evidence
fi = pd.read_csv(ZOO / "lightgbm_feature_importance.csv", index_col=0).iloc[:, 0]
FI = pd.DataFrame({"gain": fi, "share_pct": 100 * fi / fi.sum()}).sort_values("gain", ascending=False)
FI["group"] = [group_of(n) for n in FI.index]
FI["rank"] = range(1, len(FI) + 1)
FI.round(3).to_csv(OUT / "feature_importance.csv")
G = FI.groupby("group").agg(features=("gain", "size"), share_pct=("share_pct", "sum")).sort_values("share_pct", ascending=False)
G.round(2).to_csv(OUT / "group_importance.csv")
corr = live[pf].corr()
pairs = [(a, b, corr.loc[a, b]) for i, a in enumerate(pf) for b in pf[i + 1:] if abs(corr.loc[a, b]) > 0.9]
pd.DataFrame(pairs, columns=["feature_a", "feature_b", "correlation"]).round(3).to_csv(OUT / "redundant_pairs.csv", index=False)

fig, ax = plt.subplots(figsize=(9, 7.5))
im = ax.imshow(corr.to_numpy(), cmap="BrBG", vmin=-1, vmax=1)
ax.set_xticks(range(len(pf))); ax.set_xticklabels(pf, rotation=90, fontsize=8)
ax.set_yticks(range(len(pf))); ax.set_yticklabels(pf, fontsize=8); ax.grid(False)
fig.colorbar(im, ax=ax, shrink=0.75); ax.set_title("Correlation of the 24 price features")
save(fig, OUT / "fig_feature_correlation.png")

fig, ax = plt.subplots(figsize=(8, 3.8))
ax.barh(G.index[::-1], G.share_pct[::-1], color=PAL["sage"])
for y, v in enumerate(G.share_pct[::-1]):
    ax.text(v + 0.5, y, f"{v:.1f}%", va="center")
ax.set_xlabel("share of LightGBM gain (%)"); ax.set_title("Feature importance by group")
save(fig, OUT / "fig_group_importance.png")
print(f"redundant pairs |rho|>0.9: {len(pairs)}; done in {time.time() - t0:.0f}s -> {OUT}")
