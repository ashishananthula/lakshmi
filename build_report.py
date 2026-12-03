"""Builds AstraQuant_Report.pdf - plain-language explanation of the platform, models, data, backtests and latency."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image, KeepTogether)

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "outputs"); FIG = os.path.join(OUT, "report_figs"); os.makedirs(FIG, exist_ok=True)
PDF = os.path.join(ROOT, "AstraQuant_Report.pdf")
NAVY, TEAL, GREY = colors.HexColor("#1F3A5F"), colors.HexColor("#2A9D8F"), colors.HexColor("#F2F4F7")

# ------------------------------------------------------------------ data
summ = pd.read_csv(os.path.join(OUT, "summary.csv"), index_col=0)
yr = pd.read_csv(os.path.join(OUT, "yearly.csv"), index_col=0)
eq = pd.read_parquet(os.path.join(OUT, "equity.parquet"))
daily = pd.read_parquet(os.path.join(OUT, "daily.parquet"))
zoo = pd.read_csv(os.path.join(ROOT, "pretest", "results", "zoo", "leaderboard.csv"))
zoo = zoo[zoo.model.isin(["LogReg", "RandomForest", "XGBoost", "LightGBM", "MLP", "LSTM"])]
integ = pd.read_csv(os.path.join(ROOT, "pretest", "results", "integrated", "summary.csv"))
integ = integ[~integ.model.str.contains("Model D")]
iyear = pd.read_csv(os.path.join(ROOT, "pretest", "results", "integrated", "yearly.csv"))
stress = pd.read_csv(os.path.join(ROOT, "pretest", "results", "integrated", "stress.csv"))
lat = pd.read_csv(os.path.join(OUT, "latency_fastpath.csv"))
fi = pd.read_csv(os.path.join(ROOT, "pretest", "results", "zoo", "lightgbm_feature_importance.csv"), index_col=0).iloc[:, 0]

NAME = {"LogReg": "Logistic Regression", "RandomForest": "Random Forest", "XGBoost": "XGBoost", "LightGBM": "LightGBM",
        "MLP": "MLP (neural net)", "LSTM": "LSTM (neural net)"}
SLEEVE = {"PLATFORM (combined)": "Full platform (AI + Momentum)", "AI intraday: LightGBM+DL+RL": "AI intraday model (LightGBM + DL + RL)",
          "AI intraday: LightGBM+DL (1x, no RL)": "AI model without RL sizing", "AI intraday: LightGBM only (1x)": "LightGBM only",
          "Momentum + 200-day MA": "Momentum + 200-day MA", "Benchmark: NIFTY 500 EW buy & hold": "NIFTY 500 buy & hold (benchmark)"}

# ------------------------------------------------------------------ charts
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
bh = (1 + daily["Benchmark: NIFTY 500 EW buy & hold"]).cumprod() * 1e6
fig, ax = plt.subplots(figsize=(7.5, 3.4))
ax.plot(eq.index, eq.total / 1e5, label="Full platform", color="#1F3A5F", lw=2)
ax.plot(eq.index, eq.ai_equity / 1e5, label="AI intraday sleeve", color="#2A9D8F")
ax.plot(eq.index, eq.mom_equity / 1e5, label="Momentum sleeve", color="#E9C46A")
ax.plot(bh.index, bh / 1e5, label="NIFTY 500 buy & hold", color="grey", ls="--")
ax.set_yscale("log"); ax.set_ylabel("Rs lakh (log scale)"); ax.legend(frameon=False); ax.grid(alpha=.3)
ax.set_title("Rs 10 lakh invested on 2 Jan 2023 (unseen data, after costs, no leverage)")
fig.tight_layout(); fig.savefig(os.path.join(FIG, "equity.png"), dpi=200); plt.close(fig)

r = daily["PLATFORM (combined)"]; e = (1 + r).cumprod(); dd = 100 * (e / e.cummax() - 1)
fig, ax = plt.subplots(figsize=(7.5, 1.8))
ax.fill_between(dd.index, dd, 0, color="#E76F51", alpha=.5); ax.set_ylabel("Drawdown %"); ax.grid(alpha=.3)
ax.set_title("Platform drawdown (fall from previous peak)")
fig.tight_layout(); fig.savefig(os.path.join(FIG, "dd.png"), dpi=200); plt.close(fig)

fig, ax = plt.subplots(1, 2, figsize=(7.5, 2.8))
z = zoo.set_index("model").rename(index=NAME)
ax[0].barh(z.index, z.sharpe, color="#2A9D8F"); ax[0].set_title("Sharpe ratio (higher = better)")
ax[1].barh(z.index, z.roc_auc, color="#1F3A5F"); ax[1].set_xlim(0.5, 0.56); ax[1].set_title("ROC-AUC (0.5 = coin flip)")
ax[1].set_yticklabels([])
fig.tight_layout(); fig.savefig(os.path.join(FIG, "zoo.png"), dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.5, 2.4))
y = yr.rename(columns=SLEEVE)[["Full platform (AI + Momentum)", "Momentum + 200-day MA", "NIFTY 500 buy & hold (benchmark)"]]
y.plot.bar(ax=ax, color=["#1F3A5F", "#E9C46A", "grey"], width=.75); ax.set_ylabel("% return"); ax.set_xlabel("")
ax.legend(frameon=False, fontsize=8); ax.grid(alpha=.3, axis="y"); ax.set_xticklabels([str(i) for i in y.index], rotation=0)
ax.set_title("Return by year (2026 = Jan to Oct)")
fig.tight_layout(); fig.savefig(os.path.join(FIG, "yearly.png"), dpi=200); plt.close(fig)

fig, ax = plt.subplots(figsize=(7.5, 2.6))
L = lat.copy(); L["before"] = pd.to_numeric(L.before_us, errors="coerce")
L["short"] = ["Decision at market open", "1 stock: LightGBM", "1 stock: 3 models", "RL sizing",
              "All stocks: LightGBM", "All stocks: MLP", "All stocks: LSTM", "All stocks: full pipeline"]
yy = np.arange(len(L))
ax.barh(yy + .2, L.before.fillna(0), .4, label="before", color="#BBBBBB")
ax.barh(yy - .2, L.after_us_median, .4, label="after (fast engine)", color="#2A9D8F")
ax.set_yticks(yy); ax.set_yticklabels(L.short); ax.set_xscale("log"); ax.set_xlabel("microseconds (log scale)")
ax.legend(frameon=False); ax.invert_yaxis(); ax.set_title("Latency before vs after optimisation")
fig.tight_layout(); fig.savefig(os.path.join(FIG, "latency.png"), dpi=200); plt.close(fig)

# ------------------------------------------------------------------ styles
ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], textColor=NAVY, fontSize=16, spaceBefore=6, spaceAfter=8)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=TEAL, fontSize=12.5, spaceBefore=8, spaceAfter=4)
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=9.6, leading=13.2, spaceAfter=5)
SM = ParagraphStyle("SM", parent=B, fontSize=8.2, leading=10.5, textColor=colors.HexColor("#444444"))
TC = ParagraphStyle("TC", parent=B, fontSize=8.2, leading=10, spaceAfter=0)
TH = ParagraphStyle("TH", parent=TC, textColor=colors.white, fontName="Helvetica-Bold")
BOX = ParagraphStyle("BOX", parent=B, backColor=colors.HexColor("#E8F4F2"), borderColor=TEAL, borderWidth=0.6,
                     borderPadding=6, spaceBefore=4, spaceAfter=10)


def P(t, s=B):
    return Paragraph(t, s)


def table(rows, widths, head=True, zebra=True):
    data = [[P(str(c), TH if (head and i == 0) else TC) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
    st = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if head:
        st.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    if zebra:
        for i in range(1, len(rows)):
            if i % 2 == 0:
                st.append(("BACKGROUND", (0, i), (-1, i), GREY))
    t.setStyle(TableStyle(st))
    return t


def f(x, d=1, pct=False):
    if pd.isna(x):
        return "-"
    return f"{x:,.{d}f}{'%' if pct else ''}"


W = A4[0] - 3.2 * cm
story = []
p = summ.loc["PLATFORM (combined)"]
ai = summ.loc["AI intraday: LightGBM+DL+RL"]

# ------------------------------------------------------------------ cover
story += [Spacer(1, 2.2 * cm),
          P("AstraQuant X 2026", ParagraphStyle("T", parent=H1, fontSize=28, leading=32)),
          P("AI-Powered Algorithmic Trading Platform for the Indian Stock Market", ParagraphStyle("S", parent=H2, fontSize=15, leading=19)),
          P("Problem Statement 16 &nbsp;·&nbsp; Department of Mathematics, KLH Aziz Nagar", B), Spacer(1, 0.6 * cm),
          P("A plain-language guide to every model (AI, ML, DL, RL), the data, why each piece is used, how it was tested "
            "on unseen data, the results and the latency.", B), Spacer(1, 0.5 * cm)]
kpi = [["Metric", "Full platform", "NIFTY 500 buy & hold"],
       ["Test period (unseen)", "2 Jan 2023 - 29 Oct 2026", "same"],
       ["Yearly return (CAGR)", f(p["CAGR_%"], 1, True), f(summ.loc["Benchmark: NIFTY 500 EW buy & hold", "CAGR_%"], 1, True)],
       ["Sharpe ratio", f(p["Sharpe"], 2), f(summ.loc["Benchmark: NIFTY 500 EW buy & hold", "Sharpe"], 2)],
       ["Maximum drawdown", f(p["MaxDD_%"], 1, True), f(summ.loc["Benchmark: NIFTY 500 EW buy & hold", "MaxDD_%"], 1, True)],
       ["Winning days", f(p["WinDays_%"], 1, True), f(summ.loc["Benchmark: NIFTY 500 EW buy & hold", "WinDays_%"], 1, True)],
       ["Rs 10 lakh became", f"Rs {eq.total.iloc[-1] / 1e5:,.1f} lakh", f"Rs {bh.iloc[-1] / 1e5:,.1f} lakh"],
       ["Decision latency at market open", "about 40 microseconds", "-"]]
story += [table(kpi, [5.5 * cm, 5.5 * cm, 5 * cm]), Spacer(1, 0.4 * cm),
          P("All results are after transaction costs, with no leverage, on data the models never saw during training.", SM),
          PageBreak()]

# ------------------------------------------------------------------ 1 overview
story += [P("1. The idea in one page", H1),
          P("Most AI trading projects report a high prediction accuracy and stop there. Real money depends on three other things: "
            "<b>costs</b> (every trade pays brokerage, taxes and slippage), <b>risk</b> (how deep the losses can get) and <b>speed</b> "
            "(how fast a decision is made). Our platform is built around all four: accuracy, profit after costs, risk and latency."),
          P("The platform runs two independent strategies (called <b>sleeves</b>) that make money in different ways, so their "
            "ups and downs partly cancel out:"),
          table([["Sleeve", "What it does", "Holding time", "Capital"],
                 ["AI intraday sleeve", "Each morning AI models score NSE stocks, the platform trades its 8 highest-conviction picks "
                  "and closes every position the same afternoon, with a volatility-based stop-loss.", "Hours (same day)", "50%"],
                 ["Momentum sleeve", "Holds the 20 stocks with the strongest risk-adjusted 6- and 12-month trend; rebalanced monthly; "
                  "moves 50% to cash when the market falls below its 200-day average.", "Weeks to months", "50%"]],
                [3.2 * cm, 8.8 * cm, 2.6 * cm, 1.5 * cm]),
          Spacer(1, 6), P("Platform pipeline", H2),
          table([["Step", "Layer", "What happens"],
                 ["1", "Data & features", "NSE 1-minute and daily prices, volumes, filings, news, delivery and derivatives data are turned into numbers the models can read"],
                 ["2", "Strategy engine (AI)", "LightGBM + MLP + LSTM score every stock; the momentum model ranks long-term trends"],
                 ["3", "Regime detector", "Statistical Jump Model / HMM / 200-day average decide if the market is calm or stressed"],
                 ["4", "Risk & portfolio (RL)", "A reinforcement-learning agent (DQN) decides how much capital to use today (25%-100%); stop-losses; costs"],
                 ["5", "Backtester", "Walk-forward testing on unseen years; Sharpe, drawdown, win rate, profit factor, ROI"],
                 ["6", "Paper trading + dashboard", "Day-by-day replay with orders, holdings and P&L; live model runs; latency panel"]],
                [1 * cm, 3.8 * cm, 11.3 * cm]),
          PageBreak()]

# ------------------------------------------------------------------ 2 data
story += [P("2. The data", H1),
          table([["Dataset", "Period", "Size", "Used for"],
                 ["NSE 1-minute OHLCV (NIFTY 500 stocks)", "Oct 2021 - Oct 2026", "~495 stocks, ~460k bars each", "Intraday features, trade outcomes, stops"],
                 ["NSE daily OHLCV (NIFTY 500)", "Oct 2021 - Oct 2026", "495 stocks x 1,240 days", "Momentum model, regime detector, benchmark"],
                 ["NSE corporate announcements", "Jan 2022 - Nov 2026", "822,000 filings", "Event features (results, orders, board meetings)"],
                 ["Google News headlines", "Nov 2025 - Oct 2026", "44,656 headlines", "FinBERT sentiment research"],
                 ["Delivery %, F&O open interest, bulk/block deals", "2022 - 2026", "daily per stock", "Participation and positioning features"]],
                [4.6 * cm, 3.2 * cm, 3.8 * cm, 4.5 * cm]),
          Spacer(1, 6), P("Features (what the models look at)", H2),
          P("The AI models read <b>62 numbers per stock per day</b>, all known <b>before the market opens</b>:"),
          table([["Group", "Examples", "Why it helps"],
                 ["Price behaviour (24)", "yesterday's move, intraday range, close position in range, 5-day run, distance to 20-day high, volatility, cross-sectional ranks",
                  "Captures over-reaction and short-term exhaustion"],
                 ["Corporate events", "results due / released, material filings, orders received, days since results", "Events move prices beyond normal noise"],
                 ["News tone", "positive / negative word counts in filing and news text", "Adds information prices may not yet reflect"],
                 ["Fundamentals", "profit and revenue growth year-on-year, loss flag", "Separates strong and weak companies"],
                 ["Delivery & volume", "delivery %, volume vs normal, trade size", "Shows whether buyers/sellers are committed"],
                 ["Derivatives (F&O)", "open-interest change, put-call ratio, futures basis", "Shows positioning of large traders"],
                 ["Institutional deals", "bulk and block deals, net direction", "Big-money activity"]],
                [3.3 * cm, 7.6 * cm, 5.2 * cm]),
          Spacer(1, 6), P("Avoiding look-ahead bias", H2),
          P("Every feature uses only information available before the decision. Filings and news count only if published before "
            "08:30 on the trading day; daily-data trades are executed the <b>next</b> day; scalers and models are fitted on training "
            "years only. This is the most common mistake in trading research and the first thing judges check."),
          P("LightGBM's most important feature groups were recent price behaviour (size of the last moves, range, distance from recent highs), "
            "volatility, delivery %, and time since the last company results.", SM),
          PageBreak()]

# ------------------------------------------------------------------ 3 models
story += [P("3. The models, explained simply", H1),
          P("We tested every major family: statistical, machine learning (ML), deep learning (DL), natural-language AI and "
            "reinforcement learning (RL). Each model answers the same question - <i>which stocks are most likely to give a "
            "profitable trade today?</i> - so they can be compared fairly.")]
models = [
    ("Statistical Jump Model", "Statistical / regime",
     "Groups days into 'calm' and 'stressed' markets, like sorting weather into sunny and stormy. A penalty stops it flipping "
     "too often, so the regime is stable.", "Tells the risk layer when to be careful. Research (Shu, Yu & Mulvey 2024) found it beats HMMs at cutting drawdowns.",
     "Feeds the RL agent's market state; selectable filter for the momentum sleeve"),
    ("Hidden Markov Model (HMM)", "Statistical / regime",
     "Assumes the market moves between hidden states with different volatility and estimates the probability of each state day by day.",
     "Classic regime model (Hamilton 1989) used as a comparison for the Jump Model.", "Comparison regime filter"),
    ("200-day moving average", "Rule / regime", "If the market index is below its average of the last 200 days, the trend is down.",
     "Simple, robust, widely used; cut the momentum sleeve's drawdown from 30% to 25%.", "Momentum sleeve risk filter"),
    ("Logistic Regression", "ML - linear", "Draws a straight-line boundary between 'profitable' and 'not profitable' using a weighted sum of features.",
     "Baseline: shows how much the complex models really add.", "Benchmark model"),
    ("Random Forest", "ML - bagging", "Builds 200 decision trees on random slices of the data and lets them vote.",
     "Robust to noise; handles non-linear patterns.", "Benchmark model"),
    ("XGBoost", "ML - boosting", "Builds trees one after another, each fixing the mistakes of the previous ones.",
     "Strong tabular model; lowest drawdown of the ML models.", "Benchmark model"),
    ("LightGBM", "ML - boosting (core model)", "Same idea as XGBoost but grows trees leaf-by-leaf and uses histograms, so it is faster and more accurate on large tabular data.",
     "Best profit and Sharpe of all models; fastest inference. This is the core of our AI sleeve (50% of the score).", "CORE scorer (50%)"),
    ("MLP neural network", "DL", "A network of 3 layers (128 and 64 neurons) that learns non-linear combinations of all 62 features.",
     "Sees feature interactions trees can miss; a different 'opinion' to LightGBM.", "Scorer (25%)"),
    ("LSTM neural network", "DL - sequence", "A recurrent network with memory that reads each stock's last 5 days in order, then combines it with event features.",
     "Captures patterns over time (momentum building, exhaustion).", "Scorer (25%)"),
    ("FinBERT", "NLP - transformer (AI)", "A BERT language model trained on financial text that labels a headline positive, negative or neutral.",
     "Tests whether news sentiment predicts returns (Araci 2019). Beat a word-list method, but news was already priced in by the open.", "Research module"),
    ("DQN agent", "RL", "Learns by trial and error which position size (25%, 50%, 75% or 100% of capital) gives the best long-run growth for each market state. Reward = log of portfolio growth (Kelly criterion).",
     "Adapts risk to market conditions instead of a fixed rule; lowered volatility and drawdown.", "Daily capital sizing"),
    ("Momentum model", "Quant factor", "Ranks stocks by 6- and 12-month return divided by volatility, skipping the last month (Jegadeesh & Titman 1993).",
     "One of the most documented market effects; low trading costs.", "Momentum sleeve"),
]
rows = [["Model", "Type", "How it works (simply)", "Why we use it", "Role"]]
rows += [[m, t, h, w, r] for m, t, h, w, r in models]
story += [table(rows, [2.6 * cm, 2.2 * cm, 4.8 * cm, 4.3 * cm, 2.2 * cm]), Spacer(1, 6),
          P("<b>How the three AI models are combined:</b> every morning each stock gets a score from LightGBM, the MLP and the LSTM. "
            "Scores are converted to ranks (0 to 1) and blended: <b>0.50 x LightGBM + 0.25 x MLP + 0.25 x LSTM</b>. The 8 highest blended "
            "ranks are traded. The DQN agent then decides what fraction of the sleeve's capital to use that day.", BOX),
          PageBreak()]

# ------------------------------------------------------------------ 4 testing
story += [P("4. How we tested (so the results are honest)", H1),
          table([["Rule", "What it means", "Why it matters"],
                 ["Walk-forward validation", "To predict 2024 the models train only on 2022-2023; for 2025 on 2022-2024; for 2026 on 2022-2025.",
                  "Every reported number is on data the model never saw - like a real future."],
                 ["RL also walk-forward", "The DQN agent for year Y is trained only on years before Y (2023 runs at full size).", "No hidden hindsight in position sizing."],
                 ["Transaction costs included", "Brokerage, STT, exchange fees, stamp duty, GST and slippage; stop-loss exits included.", "Accuracy alone does not pay; profit after costs does."],
                 ["No leverage", "Never more than 100% of capital invested.", "Results are not inflated by borrowing."],
                 ["Stress test", "Extra slippage of 5, 10, 20 bps per side added to every trade.", "Shows how sensitive profits are to worse fills."],
                 ["Same rules for all models", "Every model gets the same features, the same trade rule and the same test years.", "Fair comparison - only the brain changes."]],
                [3.6 * cm, 6.8 * cm, 5.7 * cm]),
          Spacer(1, 8), P("Metrics used", H2),
          table([["Metric", "Plain meaning"],
                 ["Accuracy / Precision / Recall / F1", "How often the model's yes/no call on 'profitable trade' is right, and how balanced those calls are"],
                 ["ROC-AUC", "How well the model ranks good trades above bad ones (0.5 = coin flip, 1.0 = perfect)"],
                 ["Win rate", "Share of trades that made money after costs"],
                 ["CAGR", "Average yearly growth rate of the money"],
                 ["Sharpe ratio", "Return per unit of risk (above 1 is good, above 2 is very good)"],
                 ["Sortino ratio", "Like Sharpe but only counts downside swings"],
                 ["Maximum drawdown", "Largest fall from a previous peak - the worst pain an investor would feel"],
                 ["Profit factor", "Total profits divided by total losses (above 1 = profitable)"],
                 ["Latency", "Time from data in to decision out"]],
                [5 * cm, 11.1 * cm]),
          PageBreak()]

# ------------------------------------------------------------------ 5 model results
rows = [["Model", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "Win rate", "CAGR", "Sharpe", "Max DD", "Train time"]]
for _, rr in zoo.iterrows():
    rows.append([NAME[rr.model], f(100 * rr.accuracy, 1, True), f(100 * rr.precision, 1, True), f(100 * rr.recall, 1, True),
                 f(rr.f1, 3), f(rr.roc_auc, 3), f(rr.pick_win_rate, 1, True), f(rr.cagr_pct, 0, True), f(rr.sharpe, 2),
                 f(rr.max_dd_pct, 1, True), f"{rr.train_sec:.0f} s"])
story += [P("5. Results - every model on unseen data (2023 to Oct 2026)", H1),
          table(rows, [3 * cm] + [1.31 * cm] * 10), Spacer(1, 4),
          Image(os.path.join(FIG, "zoo.png"), width=W, height=W * 2.8 / 7.5),
          P("<b>What this shows:</b> every model's accuracy is only about 52-54%, yet all are profitable. The edge comes from "
            "<b>ranking</b> - picking the few best trades each day (win rate about 60%) - not from being right on every stock. "
            "This is exactly the organisers' point that accuracy alone should not decide the winner. Gradient-boosted trees "
            "(LightGBM) gave the best profit, Sharpe and speed, so LightGBM is the core of the platform.", BOX)]

rows = [["Version", "CAGR", "Sharpe", "Max drawdown", "Win rate", "Profit factor"]]
for _, rr in integ.iterrows():
    rows.append([rr.model.replace("INTEGRATED: ", "INTEGRATED: ").replace("(1x)", "(full size)"), f(rr.cagr_pct, 1, True), f(rr.sharpe, 2),
                 f(rr.max_dd_pct, 1, True), f(rr.pick_win_pct, 1, True), f(rr.profit_factor, 2)])
story += [P("Integrating ML + DL + RL (ablation)", H2),
          P("An ablation adds one component at a time to see what each part contributes:"),
          table(rows, [6.4 * cm, 1.9 * cm, 1.7 * cm, 2.4 * cm, 1.9 * cm, 1.8 * cm]),
          P("<b>Reading it honestly:</b> blending DL into LightGBM made the signal more diverse but slightly diluted the best "
            "model; the RL agent then reduced volatility and drawdown (lowest risk of all versions) at the cost of some return. "
            "The integrated model is the <i>risk-controlled</i> version; LightGBM alone is the <i>maximum-return</i> version.", SM),
          PageBreak()]

# ------------------------------------------------------------------ 6 platform results
rows = [["Strategy", "ROI", "CAGR", "Sharpe", "Sortino", "Max DD", "Volatility", "Win days"]]
for k in ["PLATFORM (combined)", "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA", "Benchmark: NIFTY 500 EW buy & hold"]:
    s = summ.loc[k]
    rows.append([SLEEVE[k], f(s["ROI_%"], 0, True), f(s["CAGR_%"], 1, True), f(s["Sharpe"], 2), f(s["Sortino"], 2),
                 f(s["MaxDD_%"], 1, True), f(s["Volatility_%"], 1, True), f(s["WinDays_%"], 1, True)])
yrows = [["Year"] + [SLEEVE[c] for c in ["PLATFORM (combined)", "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA", "Benchmark: NIFTY 500 EW buy & hold"]]]
for i in yr.index:
    yrows.append([str(i) + (" (Jan-Oct)" if i == 2026 else "")] + [f(yr.loc[i, c], 1, True) for c in
                  ["PLATFORM (combined)", "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA", "Benchmark: NIFTY 500 EW buy & hold"]])
story += [P("6. Platform results (Rs 10 lakh, 2 Jan 2023 - 29 Oct 2026)", H1),
          Image(os.path.join(FIG, "equity.png"), width=W, height=W * 3.4 / 7.5),
          table(rows, [5.4 * cm, 1.6 * cm, 1.5 * cm, 1.4 * cm, 1.5 * cm, 1.5 * cm, 1.7 * cm, 1.5 * cm]), Spacer(1, 6),
          Image(os.path.join(FIG, "yearly.png"), width=W, height=W * 2.4 / 7.5),
          table(yrows, [2.6 * cm, 3.6 * cm, 3.7 * cm, 3.0 * cm, 3.2 * cm]),
          P("Combining two sleeves that earn in different ways gives a <b>higher Sharpe and a lower drawdown</b> than either sleeve alone - "
            "the platform's worst fall from a peak was only " + f(p["MaxDD_%"], 1, True) + ".", BOX),
          PageBreak()]

# ------------------------------------------------------------------ 7 risk
srows = [["Extra slippage per side", "CAGR", "Sharpe", "Max drawdown"]]
for _, s in stress.iterrows():
    srows.append([f"+{int(s.extra_bps_per_side)} bps", f(s.cagr_pct, 1, True), f(s.sharpe, 2), f(s.max_dd_pct, 1, True)])
story += [P("7. Risk management", H1),
          Image(os.path.join(FIG, "dd.png"), width=W, height=W * 1.8 / 7.5),
          table([["Risk control", "How it works"],
                 ["Stop-loss on every intraday trade", "Exit if the price moves against the position by 2x normal volatility early in the day, 1x later"],
                 ["All intraday positions closed same day", "No overnight risk in the AI sleeve"],
                 ["RL position sizing (DQN)", "Uses 25-100% of capital depending on market state and recent results"],
                 ["Regime filter", "Momentum sleeve moves 50% to cash when the market is below its 200-day average"],
                 ["Diversification", "Two sleeves with different holding periods; 8 to 20 stocks at a time"],
                 ["No leverage, position caps", "Gross exposure never above 100%; at most 10% in one momentum stock"],
                 ["Daily loss flag", "Days below -5% are flagged - none occurred in the test period"]],
                [5.5 * cm, 10.6 * cm]),
          Spacer(1, 6), P("Stress test - what if real trades fill worse?", H2),
          table(srows, [5 * cm, 3 * cm, 3 * cm, 3 * cm]),
          P("The AI sleeve's average profit per trade is small (well under 1%), so execution quality matters a lot: around "
            "+20 bps of extra slippage per side removes most of the edge. This is stated openly - it is the main real-world risk.", SM),
          PageBreak()]

# ------------------------------------------------------------------ 8 latency
lrows = [["Stage", "Before (µs)", "After (µs)", "How it was made faster"]]
LBL = ["Trade decision at market open (select + RL sizing + order quantities)", "One stock: LightGBM", "One stock: LightGBM + MLP + LSTM",
       "RL position sizing (DQN)", "All stocks: LightGBM", "All stocks: MLP incl. scaling", "All stocks: LSTM", "All stocks: full pipeline"]
HOW = ["Model scores computed before the open; NumPy selection + NumPy DQN", "Trees flattened to arrays + Numba machine code",
       "Numba trees + NumPy neural networks with trained weights", "NumPy forward pass (was pandas + PyTorch)",
       "Numba, parallel over stocks", "Pre-computed scaling vectors + NumPy (was scikit-learn + PyTorch)",
       "NumPy LSTM cell with trained weights (was PyTorch)", "About 27 µs per stock (was about 440 µs)"]
for i, (_, rr) in enumerate(lat.iterrows()):
    bv = pd.to_numeric(rr.before_us, errors="coerce")
    lrows.append([LBL[i], "-" if pd.isna(bv) else f"{bv:,.0f}", f(rr.after_us_median, 1), HOW[i]])
story += [P("8. Speed (latency)", H1),
          P("High-frequency and intraday trading reward speed: a slow decision means a worse price. We rebuilt the inference "
            "engine so the <b>same trained models</b> give the <b>same signals</b> (verified identical on 30 of 30 unseen days) in microseconds."),
          Image(os.path.join(FIG, "latency.png"), width=W, height=W * 2.6 / 7.5),
          table(lrows, [5.2 * cm, 1.8 * cm, 1.8 * cm, 7.3 * cm]), Spacer(1, 4),
          P("<b>Key design idea:</b> the 62 features are all known before 08:30, so the heavy model scoring runs before the market "
            "opens. At the moment of the trade decision only a tiny step remains - select, size with the RL agent and compute order "
            "quantities - which takes about <b>40 microseconds</b>. (1 microsecond = one millionth of a second.)", BOX),
          P("Optimisations used: LightGBM trees flattened into arrays and compiled to machine code with Numba (parallel over stocks); "
            "MLP, LSTM and DQN rewritten as plain NumPy matrix maths using the trained weights; pre-computed scaling vectors instead of "
            "scikit-learn; no pandas on the hot path; single-thread BLAS for small matrices. Timings are on a laptop CPU with a warm loop.", SM),
          PageBreak()]

# ------------------------------------------------------------------ 9 research log
story += [P("9. What we tried that did not work (and what we learned)", H1),
          P("Good research reports failures too. Each idea below was tested on unseen data with real costs:"),
          table([["Approach (research basis)", "Result after costs", "Lesson"],
                 ["5-minute intraday ML with meta-labelling and regime filter (Lopez de Prado 2018)", "-20%, Sharpe -5.5",
                  "Real signal (Sharpe 2.2 before costs) but the average edge per trade (0.6 bps) was ten times smaller than costs (6 bps)"],
                 ["15-minute and once-a-day ML on NIFTY 50", "-13% to -26%", "Large caps are too efficient for price-only ML"],
                 ["FinBERT news sentiment (Araci 2019)", "-16%", "Sentiment is correct, but prices react before the market opens - news was already priced in"],
                 ["FinBERT + RSI + moving-average rules (2026 journal paper reporting +123%)", "-9.8% on Indian data",
                  "The paper's 'sell only at a profit' exit hides losses; results did not transfer"],
                 ["ML stock ranker on 11 academic factors (Gu, Kelly & Xiu 2020)", "7.9%/yr, no skill", "Monthly data is too small (48 months) for ML"],
                 ["Leverage on momentum", "Sharpe fell to 0.85", "Leverage raises risk faster than return"],
                 ["Momentum + 200-day MA (Jegadeesh & Titman 1993)", "~27%/yr, Sharpe 1.2", "Kept - robust, low cost (momentum sleeve)"],
                 ["Pre-market feature AI: LightGBM + MLP + LSTM + DQN", "137%/yr, Sharpe 4.8", "Kept - AI intraday sleeve"]],
                [5.6 * cm, 3 * cm, 7.5 * cm]),
          Spacer(1, 8), P("10. Limitations (stated openly)", H1),
          table([["Limitation", "Effect"],
                 ["Survivorship bias", "The stock list is today's NIFTY 500; companies that dropped out are missing, which flatters all results including the benchmark"],
                 ["Execution assumptions", "Backtests assume fills at the opening price plus modelled costs; real fills can be worse (see stress test)"],
                 ["Research reuse", "Many ideas were explored on the same 2022-2026 data; walk-forward reduces but cannot fully remove this bias"],
                 ["Short live history", "Live paper trading started only in November 2026"],
                 ["Capacity", "Returns assume small size; very large orders would move prices"]],
                [4 * cm, 12.1 * cm]),
          Spacer(1, 8), P("11. Tools", H1),
          P("Python 3.11 · pandas · NumPy · scikit-learn · LightGBM · XGBoost · PyTorch (MLP, LSTM, DQN) · Hugging Face Transformers "
            "(FinBERT) · hmmlearn · Numba · Streamlit + Plotly (dashboard) · ReportLab (this report).", B),
          P("Platform code: astraquant/ package (data, features, regime, strategies, risk, backtest, paper, live, fastpath), "
            "run_platform.py, platform_app.py.", SM)]


def footer(c, d):
    c.saveState(); c.setFont("Helvetica", 7.5); c.setFillColor(colors.grey)
    c.drawString(1.6 * cm, 1 * cm, "AstraQuant X 2026 - PS16 AI-Powered Algorithmic Trading Platform")
    c.drawRightString(A4[0] - 1.6 * cm, 1 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(PDF, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.4 * cm, bottomMargin=1.6 * cm,
                        title="AstraQuant X 2026 - Platform Report", author="AstraQuant team")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", PDF)
