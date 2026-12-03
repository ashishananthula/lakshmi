"""Builds review2/Lakshmi_Review2_Demo_Guide.pdf - a simple, jury-friendly guide to the 10 demo steps.
Numbers are read from the outputs/ folders, so re-run this after re-running the steps.
Run:  python review2/make_jury_guide.py
"""
import json
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTP = HERE / "Lakshmi_Review2_Demo_Guide.pdf"
FD = Path(r"C:\Windows\Fonts")
pdfmetrics.registerFont(TTFont("Body", str(FD / "calibri.ttf")))
pdfmetrics.registerFont(TTFont("BodyB", str(FD / "calibrib.ttf")))
pdfmetrics.registerFont(TTFont("BodyI", str(FD / "calibrii.ttf")))
pdfmetrics.registerFont(TTFont("Head", str(FD / "cambriab.ttf")))
pdfmetrics.registerFont(TTFont("Mono", str(FD / "consola.ttf")))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="BodyB", italic="BodyI", boldItalic="BodyB")

TEAL, SAGE, GOLD, CREAM, SAND, INK, MUTED = (colors.HexColor(h) for h in
                                             ["#24403B", "#4F7466", "#A8823F", "#F7F0E6", "#EFE4D3", "#23302D", "#6B6457"])
ST = {
    "h1": ParagraphStyle("h1", fontName="Head", fontSize=24, leading=29, textColor=TEAL, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="Head", fontSize=17, leading=21, textColor=TEAL, spaceBefore=4, spaceAfter=4),
    "kick": ParagraphStyle("kick", fontName="BodyB", fontSize=9.5, leading=12, textColor=GOLD, spaceAfter=2),
    "body": ParagraphStyle("body", fontName="Body", fontSize=11, leading=15, textColor=INK, alignment=TA_LEFT, spaceAfter=4),
    "small": ParagraphStyle("small", fontName="BodyI", fontSize=9.5, leading=12.5, textColor=MUTED, spaceAfter=3),
    "lab": ParagraphStyle("lab", fontName="BodyB", fontSize=10.5, leading=13, textColor=SAGE, spaceBefore=4, spaceAfter=1),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=10.5, leading=14, textColor=colors.white),
    "cell": ParagraphStyle("cell", fontName="Body", fontSize=9.5, leading=12, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="BodyB", fontSize=9.5, leading=12, textColor=INK),
    "hdr": ParagraphStyle("hdr", fontName="BodyB", fontSize=9.5, leading=12, textColor=colors.white),
    "say": ParagraphStyle("say", fontName="BodyI", fontSize=11, leading=15, textColor=TEAL),
}
O = {i: HERE / d / "outputs" for i, d in enumerate(["", "01_data_preprocessing_feature_engineering", "02_mathematical_statistical_modelling",
                                                  "03_ai_ml_dl_model_development", "04_trading_signal_generation",
                                                  "05_model_training_testing_optimization", "06_code_implementation_functional_progress"]) if i}
J = lambda i, f: json.load(open(O[i] / f, encoding="utf-8"))  # noqa: E731
CSV = lambda i, f, **k: pd.read_csv(O[i] / f, **k)  # noqa: E731


def P(t, s="body"):
    return Paragraph(t, ST[s])


def code(cmd):
    t = Table([[P(cmd, "code")]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
    return t


def say(t):
    t2 = Table([[P("Say to the jury: " + t, "say")]], colWidths=[17 * cm])
    t2.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#DCE6DF")), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
    return t2


def grid(rows, widths, head=True):
    data = [[P(str(c), "hdr" if (head and r == 0) else "cell") for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if head else 0)
    sty = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DCCDB3")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
           ("ROWBACKGROUNDS", (0, 1 if head else 0), (-1, -1), [colors.HexColor("#FBF7F0"), SAND]),
           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if head:
        sty += [("BACKGROUND", (0, 0), (-1, 0), TEAL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(sty))
    return t


def fig(path, w=17):
    from PIL import Image as PI
    im = PI.open(path)
    return Image(str(path), width=w * cm, height=w * cm * im.size[1] / im.size[0])


def step(n, title, criterion, cmd, does, sees, why, sayline, extra=None):
    out = [P(f"STEP {n}  ·  {criterion.upper()}", "kick"), P(title, "h2"), code(cmd), Spacer(1, 6),
           P("What it does", "lab"), P(does), P("What the jury sees on screen", "lab")]
    out += [P("• " + s) for s in sees]
    out += [P("Why it matters", "lab"), P(why)]
    if extra:
        out += [Spacer(1, 4)] + extra
    out += [Spacer(1, 6), say(sayline)]
    return out


def on_page(c, d):
    c.saveState()
    c.setFillColor(CREAM); c.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
    c.setFont("Body", 8.5); c.setFillColor(MUTED)
    c.drawString(2 * cm, 1.2 * cm, "Lakshmi · PS16 · Review 2 demo guide")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, str(d.page))
    c.restoreState()


# ------------------------------------------------------------------ numbers from the outputs
mp = CSV(1, "minute_parsing_report.csv"); dp = J(1, "daily_panel_report.json"); val = CSV(1, "feature_validation.csv")
gi = CSV(1, "group_importance.csv")
st = J(2, "summary.json"); cb = CSV(2, "cost_breakdown.csv"); vr = CSV(2, "var_cvar.csv")
cards = J(3, "model_cards.json"); rc = CSV(3, "model_rank_correlation.csv"); add = J(3, "shap_additivity.json")
sq = J(4, "signal_quality.json"); su = CSV(4, "ai_signal_summary.csv"); mc = CSV(4, "momentum_signal_counts.csv")
lt = HERE / "05_model_training_testing_optimization/outputs/live_training/live_walkforward_summary.csv"
LT_LABEL = "Result of the full run (average over 4 unseen years, 2023-2026)"
if not lt.exists():
    lt = lt.with_name("live_walkforward_summary_quick.csv"); LT_LABEL = "Result of the quick run (2026 fold)"
live = pd.read_csv(lt) if lt.exists() else None
mo = CSV(5, "metrics_overall.csv"); dec = CSV(5, "deciles.csv"); tun = J(5, "tuning_summary.json"); lat = CSV(5, "latency_before_after.csv")
integ = CSV(5, "integrated_model.csv"); folds = CSV(5, "walk_forward_folds.csv")
inv = J(6, "inventory_summary.json"); tests = J(6, "test_summary.json"); e2e = J(6, "end_to_end_report.json")

S = []
# ------------------------------------------------------------------ cover
S += [Spacer(1, 1.2 * cm)]
logo = ROOT / "slides" / "lakshmi_logo.png"
if logo.exists():
    S += [Image(str(logo), width=5 * cm, height=4.7 * cm), Spacer(1, 10)]
S += [P("PS16 · AI-POWERED ALGORITHMIC TRADING PLATFORM FOR THE INDIAN STOCK MARKET", "kick"),
      P("Lakshmi — Review 2 live demo guide", "h1"),
      P("Ten simple steps, each with one Command Prompt command. For every step: what it does, what appears on screen, "
        "why it matters and one sentence to say to the jury. All numbers below come from our own runs on real NSE data."),
      Spacer(1, 8), P("Before you start (once)", "lab"),
      P("Open <b>Command Prompt</b> (not PowerShell; in VS Code type <font name='Mono'>cmd</font> first) and go to the project folder:"),
      code('cd /d "C:\\Users\\sreeu\\OneDrive\\Desktop\\kl hackathon"'), Spacer(1, 8),
      P("The 10 steps at a glance", "lab"),
      grid([["Step", "Command", "Shows", "Time"],
            ["1", "review2\\steps\\step1_data_preprocessing", "Raw data parsed and cleaned", "~15 s"],
            ["2", "review2\\steps\\step2_feature_engineering", "62 features built and validated", "~10 s"],
            ["3", "review2\\steps\\step3_math_stat_modelling", "Statistical tests, regimes, cost and risk", "~20 s"],
            ["4", "review2\\steps\\step4_model_development", "All trained models + explanations", "~20 s"],
            ["5", "review2\\steps\\step5_signal_generation", "TRADE / BUY / SELL / HOLD signals", "~20 s"],
            ["6", "review2\\steps\\step6_model_training", "Live training of 6 models", "~1 min"],
            ["7", "review2\\steps\\step7_model_testing", "Results on unseen years", "~1 min"],
            ["8", "review2\\steps\\step8_optimization", "Tuning + speed-up", "~3 min"],
            ["9", "review2\\steps\\step9_code_functional_progress", "Code, end-to-end check, 53 tests", "~4 min"],
            ["10", "review2\\steps\\step10_web_terminal", "The running trading terminal", "~15 s"]],
           [1.2, 7.3, 6.5, 2.0]),
      P("Tip: steps 8 and 9 take a few minutes - start them, then keep talking.", "small"), PageBreak()]

# ------------------------------------------------------------------ steps
S += step(1, "Data preprocessing — reading and cleaning the raw NSE files", "Data preprocessing", "review2\\steps\\step1_data_preprocessing",
          "Opens the raw market files read-only and parses them with strict rules: checks the column layout, converts every timestamp to "
          "Indian time, removes duplicates and bars outside 09:15-15:29, drops impossible prices (e.g. high below low), and removes "
          "corrupt trading days. It also cross-checks minute bars against daily bars.",
          [f"495 stocks × 4 timeframes; {mp.raw_rows.sum():,} one-minute rows from 20 random stocks parsed into {mp.clean_rows.sum():,} clean rows",
           f"0 duplicates, 0 missing values, {mp.outside_session_bars.sum():,} out-of-hours bars removed, {mp.ohlc_inconsistent_bars.sum()} bad price bars dropped",
           f"A corrupt trading day found and removed: {', '.join(dp['stray_sessions'])} (only one stock had data - it looked like a 25% market crash)",
           "Minute bars rebuilt into days match the daily file's high and low on 99.95% of days"],
          "Models are only as good as their data. We show that every file is checked and that we found and fixed real errors.",
          "“Before any modelling, every raw file passes strict checks - we even caught a corrupt trading day that would have looked like a 25% crash.”",
          [fig(O[1] / "fig_daily_coverage.png", 15)])
S += [PageBreak()]
S += step(2, "Feature engineering — turning prices and news into 62 model inputs", "Feature engineering", "review2\\steps\\step2_feature_engineering",
          "Builds the model inputs. Each one uses only information known before the market opens - so the model never sees the future. "
          "Examples: yesterday's return, how far the stock is from its 20-day high, delivery percentage, F&amp;O open interest, results "
          "dates and company filings. It recomputes the price features independently and compares them with what the models use.",
          [f"62 features in 7 groups (price & volatility 24, filings 13, F&O 8, delivery 6, fundamentals 4, deals 4, results calendar 3)",
           f"Independent check: {int((val.correlation >= 0.97).sum())} of {len(val)} price features match the production inputs at 0.97 or better",
           f"Most useful group: price & volatility ({gi.share_pct.iloc[0]:.0f}% of importance), then delivery & volume ({gi.share_pct.iloc[1]:.0f}%)",
           "The LSTM receives a 5-day × 24-feature window per stock"],
          "Good features are where most of the edge comes from - and checking them proves the inputs are correct and leak-free.",
          "“All 62 inputs are known before 9:15 am, and we verified them independently against what the model actually uses.”",
          [fig(O[1] / "fig_group_importance.png", 12)])
S += [PageBreak()]
ix = st["index"]
S += step(3, "Mathematical and statistical modelling — what the data is really like", "Mathematical & statistical modelling",
          "review2\\steps\\step3_math_stat_modelling",
          "Runs formal statistical tests on the market and 450 stocks, fits market-regime models, applies the real Indian trading charges "
          "and measures risk. (The full test run on all stocks is step3b_statistical_tests_full, 3-6 minutes.)",
          [f"Prices wander (non-stationary, ADF p = {ix['level']['adf_p']:.2f}); daily returns are stable (stationary) - so we model returns",
           f"Returns are not bell-shaped: extreme days are about 5× more common than a normal curve predicts (excess kurtosis {ix['dist']['excess_kurtosis']:.1f})",
           f"Volatility comes in waves: GARCH persistence {ix['garch']['persistence']:.2f}, a shock takes ~{ix['garch']['half_life_days']:.0f} days to halve",
           f"Real costs: STT, exchange fee, SEBI fee, stamp duty, GST and brokerage = {cb.round_trip_bps.iloc[0]:.1f} bps per round trip (intraday)",
           f"Risk: 99% one-day VaR {abs(vr.historical_var_pct.iloc[1]):.2f}%, CVaR {abs(vr.historical_cvar_pct.iloc[1]):.2f}% (from actual returns)"],
          "Each finding decided a design choice: returns not prices, robust models for fat tails, volatility-aware sizing, profits measured after real costs.",
          "“The statistics told us how to build the model - for example, volatility clusters, so our RL agent sizes positions by recent risk.”",
          [fig(O[2] / "fig_distribution.png", 16)])
S += [PageBreak()]
S += step(4, "AI / ML / DL model development — the trained models", "AI / ML / DL model development", "review2\\steps\\step4_model_development",
          "Opens every trained model file and shows its real size and settings. Then it runs the models on 30 trading days from 2026 "
          "that they never saw, shows how differently they think, and explains each prediction with SHAP values.",
          [f"Machine learning: Logistic Regression, Random Forest, XGBoost, LightGBM ({cards['LightGBM']['trees']} trees)",
           f"Deep learning: MLP ({cards['MLP']['parameters']:,} parameters) and LSTM ({cards['LSTM']['parameters']:,} parameters, reads 5-day sequences)",
           f"Reinforcement learning: a DQN agent ({cards['DQN']['parameters']} parameters) that decides how much capital to use: 25 / 50 / 75 / 100%",
           f"Trees and neural networks disagree (rank correlation {rc.iloc[1, 1]:.2f}-{rc.iloc[0, 1]:.2f}), so combining them reduces risk",
           f"Every prediction is explained exactly by TreeSHAP (error {add['max_abs_additivity_error']:.0e})"],
          "Several different model types, combined, are more reliable than one - and explanations make the AI transparent, not a black box.",
          "“We built six learners plus an RL agent, combined the best three, and every single prediction can be explained.”",
          [fig(O[3] / "fig_shap_example.png", 12)])
S += [PageBreak()]
tq, uq = sq["by_signal"]["TRADE"], sq["by_signal"]["ALL STOCKS (universe average)"]
S += step(5, "Trading strategy and signal generation — from scores to decisions", "Trading strategy & signal generation",
          "review2\\steps\\step5_signal_generation",
          "Replays the morning routine on 30 unseen days: score every stock, rank them, mark the best as TRADE and the rest as HOLD, let "
          "the RL agent choose the position size, then check what really happened. It also lists every monthly BUY / SELL / HOLD of the "
          "momentum portfolio.",
          [f"{int(su.trades.sum())} TRADE signals over {len(su)} days; capital used each day chosen by the RL agent (100% on "
           f"{int((su.rl_exposure == 1).sum())} days, 25% on {int((su.rl_exposure == 0.25).sum())} days)",
           f"Each signal shows: rank, score of each model, confidence, market regime, quantity and the realised result",
           f"TRADE signals earned {tq['avg_net_return_pct']:+.2f}% each after costs vs {uq['avg_net_return_pct']:+.2f}% for an average stock",
           f"High-confidence trades earned {sq['trade_by_confidence']['higher confidence']['mean']:+.2f}% vs "
           f"{sq['trade_by_confidence']['lower confidence']['mean']:+.2f}% for the rest",
           "Momentum portfolio: " + ", ".join(f"{r.signal} {r['count']}" for _, r in mc.iterrows()) + " across 66 monthly rebalances"],
          "This is the deliverable “Buy / Sell / Hold signals” - and we show the signals worked on data the model never saw.",
          "“Every morning before 9:15 the models’ scores become clear decisions, and the RL agent decides how much money to risk.”",
          [fig(O[4] / "fig_signals.png", 16)])
S += [PageBreak()]
lt_rows = [["Model", "Accuracy", "F1", "AUC", "Rank IC", "Top-10% return"]]
if live is not None:
    for _, r in live.iterrows():
        lt_rows.append([r.model, f"{100 * r.accuracy:.1f}%", f"{r.f1:.3f}", f"{r.roc_auc:.3f}", f"{r.rank_ic:.3f}", f"{r.top_decile_net_bps:+.1f} bps"])
S += step(6, "Model training — training all six models live", "Model training", "review2\\steps\\step6_model_training",
          "Trains the six models in front of you. It uses walk-forward training: learn from earlier years only, then predict a later year "
          "the model has never seen. The neural networks print their training loss after every epoch. "
          "Add the word <font name='Mono'>full</font> to train all four years 2023-2026 (about 3 minutes).",
          ["Data: 237,397 labelled stock-days, 62 features, 51.7% positive labels (balanced)",
           "For each model: training time, then accuracy, F1, AUC, rank IC and the return of its top-10% picks",
           "MLP and LSTM print their loss falling epoch by epoch",
           "Production models are not overwritten - the demo writes to its own folder"],
          "It proves the training is real, reproducible and done without looking into the future.",
          "“You are watching all six models train now - each test year is predicted by a model that never saw it.”",
          [P(LT_LABEL, "lab"), grid(lt_rows, [3.4, 2.2, 2.0, 2.0, 2.2, 3.2])] if live is not None else None)
S += [PageBreak()]
hy = dec[dec.model == "Hybrid"].set_index("decile").avg_net_return_bps
ig = integ[integ.model.str.contains("INTEGRATED")].iloc[0]
S += step(7, "Model testing — how well the models did on unseen years", "Model testing", "review2\\steps\\step7_model_testing",
          "Scores every model on 188,098 predictions it made for years it never trained on (2023 to October 2026), year by year. "
          "It also groups the stocks into 10 bins by model score and checks the real return of each bin.",
          [f"Walk-forward folds: train 2022 → test 2023, ... , train 2022-2025 → test 2026 ({int(folds.test_rows.sum()):,} test rows)",
           f"Accuracy ~53% for every model - daily direction is close to a coin toss - but ranking is strongly significant "
           f"(rank IC t-statistic {mo.ic_tstat.min():.0f}-{mo.ic_tstat.max():.0f}, positive in every year)",
           f"Higher score = higher return: the bottom 10% lose {hy.iloc[0]:.1f} bps, the top 10% earn {hy.iloc[-1]:+.1f} bps",
           f"Final integrated model (LightGBM + MLP + LSTM + RL): CAGR {ig.cagr_pct:.0f}%, Sharpe {ig.sharpe:.2f}, max drawdown {ig.max_dd_pct:.1f}%, "
           f"winning picks {ig.pick_win_pct:.1f}% (after costs)"],
          "Accuracy alone is misleading for trading. We show what matters: correct ranking and profit after costs, on unseen data.",
          "“Accuracy is about 53%, but the model ranks stocks very well - its top picks clearly beat its bottom picks, and its ranking skill is positive in every year.”",
          [fig(O[5] / "fig_deciles.png", 15)])
S += [PageBreak()]
S += step(8, "Optimisation — tuning the model and making it fast", "Model optimisation", "review2\\steps\\step8_optimization",
          "Tries 18 combinations of LightGBM settings using only 2023 data (so the later test years stay unseen) and draws the learning "
          "curve. Then it times the optimised prediction engine in microseconds and compares it with the first version.",
          [f"Best setting reaches validation rank IC {tun['best']['val_rank_ic']:.3f}; our production setting ranks "
           f"{tun['production_rank_by_ic']} of {tun['grid_size']} - we kept a safer, more regularised choice instead of over-fitting one year",
           "Smaller trees and a slower learning rate generalise better; the learning curve levels off around 300 rounds",
           f"Speed: one-stock LightGBM {lat.before_us.iloc[0]:.0f} → {lat.after_median_us.iloc[0]:.0f} µs; full-market scoring "
           f"{lat.before_us.iloc[-1] / 1000:.0f} ms → {lat.after_median_us.iloc[-1] / 1000:.1f} ms (same predictions)"],
          "Tuning without peeking at test data avoids fake results; speed matters because decisions are made at the market open.",
          "“We tuned honestly on one past year only, and made the engine more than 10 times faster with identical predictions.”",
          [fig(O[5] / "fig_tuning.png", 16)])
S += [PageBreak()]
e2e_rows = [["Check", "Result"]] + [[k, v["status"]] for k, v in e2e.items() if isinstance(v, dict)]
S += step(9, "Code implementation and functional progress — it really works", "Code implementation & functional progress",
          "review2\\steps\\step9_code_functional_progress",
          "Counts the code, runs the whole pipeline end to end on real data, and runs the full automated test suite.",
          [f"{inv['total_lines']:,} lines of code in {inv['files']} files; {inv['api_endpoints']} API endpoints; {inv['web_pages']} web pages",
           f"End-to-end check: data → models → signals → fast engine → backtest: {sum(v['status'] == 'PASS' for v in e2e.values() if isinstance(v, dict))} / 6 passed; "
           "fast engine gives identical picks on 30 / 30 days",
           f"Automated tests: {tests['passed']} / {tests['total']} passed - risk limits, kill switch, data-feed loss, duplicate orders, "
           "security, explanations and drift"],
          "A working, tested Python system - not just a notebook. This is the deliverable “working Python implementation”.",
          "“The whole system runs end to end, and 53 automated tests check that it behaves safely.”",
          [grid(e2e_rows, [9, 3])])
S += [PageBreak()]
shot = O[6] / "screenshots" / "02_live_ai_signals.jpg"
S += step(10, "The live web trading terminal", "Live demonstration", "review2\\steps\\step10_web_terminal",
          "Starts the Lakshmi trading terminal and opens it in the browser after about 12 seconds. Sign in, then show: Dashboard → "
          "Analytics ▸ Live AI Signals (press Run AI pipeline) → AI Intelligence → Model Zoo → Risk Management.",
          ["The same AI signals as step 5, with the time taken by each stage",
           "Model leaderboard, drift monitoring, risk controls and the kill switch",
           "Paper trading only - no real orders are sent (no broker connection)"],
          "The jury sees the complete product working, not just scripts.",
          "“Here is everything running together in the Lakshmi terminal.”",
          [fig(shot, 15)] if shot.exists() else None)
S += [PageBreak()]

# ------------------------------------------------------------------ cheat sheet
S += [P("One-page cheat sheet", "h1"),
      grid([["#", "Type this in Command Prompt", "Key line for the jury"],
            ["0", 'cd /d "C:\\Users\\sreeu\\OneDrive\\Desktop\\kl hackathon"', "(go to the project folder once)"],
            ["1", "review2\\steps\\step1_data_preprocessing", "Every raw file is checked; we caught a corrupt day"],
            ["2", "review2\\steps\\step2_feature_engineering", "62 inputs, all known before 9:15, verified"],
            ["3", "review2\\steps\\step3_math_stat_modelling", "Statistics decided the design"],
            ["4", "review2\\steps\\step4_model_development", "6 learners + RL agent, fully explainable"],
            ["5", "review2\\steps\\step5_signal_generation", "Scores become TRADE / BUY / SELL / HOLD"],
            ["6", "review2\\steps\\step6_model_training", "Training live, no future data"],
            ["7", "review2\\steps\\step7_model_testing", "Ranks well on unseen years, after costs"],
            ["8", "review2\\steps\\step8_optimization", "Honest tuning, >10× faster"],
            ["9", "review2\\steps\\step9_code_functional_progress", "Works end to end, 53/53 tests"],
            ["10", "review2\\steps\\step10_web_terminal", "The full platform running"]],
           [0.8, 8.4, 7.8]),
      Spacer(1, 10), P("If something goes wrong", "lab"),
      P("• <b>'%PY%' is not recognized</b> - you are in PowerShell. Type <font name='Mono'>cmd</font>, press Enter, then repeat the command."),
      P("• <b>Short on time</b> - run <font name='Mono'>review2\\DEMO.cmd</font> and choose 1-6: it shows saved results instantly."),
      P("• <b>Everything at once</b> - <font name='Mono'>C:\\Users\\sreeu\\venvs\\astraquant\\Scripts\\python.exe review2\\showcase.py all</font>"),
      Spacer(1, 8), P("Honest notes for questions", "lab"),
      P("• All results are walk-forward on unseen years and include Indian trading costs."),
      P("• The stock list is today's NIFTY 500, so history has survivorship bias; results are sensitive to extra execution costs."),
      P("• The platform trades on paper only; live trading needs a broker connection.")]

doc = SimpleDocTemplate(str(OUTP), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.8 * cm,
                        title="Lakshmi - Review 2 demo guide", author="Team Lakshmi")
S = [x for x in S if x is not None]
doc.build(S, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUTP)
