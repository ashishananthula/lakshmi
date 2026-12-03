# Figures for the Review 3 deck (Lotus palette). Reads saved backtest outputs only.
import pandas as pd, numpy as np, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates
from pathlib import Path
R = Path(__file__).resolve().parent.parent; OUT = Path(__file__).resolve().parent / "r3_figs"
P = dict(bg="#F7F0E6", navy="#24403B", teal="#4F7466", gold="#A8823F", red="#B0553F", muted="#6B6457", line="#DCCDB3", sand="#EFE4D3")
plt.rcParams.update({"font.family": "Calibri", "font.size": 13, "axes.edgecolor": P["line"], "axes.labelcolor": P["muted"],
    "xtick.color": P["muted"], "ytick.color": P["muted"], "figure.facecolor": P["bg"], "axes.facecolor": P["bg"],
    "axes.spines.top": False, "axes.spines.right": False})
d = pd.read_parquet(R / "outputs" / "daily.parquet")
cols = {"PLATFORM (combined)": ("Lakshmi platform", P["navy"], 2.8), "AI intraday: LightGBM+DL+RL": ("AI model (LightGBM + DL + RL)", P["teal"], 1.8),
        "Momentum + 200-day MA": ("Momentum rule", P["gold"], 1.8), "Benchmark: NIFTY 500 EW buy & hold": ("Benchmark: NIFTY 500 buy & hold", P["red"], 1.8)}
eq = (1 + d[list(cols)]).cumprod() * 10.0  # Rs lakh, start 10
fig, ax = plt.subplots(figsize=(8.6, 4.5), dpi=200)
for c, (lab, col, lw) in cols.items():
    ax.plot(eq.index, eq[c], color=col, lw=lw, label=f"{lab}  →  ₹{eq[c].iloc[-1]:,.0f} L")
ax.set_yscale("log"); ax.set_yticks([10, 20, 50, 100, 200]); ax.set_yticklabels(["₹10 L", "₹20 L", "₹50 L", "₹1 Cr", "₹2 Cr"])
ax.grid(axis="y", color=P["line"], lw=0.6); ax.legend(frameon=False, loc="upper left", fontsize=12.5)
ax.set_title("Growth of ₹10 lakh, after all costs (log scale, 943 unseen trading days)", color=P["navy"], fontsize=14, fontweight="bold", loc="left")
fig.tight_layout(); fig.savefig(OUT / "equity.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.6, 3.3), dpi=200)
for c in ["Benchmark: NIFTY 500 EW buy & hold", "PLATFORM (combined)"]:
    e = (1 + d[c]).cumprod(); dd = (e / e.cummax() - 1) * 100
    lab, col, lw = cols[c]; bench = "Bench" in c
    ax.fill_between(dd.index, dd, 0, color=col, alpha=0.22 if bench else 0.9, lw=0, zorder=1 if bench else 3)
    ax.plot(dd.index, dd, color=col, lw=0.9 if bench else 0.6, zorder=2 if bench else 4, label=f"{lab.replace('Benchmark: ', '')} (worst {dd.min():.1f}%)")
ax.set_ylabel("Drawdown %"); ax.grid(axis="y", color=P["line"], lw=0.6)
ax.xaxis.set_major_locator(matplotlib.dates.YearLocator()); ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.2), ncol=2, fontsize=12)
fig.tight_layout(); fig.savefig(OUT / "drawdown.png"); plt.close(fig)

cm = json.load(open(R / "review2/05_model_training_testing_optimization/outputs/confusion_matrices.json"))
fig, axs = plt.subplots(1, 3, figsize=(8.4, 3.0), dpi=200)
for ax, m in zip(axs, ["LightGBM", "MLP", "LSTM"]):
    c = cm[m]; a = np.array([[c["true_neg"], c["false_pos"]], [c["false_neg"], c["true_pos"]]])
    ax.imshow(a, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("l", [P["sand"], P["teal"]]), vmin=25000, vmax=70000)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{a[i, j]:,}\n{a[i, j] / a.sum() * 100:.1f}%", ha="center", va="center", fontsize=12.5,
                    color="white" if a[i, j] > 52000 else P["navy"], fontweight="bold")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Pred. loss", "Pred. profit"]); ax.set_yticks([0, 1]); ax.set_yticklabels(["Actual loss", "Actual profit"], rotation=90, va="center")
    ax.set_title(m, color=P["navy"], fontsize=14, fontweight="bold"); ax.tick_params(length=0)
    for s in ax.spines.values(): s.set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "confusion.png"); plt.close(fig)
m = pd.read_csv(R / "outputs" / "monthly_platform.csv"); mm = m.iloc[:, 1:13].to_numpy(float).ravel(); mm = mm[~np.isnan(mm)]
print("months", len(mm), "positive", int((mm > 0).sum()), "worst", mm.min().round(2), "best", mm.max().round(2))
print(eq.iloc[-1].round(1).to_dict())
r = d["PLATFORM (combined)"]; print("vol", r.std() * np.sqrt(252) * 100, "VaR95", np.percentile(r, 5) * 100, "worst", r.min() * 100)
