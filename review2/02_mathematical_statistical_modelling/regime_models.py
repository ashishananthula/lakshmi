"""Market-regime models: Statistical Jump Model, Gaussian HMM and the 200-day moving average.

Model input x_t (3 features of the equal-weight NIFTY 500 daily return r_t):
  fast trend   EWMA(r, halflife 5)      volatility   ln sqrt(EWMA(r^2, halflife 10))      slow trend   EWMA(r, halflife 20)
Jump Model:  min_{mu, s}  sum_t ||z_t - mu_{s_t}||^2 + lambda * sum_t 1[s_t != s_{t-1}]     (K = 2, lambda = 15)
HMM:         2-state Gaussian HMM (full covariance), decoded with a causal forward filter (no look-ahead)
Both are fitted on data before 2023-01-01 and then filtered day by day on 2023 -> Oct 2026 (out of sample).

Outputs -> outputs/: regime_stats.csv, regime_agreement.json, regime_daily.csv, fig_regimes.png
Run:  python review2/02_mathematical_statistical_modelling/regime_models.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import PAL, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from astraquant import data  # noqa: E402
from astraquant.regime import hmm_regime, jump_regime, ma200_regime  # noqa: E402

OUT = out_dir(__file__)
TRAIN_END = "2023-01-01"
P = data.load_daily()
close = P["close"]
cnt = close.notna().sum(axis=1)
close = close[cnt >= 0.5 * cnt.median()]
r = close.pct_change().mean(axis=1).iloc[1:]                 # equal-weight market return (simple)

R = pd.DataFrame({"ret": r, "jump_model": jump_regime(r, TRAIN_END), "hmm": hmm_regime(r, TRAIN_END), "ma200": ma200_regime(r)})
R.to_csv(OUT / "regime_daily.csv")
oos = R[R.index >= TRAIN_END]

rows = []
for m in ["jump_model", "hmm", "ma200"]:
    s = oos[m]
    switches = int((s.diff().abs() > 0).sum())
    for state, name in [(0, "normal"), (1, "stressed")]:
        x = oos.ret[s == state]
        rows.append(dict(model=m, state=name, days=len(x), share_pct=round(100 * len(x) / len(oos), 1),
                         ann_return_pct=round(100 * x.mean() * 252, 2), ann_vol_pct=round(100 * x.std() * np.sqrt(252), 2),
                         sharpe=round(x.mean() / x.std() * np.sqrt(252), 2) if x.std() > 0 else None,
                         switches=switches, avg_spell_days=round(len(oos) / max(switches, 1), 1)))
S = pd.DataFrame(rows)
S.to_csv(OUT / "regime_stats.csv", index=False)
print(S.to_string(index=False))
agree = {f"{a}_vs_{b}": round(float((oos[a] == oos[b]).mean()), 3) for a, b in [("jump_model", "hmm"), ("jump_model", "ma200"), ("hmm", "ma200")]}
json.dump(dict(agreement_share=agree, train_end=TRAIN_END, oos_days=len(oos),
               note="1 = stressed (high-volatility / falling) regime. Fitted before 2023, filtered causally afterwards."),
          open(OUT / "regime_agreement.json", "w"), indent=2)
print(agree)

fig, ax = plt.subplots(4, 1, figsize=(12, 7), sharex=True, gridspec_kw={"height_ratios": [2.2, 1, 1, 1]})
eq = (1 + R.ret).cumprod()
ax[0].plot(eq.index, eq, color=PAL["teal"], lw=1.4); ax[0].set_title("NIFTY 500 equal-weight index and detected stressed regimes")
ax[0].axvline(pd.Timestamp(TRAIN_END), color=PAL["gold"], ls="--", lw=1); ax[0].text(pd.Timestamp(TRAIN_END), eq.max(), "  out of sample →", color=PAL["gold"], va="top")
for a, m, lab in zip(ax[1:], ["jump_model", "hmm", "ma200"], ["Jump Model", "HMM", "200-day MA"]):
    a.fill_between(R.index, 0, R[m], step="post", color=PAL["red"], alpha=0.55)
    a.set_yticks([]); a.set_ylabel(lab, rotation=0, ha="right", va="center")
save(fig, OUT / "fig_regimes.png")
