"""
Model D v6 at 1x (NO leverage): minute-bar walk-forward replay, 2023 -> 29 Oct 2026.

Uses the model's own code and cached walk-forward scores READ-ONLY (kotakn modules are
imported, nothing is written there; outputs go to pretest/results/model_d_1x).
Same logic as kotakn/d13_D_years.py bar_trades(): trees retrained every quarter on earlier
data only, pool 30 -> gap-up filter -> top 8, 3x filing tilt x 6-sign vote, costs included.
Only change: money per day = 1x capital instead of 3x.
"""
import os, sys, json
sys.dont_write_bytecode = True
K = r"C:\Users\sreeu\OneDrive\Desktop\kotakn"
sys.path.insert(0, K)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results", "model_d_1x")
os.makedirs(OUT, exist_ok=True)
os.chdir(OUT)

import numpy as np, pandas as pd  # noqa: E402
import improve_model_d10 as d10, improve_model_d13 as r13  # noqa: E402
from d10_build import CACHE  # noqa: E402

N = d10.N
T, U, extra = r13.load()
W = pd.read_parquet(os.path.join(CACHE, "round13_wf.parquet"))
T = T.merge(W[W.src == "T"][["sym", "date", "s_bq", "s_lq"]], on=["sym", "date"], how="left")
U = U.merge(W[W.src == "U"][["sym", "date", "s_bq", "s_lq"]], on=["sym", "date"], how="left")
Ta, Tl, Uu = r13.prep_frames(T, U, "s_bq", "s_lq")
r13.vote([Ta, Tl, Uu], Ta, "s_lq", mode="quarterly")
days = np.sort(Ta.date.unique())
idx = pd.to_datetime(days.astype(str))

P = d10.pick_bars(Ta, "s_lq")
P = P.assign(wn=P["wv"] / P.groupby("date")["wv"].transform("mean"))
P["w_cap"] = P.wn / N                                   # fraction of capital in this stock at 1x
P["ret"] = P.r_v2 * P.w_cap
P[["date", "sym", "gap", "r_v2", "w_cap", "ret"]].to_csv("trades_1x.csv", index=False)
print("trades", len(P), "| avg trade net %.3f%% | median %.3f%% | win %.1f%% | max weight in one stock %.0f%% of capital"
      % (100 * P.r_v2.mean(), 100 * P.r_v2.median(), 100 * (P.r_v2 > 0).mean(), 100 * P.w_cap.max()))
print("avg capital deployed per day: %.0f%%" % (100 * P.groupby("date").w_cap.sum().reindex(days).fillna(0).mean()))


def stats(r):
    e = np.cumprod(1 + r); pk = np.maximum.accumulate(np.r_[1, e])[1:]
    n = len(r)
    return dict(days=n, simple_sum_pct=100 * r.sum(), compounded_pct=100 * (e[-1] - 1),
                cagr_pct=100 * (e[-1] ** (252 / n) - 1), ann_vol_pct=100 * r.std(ddof=1) * np.sqrt(252),
                sharpe=r.mean() / r.std(ddof=1) * np.sqrt(252), max_dd_pct=100 * ((pk - e) / pk).max(),
                win_days_pct=100 * (r[r != 0] > 0).mean(), worst_day_pct=100 * r.min(), best_day_pct=100 * r.max(),
                end_of_10k=10000 * e[-1])


def run(extra_slip=0.0, label="base"):
    """extra_slip = additional cost per side (fraction of traded value), on top of the model's own costs."""
    p = P.assign(ret=(P.r_v2 - 2 * extra_slip) * P.w_cap)
    r = pd.Series(p.groupby("date").ret.sum().reindex(days).fillna(0.0).to_numpy(), index=idx)
    rows = {str(y): stats(r[r.index.year == y].to_numpy()) for y in (2023, 2024, 2025, 2026)}
    rows["ALL 2023-Oct 2026"] = stats(r.to_numpy())
    R = pd.DataFrame(rows).T
    R.to_csv(f"yearly_{label}.csv")
    return r, R


pd.set_option("display.width", 250, "display.float_format", lambda x: f"{x:,.2f}")
r, R = run(0.0, "base")
print("\n=== Model D v6, 1x, costs as in the model's replay ===\n", R.to_string())
for s, lab in [(0.0005, "slip5bps"), (0.0010, "slip10bps"), (0.0020, "slip20bps")]:
    _, Rs = run(s, lab)
    print(f"\n=== + extra {s * 1e4:.0f} bps per side ===\n", Rs[["compounded_pct", "cagr_pct", "sharpe", "max_dd_pct", "end_of_10k"]].to_string())

m = r.groupby(r.index.to_period("M")).apply(lambda x: (1 + x).prod() - 1)
print("\nmonths: %d, positive %d, worst %.1f%%, best %.1f%%" % (len(m), (m > 0).sum(), 100 * m.min(), 100 * m.max()))
eq = (1 + r).cumprod()
pd.DataFrame({"ret": r, "equity": eq}).to_csv("daily_1x.csv")
try:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw=dict(height_ratios=[3, 1]))
    ax[0].semilogy(eq.index, eq * 10000); ax[0].set_ylabel("Rs (start 10,000, log scale)"); ax[0].grid(alpha=.3, which="both")
    dd = 1 - eq / eq.cummax(); ax[1].fill_between(dd.index, -100 * dd, 0, color="tab:red", alpha=.4); ax[1].set_ylabel("Drawdown %"); ax[1].grid(alpha=.3)
    fig.suptitle("Model D v6 at 1x (no leverage), bar replay, walk-forward, costs in"); fig.tight_layout(); fig.savefig("equity.png", dpi=120)
except Exception as ex:
    print("plot failed", ex)
