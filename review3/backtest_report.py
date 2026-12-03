"""Lakshmi - full 4-year backtest report for the jury.

Re-runs the platform backtest (AI intraday model + momentum rule, Rs 10 lakh, all costs included), then prints a detailed
report in the console and saves a PDF plus CSV files to review3/backtest_report/.

  python review3/backtest_report.py                 re-run backtest, full report (summary, years, months, day snapshots)
  python review3/backtest_report.py --year 2024     also print every trading day of 2024
  python review3/backtest_report.py --day 2025-03-12   snapshot of one day (all trades of that day)
  python review3/backtest_report.py --no-run        use the last saved backtest instead of re-running
"""
import contextlib, io, os, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
OUT = ROOT / "review3" / "backtest_report"
OUT.mkdir(parents=True, exist_ok=True)
SRC = ROOT / "outputs"
CAP = 1_000_000
args = sys.argv[1:]
ARG = lambda k: args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else None  # noqa: E731

# ---------------------------------------------------------------- console helpers
os.system("")  # enables ANSI colours in Windows Command Prompt
G, R, Y, B, D, X = "\033[92m", "\033[91m", "\033[93m", "\033[1m", "\033[2m", "\033[0m"
W = 100


def rule(ch="═"):
    print(ch * W)


def title(t, sub=None):
    print(); rule(); print(f"{B}  {t}{X}"); sub and print(f"{D}  {sub}{X}"); rule()


def pct(x, d=1, col=True):
    s = f"{x:+.{d}f}%"
    return (G if x > 0 else R if x < 0 else "") + s + X if col else s


def rs(x):
    a = abs(x)
    s = f"Rs {a / 1e7:,.2f} Cr" if a >= 1e7 else f"Rs {a / 1e5:,.2f} L" if a >= 1e5 else f"Rs {a:,.0f}"
    return ("-" if x < 0 else "") + s


def table(df, colour_cols=()):
    """Print a DataFrame with fixed-width columns; colour_cols get green/red by sign (values must be numeric %)."""
    cols = list(df.columns)
    txt = df.copy()
    for c in cols:
        txt[c] = [v if isinstance(v, str) else (f"{v:+.1f}%" if c in colour_cols else f"{v:,.2f}" if isinstance(v, float) else str(v)) for v in df[c]]
    w = {c: max(len(str(c)), *(len(v) for v in txt[c])) + 2 for c in cols}
    print("".join(f"{B}{str(c):>{w[c]}}{X}" if i else f"{B}{str(c):<{w[c]}}{X}" for i, c in enumerate(cols)))
    print("─" * sum(w.values()))
    for _, row in txt.iterrows():
        cells = []
        for i, c in enumerate(cols):
            v = row[c]; s = f"{v:>{w[c]}}" if i else f"{v:<{w[c]}}"
            if c in colour_cols and not isinstance(df.loc[_, c], str):
                n = df.loc[_, c]; s = (G if n > 0 else R if n < 0 else "") + s + X
            cells.append(s)
        print("".join(cells))


# ---------------------------------------------------------------- 1. run the backtest
t0 = time.time()
if "--no-run" not in args:
    print(f"{Y}Running the backtest: data → features → AI model (LightGBM + MLP + LSTM, RL sizing) + momentum rule → costs → paper broker ...{X}")
    import run_platform
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_platform.main()
    print(f"{G}Backtest finished in {time.time() - t0:.1f} s.{X}")
else:
    print(f"{Y}Using the last saved backtest (outputs/).{X}")

from astraquant.backtest import metrics  # noqa: E402

daily = pd.read_parquet(SRC / "daily.parquet")
eq = pd.read_parquet(SRC / "equity.parquet")
bl = pd.read_parquet(SRC / "blotter.parquet")
picks = pd.read_parquet(SRC / "ai_picks.parquet")
days = eq.index
r = eq.total.pct_change().fillna(eq.total.iloc[0] / CAP - 1)
bench = daily["Benchmark: NIFTY 500 EW buy & hold"].reindex(days).fillna(0)
r_ai = daily["AI intraday: LightGBM+DL+RL"].reindex(days).fillna(0)
r_mom = daily["Momentum + 200-day MA"].reindex(days).fillna(0)
regime = daily["mom_regime"].reindex(days).fillna(0).astype(int)
expo = daily["rl_exposure"].reindex(days)

# trade log (AI rows: entry at the open, closed the same day; momentum rows: monthly rebalance orders)
ai = bl[bl.sleeve == "AI intraday"].copy()
ai = ai.merge(picks.rename(columns={"dt": "date"})[["date", "sym", "score", "LightGBM", "MLP", "LSTM"]], on=["date", "sym"], how="left")
ai["net_pct"] = 100 * ai.pnl / ai.value
mom = bl[bl.sleeve == "Momentum"].copy()
trades = pd.concat([
    pd.DataFrame({"date": ai.date.dt.date, "sleeve": "AI intraday", "stock": ai.sym, "action": "INTRADAY", "qty": ai.qty, "price": ai.price,
                  "value_rs": ai.value.round(0), "net_pnl_rs": ai.pnl, "net_return_pct": ai.net_pct.round(3), "hybrid_score": ai.score.round(4),
                  "lightgbm": ai.LightGBM.round(5), "mlp": ai.MLP.round(4), "lstm": ai.LSTM.round(4)}),
    pd.DataFrame({"date": mom.date.dt.date, "sleeve": "Momentum", "stock": mom.sym, "action": mom.side, "qty": mom.qty, "price": mom.price,
                  "value_rs": mom.value.round(0)})], ignore_index=True).sort_values(["date", "sleeve", "stock"])
trades.to_csv(OUT / "all_trades.csv", index=False)


def yr_stats(y):
    m = days.year == y
    rr, bb = r[m], bench[m]
    k = metrics(rr, None, CAP); kb = metrics(bb, None, CAP)
    e = eq.total[m]; start = e.iloc[0] / (1 + rr.iloc[0])
    a = ai[ai.date.dt.year == y]
    return dict(Year=str(y) + (" (to " + days[m][-1].strftime("%d %b") + ")" if days[m][-1].month < 12 else ""), Days=int(m.sum()),
                Start=rs(start), End=rs(e.iloc[-1]), Profit=rs(e.iloc[-1] - start), Return=k["ROI_%"], CAGR=k["CAGR_%"], Sharpe=round(k["Sharpe"], 2),
                MaxDD=-k["MaxDD_%"], Vol=round(k["Volatility_%"], 1), BestDay=100 * rr.max(), WorstDay=100 * rr.min(),
                AITrades=len(a), WinRate=round(100 * (a.pnl > 0).mean(), 1), PF=round(a.pnl[a.pnl > 0].sum() / -a.pnl[a.pnl < 0].sum(), 2),
                Bench=kb["ROI_%"], BenchDD=-kb["MaxDD_%"])


YEARS = sorted(set(days.year))
YS = pd.DataFrame([yr_stats(y) for y in YEARS])
YS.to_csv(OUT / "yearly_results.csv", index=False)

# monthly
mon_rows = []
for p, idx in pd.Series(days, index=days).groupby(days.to_period("M")):
    m = days.to_period("M") == p
    e = eq[m]; prev = eq.total[days < idx.iloc[0]]
    start = prev.iloc[-1] if len(prev) else CAP
    pe = eq[days < idx.iloc[0]]
    ai_s = pe.ai_equity.iloc[-1] if len(pe) else CAP / 2; mo_s = pe.mom_equity.iloc[-1] if len(pe) else CAP / 2
    a = ai[ai.date.dt.to_period("M") == p]; mo = mom[mom.date.dt.to_period("M") == p]
    best = a.loc[a.pnl.idxmax()] if len(a) else None; worst = a.loc[a.pnl.idxmin()] if len(a) else None
    mon_rows.append(dict(Month=p.strftime("%b %Y"), Year=p.year, Days=int(m.sum()), Return=100 * (e.total.iloc[-1] / start - 1),
                         Bench=100 * ((1 + bench[m]).prod() - 1), Profit=e.total.iloc[-1] - start, AI_PnL=e.ai_equity.iloc[-1] - ai_s,
                         Mom_PnL=e.mom_equity.iloc[-1] - mo_s, AITrades=len(a), WinRate=100 * (a.pnl > 0).mean() if len(a) else np.nan,
                         Buys=int((mo.side == "BUY").sum()), Sells=int((mo.side == "SELL").sum()), StressDays=int(regime[m].sum()),
                         AvgExposure=100 * expo[m].mean(), Best=f"{best.sym} {rs(best.pnl)}" if best is not None else "-",
                         Worst=f"{worst.sym} {rs(worst.pnl)}" if worst is not None else "-", EndEquity=e.total.iloc[-1]))
MON = pd.DataFrame(mon_rows)
MON.round(2).to_csv(OUT / "monthly_results.csv", index=False)

DAY = pd.DataFrame({"equity": eq.total.round(0), "ai_equity": eq.ai_equity.round(0), "mom_equity": eq.mom_equity.round(0), "day_return_pct": (100 * r).round(3),
                    "benchmark_pct": (100 * bench).round(3), "ai_exposure_pct": (100 * expo).round(0), "market_stressed": regime,
                    "ai_trades": ai.groupby("date").size().reindex(days).fillna(0).astype(int),
                    "ai_pnl_rs": ai.groupby("date").pnl.sum().reindex(days).fillna(0).round(0),
                    "momentum_orders": mom.groupby("date").size().reindex(days).fillna(0).astype(int)})
DAY["ai_day_pnl_rs"] = eq.ai_equity.diff().fillna(eq.ai_equity.iloc[0] - CAP / 2).round(0)
DAY["mom_day_pnl_rs"] = eq.mom_equity.diff().fillna(eq.mom_equity.iloc[0] - CAP / 2).round(0)
DAY["drawdown_pct"] = (100 * (DAY.equity / DAY.equity.cummax() - 1)).round(2)
DAY.to_csv(OUT / "daily_results.csv", index_label="date")
K = metrics(r, None, CAP); KB = metrics(bench, None, CAP); KA = metrics(r_ai, None, CAP); KM = metrics(r_mom, None, CAP)


def snapshot(d, label=""):
    d = pd.Timestamp(d)
    if d not in days:
        later = days[days >= d]
        if not len(later):
            print(f"{R}{d.date()} is not in the backtest period.{X}"); return
        d = later[0]
    row = DAY.loc[d]; a = ai[ai.date == d].sort_values("score", ascending=False); mo = mom[mom.date == d]
    print(); print(f"{B}── Day snapshot: {d.strftime('%A %d %b %Y')}{('  ·  ' + label) if label else ''} {X}" + "─" * 30)
    print(f"  Account value  {rs(row.equity):>16}   Day return {pct(row.day_return_pct, 2)}   Benchmark {pct(row.benchmark_pct, 2)}   From peak {row.drawdown_pct:.1f}%")
    print(f"  Day P&L: AI sleeve {(G if row.ai_day_pnl_rs > 0 else R)}{rs(row.ai_day_pnl_rs)}{X} · momentum sleeve {(G if row.mom_day_pnl_rs > 0 else R)}{rs(row.mom_day_pnl_rs)}{X}")
    print(f"  AI capital used {row.ai_exposure_pct:.0f}% (RL agent)   Market regime: {'STRESSED (momentum half in cash)' if row.market_stressed else 'normal'}")
    if len(a):
        print(f"  {B}AI intraday trades ({len(a)}): entered at 09:15 open, closed the same day{X}")
        print(f"  {'#':>3} {'Stock':<12}{'Score':>7}{'Qty':>7}{'Price':>11}{'Capital':>12}{'Net P&L':>12}{'Net %':>9}")
        for i, t in enumerate(a.itertuples(), 1):
            c = G if t.pnl > 0 else R
            print(f"  {i:>3} {t.sym:<12}{t.score:>7.3f}{t.qty:>7,}{t.price:>11,.2f}{t.value:>12,.0f}{c}{t.pnl:>12,.0f}{t.net_pct:>8.2f}%{X}")
        print(f"      {'Total':<12}{'':>37}{(G if a.pnl.sum() > 0 else R)}{a.pnl.sum():>12,.0f}{X}   ({int((a.pnl > 0).sum())} of {len(a)} trades profitable)")
    else:
        print("  No AI trades this day.")
    if len(mo):
        print(f"  {B}Momentum rebalance orders ({len(mo)}):{X} " + ", ".join(f"{s.side} {s.sym} x{s.qty}" for s in mo.itertuples())[:400])


# ---------------------------------------------------------------- 2. console report
title("LAKSHMI · 4-YEAR BACKTEST REPORT", f"{days[0].strftime('%d %b %Y')} → {days[-1].strftime('%d %b %Y')} · {len(days)} trading days · "
      "starting capital Rs 10 lakh · 50% AI intraday model + 50% momentum rule · all Indian charges included")
ov = pd.DataFrame([
    dict(Strategy="Lakshmi platform", Final=rs(eq.total.iloc[-1]), Profit=rs(eq.total.iloc[-1] - CAP), ROI=K["ROI_%"], CAGR=K["CAGR_%"], Sharpe=round(K["Sharpe"], 2),
         Sortino=round(K["Sortino"], 2), MaxDD=-K["MaxDD_%"], Vol=f'{K["Volatility_%"]:.1f}%', WinDays=f'{K["WinDays_%"]:.1f}%'),
    dict(Strategy="  AI intraday model", Final=rs(CAP * (1 + KA["ROI_%"] / 100)), Profit=rs(CAP * KA["ROI_%"] / 100), ROI=KA["ROI_%"], CAGR=KA["CAGR_%"],
         Sharpe=round(KA["Sharpe"], 2), Sortino=round(KA["Sortino"], 2), MaxDD=-KA["MaxDD_%"], Vol=f'{KA["Volatility_%"]:.1f}%', WinDays=f'{KA["WinDays_%"]:.1f}%'),
    dict(Strategy="  Momentum rule", Final=rs(CAP * (1 + KM["ROI_%"] / 100)), Profit=rs(CAP * KM["ROI_%"] / 100), ROI=KM["ROI_%"], CAGR=KM["CAGR_%"],
         Sharpe=round(KM["Sharpe"], 2), Sortino=round(KM["Sortino"], 2), MaxDD=-KM["MaxDD_%"], Vol=f'{KM["Volatility_%"]:.1f}%', WinDays=f'{KM["WinDays_%"]:.1f}%'),
    dict(Strategy="Benchmark buy & hold", Final=rs(CAP * (1 + KB["ROI_%"] / 100)), Profit=rs(CAP * KB["ROI_%"] / 100), ROI=KB["ROI_%"], CAGR=KB["CAGR_%"],
         Sharpe=round(KB["Sharpe"], 2), Sortino=round(KB["Sortino"], 2), MaxDD=-KB["MaxDD_%"], Vol=f'{KB["Volatility_%"]:.1f}%', WinDays=f'{KB["WinDays_%"]:.1f}%')])
print(f"\n{B}1. WHOLE PERIOD (each sleeve shown as if it had the full Rs 10 lakh){X}\n")
table(ov, colour_cols=("ROI", "CAGR", "MaxDD"))
pf = ai.pnl[ai.pnl > 0].sum() / -ai.pnl[ai.pnl < 0].sum()
print(f"\n  AI trades: {len(ai):,} · profitable {100 * (ai.pnl > 0).mean():.1f}% · profit factor {pf:.2f} · average net return per trade {ai.net_pct.mean():+.2f}%"
      f" · momentum orders: {len(mom):,} at {mom.date.nunique()} rebalances")
print(f"  Months in profit: {(MON.Return > 0).sum()} of {len(MON)} · best month {MON.loc[MON.Return.idxmax(), 'Month']} {pct(MON.Return.max())}"
      f" · worst month {MON.loc[MON.Return.idxmin(), 'Month']} {pct(MON.Return.min())}")

print(f"\n{B}2. YEAR BY YEAR (platform){X}\n")
table(YS[["Year", "Start", "End", "Profit", "Return", "CAGR", "Sharpe", "MaxDD", "Vol", "WorstDay", "AITrades", "WinRate", "PF", "Bench", "BenchDD"]],
      colour_cols=("Return", "CAGR", "MaxDD", "WorstDay", "Bench", "BenchDD"))
print(f"{D}  CAGR = return annualised over the year's trading days (2026 is a part year). MaxDD = worst fall from a peak inside that year. "
      f"PF = profit factor of AI trades. Bench = buy & hold return.{X}")

print(f"\n{B}3. MONTH BY MONTH{X}")
for y in YEARS:
    s = YS[YS.Year.str.startswith(str(y))].iloc[0]
    print(f"\n{B}{Y}  {y}{X}  return {pct(s.Return)} · Sharpe {s.Sharpe} · max drawdown {s.MaxDD:.1f}% · {s.AITrades:,} AI trades · win rate {s.WinRate}%\n")
    M = MON[MON.Year == y].copy()
    v = pd.DataFrame({"Month": M.Month, "Return": M.Return, "Bench": M.Bench, "Profit": M.Profit.map(rs), "AI P&L": M.AI_PnL.map(rs), "Mom P&L": M.Mom_PnL.map(rs),
                      "Trades": M.AITrades, "Win%": M.WinRate.round(1).astype(str), "Buy/Sell": M.Buys.astype(str) + "/" + M.Sells.astype(str),
                      "Stress": M.StressDays, "Best trade": M.Best, "Worst trade": M.Worst, "Equity": M.EndEquity.map(rs)})
    table(v.reset_index(drop=True), colour_cols=("Return", "Bench"))

print(f"\n{B}4. DAY SNAPSHOTS (best and worst day of each year){X}")
for y in YEARS:
    ry = r[days.year == y]
    snapshot(ry.idxmax(), f"best day of {y}"); snapshot(ry.idxmin(), f"worst day of {y}")

print(f"\n{B}5. TRADES{X}\n")
top = ai.nlargest(10, "pnl"); bot = ai.nsmallest(10, "pnl")
print(f"  {'Best 10 AI trades':<52}{'Worst 10 AI trades'}")
for a_, b_ in zip(top.itertuples(), bot.itertuples()):
    print(f"  {a_.date.date()} {a_.sym:<12}{G}{a_.pnl:>11,.0f}{a_.net_pct:>8.2f}%{X}{'':8}{b_.date.date()} {b_.sym:<12}{R}{b_.pnl:>11,.0f}{b_.net_pct:>8.2f}%{X}")
freq = ai.groupby("sym").agg(trades=("pnl", "size"), pnl=("pnl", "sum"), win=("pnl", lambda x: 100 * (x > 0).mean())).sort_values("trades", ascending=False).head(10)
print(f"\n  Most traded stocks:  " + " · ".join(f"{s} {int(t.trades)}x ({rs(t.pnl)})" for s, t in freq.iterrows()))

if ARG("--year"):
    y = int(ARG("--year")); title(f"EVERY TRADING DAY OF {y}")
    Dy = DAY[DAY.index.year == y]
    print(f"{B}{'Date':<12}{'Account':>14}{'Day %':>9}{'Bench %':>9}{'AI used':>9}{'Trades':>8}{'AI P&L':>12}{'Mom ord':>9}{'From peak':>11}  Regime{X}")
    for d, x in Dy.iterrows():
        c = G if x.day_return_pct > 0 else R
        print(f"{d.strftime('%d %b %Y'):<12}{rs(x.equity):>14}{c}{x.day_return_pct:>8.2f}%{X}{x.benchmark_pct:>8.2f}%{x.ai_exposure_pct:>8.0f}%{int(x.ai_trades):>8}"
              f"{x.ai_pnl_rs:>12,.0f}{int(x.momentum_orders):>9}{x.drawdown_pct:>10.1f}%  {'stressed' if x.market_stressed else ''}")
if ARG("--day"):
    snapshot(ARG("--day"), "requested day")

# ---------------------------------------------------------------- 3. PDF
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4, landscape  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

FD = Path(r"C:\Windows\Fonts")
for n, f in [("Body", "calibri.ttf"), ("BodyB", "calibrib.ttf"), ("BodyI", "calibrii.ttf"), ("Head", "cambriab.ttf")]:
    pdfmetrics.registerFont(TTFont(n, str(FD / f)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="BodyB", italic="BodyI", boldItalic="BodyB")
HX = dict(teal="#24403B", sage="#4F7466", gold="#A8823F", cream="#F7F0E6", sand="#EFE4D3", ink="#23302D", muted="#6B6457", red="#B0553F", line="#DCCDB3")
C_ = {k: colors.HexColor(v) for k, v in HX.items()}
ST = {"h1": ParagraphStyle("h1", fontName="Head", fontSize=22, leading=27, textColor=C_["teal"], spaceAfter=4),
      "h2": ParagraphStyle("h2", fontName="Head", fontSize=15, leading=19, textColor=C_["teal"], spaceBefore=4, spaceAfter=4),
      "kick": ParagraphStyle("k", fontName="BodyB", fontSize=9, leading=11, textColor=C_["gold"]),
      "body": ParagraphStyle("b", fontName="Body", fontSize=10, leading=13.5, textColor=C_["ink"], spaceAfter=3),
      "small": ParagraphStyle("s", fontName="BodyI", fontSize=8.5, leading=11, textColor=C_["muted"], spaceAfter=2),
      "cell": ParagraphStyle("c", fontName="Body", fontSize=8, leading=10, textColor=C_["ink"]),
      "hdr": ParagraphStyle("hd", fontName="BodyB", fontSize=8, leading=10, textColor=colors.white)}
import re  # noqa: E402
Pp = lambda t, s="body": Paragraph(re.sub(r"&(?!amp;|lt;|gt;|#)", "&amp;", str(t)), ST[s])  # noqa: E731
PW = landscape(A4)[0] - 3 * cm


def grid(rows, widths=None, neg_cols=(), fs=8):
    data = [[Pp(str(c), "hdr" if i == 0 else "cell") for c in row] for i, row in enumerate(rows)]
    widths = widths or [PW / len(rows[0])] * len(rows[0])
    t = Table(data, colWidths=widths, repeatRows=1)
    sty = [("GRID", (0, 0), (-1, -1), 0.4, C_["line"]), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BACKGROUND", (0, 0), (-1, 0), C_["teal"]),
           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FBF7F0"), C_["sand"]]), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    t.setStyle(TableStyle(sty))
    return t


def f1(x, d=1):
    return f"{x:+.{d}f}%"


def figure(name, w):
    from PIL import Image as PI
    im = PI.open(OUT / name)
    return Image(str(OUT / name), width=w, height=w * im.size[1] / im.size[0])


plt.rcParams.update({"font.family": "Calibri", "font.size": 12, "axes.edgecolor": HX["line"], "xtick.color": HX["muted"], "ytick.color": HX["muted"],
                     "figure.facecolor": HX["cream"], "axes.facecolor": HX["cream"], "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(11, 4), dpi=160)
ax.plot(days, eq.total / 1e5, color=HX["teal"], lw=2.4, label=f"Lakshmi platform → {rs(eq.total.iloc[-1])}")
ax.plot(days, CAP * (1 + bench).cumprod() / 1e5, color=HX["red"], lw=1.6, label=f"Buy & hold → {rs(CAP * (1 + bench).prod())}")
ax.set_yscale("log"); ax.set_ylabel("Rs lakh (log scale)"); ax.grid(axis="y", color=HX["line"]); ax.legend(frameon=False, loc="upper left")
for y in YEARS[1:]:
    ax.axvline(pd.Timestamp(f"{y}-01-01"), color=HX["line"], lw=1, ls="--")
fig.tight_layout(); fig.savefig(OUT / "fig_equity.png"); plt.close(fig)
fig, ax = plt.subplots(figsize=(11, 2.6), dpi=160)
ax.fill_between(days, DAY.drawdown_pct, 0, color=HX["teal"], lw=0); ax.set_ylabel("Drawdown %"); ax.grid(axis="y", color=HX["line"])
fig.tight_layout(); fig.savefig(OUT / "fig_drawdown.png"); plt.close(fig)
hm = MON.pivot_table(index="Year", columns=pd.to_datetime(MON.Month, format="%b %Y").dt.month, values="Return")
fig, ax = plt.subplots(figsize=(11, 2.8), dpi=160)
cm_ = matplotlib.colors.LinearSegmentedColormap.from_list("l", [HX["red"], "#F7F0E6", HX["sage"]])
ax.imshow(hm.to_numpy(), cmap=cm_, vmin=-12, vmax=12, aspect="auto")
for i in range(hm.shape[0]):
    for j in range(hm.shape[1]):
        v = hm.iloc[i, j]
        if not np.isnan(v):
            ax.text(j, i, f"{v:+.1f}%", ha="center", va="center", fontsize=11, color=HX["ink"])
ax.set_xticks(range(12)); ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
ax.set_yticks(range(len(hm))); ax.set_yticklabels(hm.index); ax.tick_params(length=0)
for s in ax.spines.values():
    s.set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "fig_monthly.png"); plt.close(fig)

S = [Pp("LAKSHMI · PS16 · REVIEW 3", "kick"), Pp("4-year backtest report", "h1"),
     Pp(f"{days[0].strftime('%d %b %Y')} to {days[-1].strftime('%d %b %Y')} · {len(days)} trading days · starting capital ₹10 lakh · "
        "50% AI intraday model (LightGBM + MLP + LSTM, RL position sizing) + 50% momentum rule with regime filter · "
        "every trade net of brokerage, STT, exchange and SEBI fees, stamp duty and GST · walk-forward, out of sample."),
     Spacer(1, 4),
     grid([["Strategy", "Final value", "Net profit", "ROI", "CAGR", "Sharpe", "Sortino", "Max drawdown", "Volatility", "Winning days"]] +
          [[o.Strategy.strip(), o.Final.replace("Rs ", "₹"), o.Profit.replace("Rs ", "₹"), f1(o.ROI), f1(o.CAGR), o.Sharpe, o.Sortino, f"{o.MaxDD:.1f}%", o.Vol, o.WinDays]
           for o in ov.itertuples()]),
     Pp("AI model, momentum rule and benchmark are each shown as if they had the full ₹10 lakh; the platform splits the money 50 / 50.", "small"),
     Spacer(1, 4), figure("fig_equity.png", PW),
     Pp(f"AI trades: {len(ai):,} · profitable {100 * (ai.pnl > 0).mean():.1f}% · profit factor {pf:.2f} · average net return per trade {ai.net_pct.mean():+.2f}% · "
        f"momentum orders: {len(mom):,} at {mom.date.nunique()} rebalances · months in profit: {(MON.Return > 0).sum()} of {len(MON)}."),
     PageBreak(), Pp("Year by year", "h2"),
     grid([["Year", "Days", "Start", "End", "Profit", "Return", "CAGR", "Sharpe", "Max DD", "Volatility", "Best day", "Worst day", "AI trades", "Win rate", "Profit factor", "Buy & hold", "B&H max DD"]] +
          [[y.Year, y.Days, y.Start.replace("Rs ", "₹"), y.End.replace("Rs ", "₹"), y.Profit.replace("Rs ", "₹"), f1(y.Return), f1(y.CAGR), y.Sharpe, f"{y.MaxDD:.1f}%", f"{y.Vol}%",
            f1(y.BestDay, 2), f1(y.WorstDay, 2), f"{y.AITrades:,}", f"{y.WinRate}%", y.PF, f1(y.Bench), f"{y.BenchDD:.1f}%"] for y in YS.itertuples()]),
     Pp("CAGR = the year's return annualised over its trading days (2026 is a part year, so its CAGR is above its return). Max DD = worst fall from a peak within that year. "
        "Sharpe = mean daily return ÷ standard deviation × √252.", "small"),
     Spacer(1, 6), Pp("Drawdown from the previous peak", "h2"), figure("fig_drawdown.png", PW),
     KeepTogether([Pp("Monthly returns", "h2"), figure("fig_monthly.png", PW)]), PageBreak()]
for y in YEARS:
    s = YS[YS.Year.str.startswith(str(y))].iloc[0]; M = MON[MON.Year == y]
    a = ai[ai.date.dt.year == y]; tb = a.nlargest(5, "pnl"); tw = a.nsmallest(5, "pnl")
    S += [Pp(f"{s.Year}", "h2"),
          Pp(f"Return <b>{f1(s.Return)}</b> (buy & hold {f1(s.Bench)}) · profit <b>{s.Profit.replace('Rs ', '₹')}</b> · Sharpe <b>{s.Sharpe}</b> · max drawdown <b>{s.MaxDD:.1f}%</b> · "
             f"volatility {s.Vol}% · {s.AITrades:,} AI trades, {s.WinRate}% profitable · best day {f1(s.BestDay, 2)}, worst day {f1(s.WorstDay, 2)}"),
          grid([["Month", "Return", "Buy & hold", "Profit", "AI P&L", "Momentum P&L", "AI trades", "Win rate", "Mom. buy / sell", "Stressed days", "Avg AI capital used", "Best trade", "Worst trade", "End value"]] +
               [[m.Month, f1(m.Return, 2), f1(m.Bench, 2), rs(m.Profit).replace("Rs ", "₹"), rs(m.AI_PnL).replace("Rs ", "₹"), rs(m.Mom_PnL).replace("Rs ", "₹"), m.AITrades,
                 f"{m.WinRate:.1f}%", f"{m.Buys} / {m.Sells}", m.StressDays, f"{m.AvgExposure:.0f}%", m.Best.replace("Rs ", "₹"), m.Worst.replace("Rs ", "₹"),
                 rs(m.EndEquity).replace("Rs ", "₹")] for m in M.itertuples()],
               [1.7 * cm, 1.5 * cm, 1.6 * cm, 1.9 * cm, 1.9 * cm, 2.0 * cm, 1.4 * cm, 1.4 * cm, 1.7 * cm, 1.5 * cm, 1.8 * cm, 2.9 * cm, 2.9 * cm, 1.95 * cm]),
          Spacer(1, 5),
          grid([["Best 5 AI trades of the year", "Stock", "Net P&L", "Net %", "Worst 5 AI trades of the year", "Stock", "Net P&L", "Net %"]] +
               [[str(b.date.date()), b.sym, f"₹{b.pnl:,.0f}", f"{b.net_pct:+.2f}%", str(w.date.date()), w.sym, f"₹{w.pnl:,.0f}", f"{w.net_pct:+.2f}%"]
                for b, w in zip(tb.itertuples(), tw.itertuples())], [4.6 * cm, 2.8 * cm, 2.4 * cm, 2.0 * cm, 4.6 * cm, 2.8 * cm, 2.4 * cm, 2.0 * cm]),
          PageBreak()]


def snap_flow(d, label):
    row = DAY.loc[d]; a = ai[ai.date == d].sort_values("score", ascending=False); mo = mom[mom.date == d]
    fl = [Pp(f"{d.strftime('%A %d %b %Y')} · {label}", "h2"),
          Pp(f"Account value <b>₹{row.equity:,.0f}</b> · day return <b>{row.day_return_pct:+.2f}%</b> (buy & hold {row.benchmark_pct:+.2f}%) · "
             f"day P&L: AI sleeve ₹{row.ai_day_pnl_rs:,.0f}, momentum sleeve ₹{row.mom_day_pnl_rs:,.0f} · AI capital used {row.ai_exposure_pct:.0f}% · market regime {'stressed' if row.market_stressed else 'normal'} · {row.drawdown_pct:.1f}% from peak")]
    if len(a):
        fl.append(grid([["#", "Stock", "Hybrid score", "LightGBM", "MLP", "LSTM", "Qty", "Price (open)", "Capital", "Net P&L", "Net %"]] +
                       [[i, t.sym, f"{t.score:.3f}", f"{t.LightGBM:.4f}", f"{t.MLP:.3f}", f"{t.LSTM:.3f}", f"{t.qty:,}", f"₹{t.price:,.2f}", f"₹{t.value:,.0f}",
                         f"₹{t.pnl:,.0f}", f"{t.net_pct:+.2f}%"] for i, t in enumerate(a.itertuples(), 1)] +
                       [["", "Total", "", "", "", "", "", "", f"₹{a.value.sum():,.0f}", f"₹{a.pnl.sum():,.0f}", f"{int((a.pnl > 0).sum())} of {len(a)} won"]]))
    if len(mo):
        fl.append(Pp(f"Momentum rebalance orders ({len(mo)}): " + ", ".join(f"{s.side} {s.sym} ×{s.qty}" for s in mo.itertuples()), "small"))
    return KeepTogether(fl + [Spacer(1, 8)])


S += [Pp("Day snapshots: the best and worst day of each year", "h2"),
      Pp("Each AI trade is entered at the 09:15 open and closed the same day (or at its stop). Net P&L is after all charges.", "small")]
for y in YEARS:
    ry = r[days.year == y]
    S += [snap_flow(ry.idxmax(), f"best day of {y}"), snap_flow(ry.idxmin(), f"worst day of {y}")]
if ARG("--day"):
    d = pd.Timestamp(ARG("--day")); d = days[days >= d][0] if len(days[days >= d]) else days[-1]
    S += [snap_flow(d, "requested day")]
S += [PageBreak(), Pp("Trades", "h2"),
      grid([["Best 10 AI trades", "Stock", "Net P&L", "Net %", "Worst 10 AI trades", "Stock", "Net P&L", "Net %"]] +
           [[str(b.date.date()), b.sym, f"₹{b.pnl:,.0f}", f"{b.net_pct:+.2f}%", str(w.date.date()), w.sym, f"₹{w.pnl:,.0f}", f"{w.net_pct:+.2f}%"]
            for b, w in zip(top.itertuples(), bot.itertuples())]),
      Spacer(1, 6),
      grid([["Most traded stocks", "AI trades", "Total net P&L", "Win rate"]] + [[s, int(t.trades), f"₹{t.pnl:,.0f}", f"{t.win:.0f}%"] for s, t in freq.iterrows()],
           [5 * cm, 3 * cm, 4 * cm, 3 * cm]),
      Spacer(1, 6), Pp("How the numbers are calculated", "h2"),
      Pp("<b>Return / ROI</b> = end value ÷ start value − 1. <b>CAGR</b> = (end ÷ start)<super>252 / trading days</super> − 1. "
         "<b>Sharpe</b> = mean daily return ÷ standard deviation of daily returns × √252 (risk-free rate 0). <b>Sortino</b> uses only the losing days in the denominator. "
         "<b>Max drawdown</b> = largest fall from a previous peak to a later low. <b>Volatility</b> = standard deviation of daily returns × √252. "
         "<b>Win rate</b> = share of AI trades with a positive net P&L. <b>Profit factor</b> = total of winning trades ÷ total of losing trades."),
      Pp("Full trade log (all trades with model scores), monthly, yearly and daily results are saved as CSV files next to this PDF. "
         "Backtest results do not guarantee future returns; the stock list is today's NIFTY 500 (survivorship bias); fills are simulated.", "small")]


def on_page(c, d):
    c.saveState(); c.setFillColor(C_["cream"]); c.rect(0, 0, PW + 3 * cm, landscape(A4)[1], stroke=0, fill=1)
    c.setFont("Body", 8); c.setFillColor(C_["muted"]); c.drawString(1.5 * cm, 0.8 * cm, "Lakshmi · PS16 · 4-year backtest report")
    c.drawRightString(PW + 1.5 * cm, 0.8 * cm, str(d.page)); c.restoreState()


pdf = OUT / "Lakshmi_Backtest_Report.pdf"
SimpleDocTemplate(str(pdf), pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.2 * cm, bottomMargin=1.3 * cm,
                  title="Lakshmi 4-year backtest report").build(S, onFirstPage=on_page, onLaterPages=on_page)

title("SAVED")
for f in ["Lakshmi_Backtest_Report.pdf", "all_trades.csv", "monthly_results.csv", "yearly_results.csv", "daily_results.csv"]:
    print(f"  review3\\backtest_report\\{f}")
print(f"\n{D}  Total time {time.time() - t0:.0f} s. Backtest results do not guarantee future returns.{X}")
if "--open" in args:
    os.startfile(pdf)
