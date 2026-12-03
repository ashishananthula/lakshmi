"""Builds review3/Lakshmi_Review3_Explained.pdf - a plain-language guide to every number in Lakshmi_Review3.pptx.
Run:  python review3/make_review3_guide.py
"""
import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTP = HERE / "Lakshmi_Review3_Explained.pdf"
FIG = ROOT / "slides" / "r3_figs"
FD = Path(r"C:\Windows\Fonts")
pdfmetrics.registerFont(TTFont("Body", str(FD / "calibri.ttf")))
pdfmetrics.registerFont(TTFont("BodyB", str(FD / "calibrib.ttf")))
pdfmetrics.registerFont(TTFont("BodyI", str(FD / "calibrii.ttf")))
pdfmetrics.registerFont(TTFont("Head", str(FD / "cambriab.ttf")))
pdfmetrics.registerFont(TTFont("Math", str(FD / "cambria.ttc"), subfontIndex=1))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="BodyB", italic="BodyI", boldItalic="BodyB")

TEAL, SAGE, GOLD, CREAM, SAND, INK, MUTED = (colors.HexColor(h) for h in
                                             ["#24403B", "#4F7466", "#A8823F", "#F7F0E6", "#EFE4D3", "#23302D", "#6B6457"])
ST = {
    "h1": ParagraphStyle("h1", fontName="Head", fontSize=24, leading=29, textColor=TEAL, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="Head", fontSize=17, leading=21, textColor=TEAL, spaceBefore=2, spaceAfter=4),
    "h3": ParagraphStyle("h3", fontName="BodyB", fontSize=12.5, leading=16, textColor=TEAL, spaceBefore=7, spaceAfter=2),
    "kick": ParagraphStyle("kick", fontName="BodyB", fontSize=9.5, leading=12, textColor=GOLD, spaceAfter=2),
    "body": ParagraphStyle("body", fontName="Body", fontSize=10.8, leading=14.5, textColor=INK, spaceAfter=3),
    "small": ParagraphStyle("small", fontName="BodyI", fontSize=9.5, leading=12.5, textColor=MUTED, spaceAfter=3),
    "f": ParagraphStyle("f", fontName="Math", fontSize=11.5, leading=16, textColor=TEAL),
    "cell": ParagraphStyle("cell", fontName="Body", fontSize=9.5, leading=12, textColor=INK),
    "hdr": ParagraphStyle("hdr", fontName="BodyB", fontSize=9.5, leading=12, textColor=colors.white),
    "say": ParagraphStyle("say", fontName="BodyI", fontSize=10.8, leading=14.5, textColor=TEAL),
}


def P(t, s="body"):
    return Paragraph(t, ST[s])


def box(flow, bg, w=17):
    t = Table([[flow]], colWidths=[w * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
    return t


def formula(*lines):
    return box([P(l, "f") for l in lines], colors.HexColor("#E9EFEA"))


def say(t):
    return box(P("Say to the jury: " + t, "say"), colors.HexColor("#F1E6CF"))


def grid(rows, widths):
    data = [[P(str(c), "hdr" if r == 0 else "cell") for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DCCDB3")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FBF7F0"), SAND]), ("BACKGROUND", (0, 0), (-1, 0), TEAL),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def fig(path, w=17):
    from PIL import Image as PI
    im = PI.open(path)
    return Image(str(path), width=w * cm, height=w * cm * im.size[1] / im.size[0])


def term(name, meaning, *extra):
    """A term block: name, plain meaning, then optional formula / example flowables."""
    return KeepTogether([P(name, "h3"), P(meaning)] + list(extra))


def page(kicker, title, slides):
    return [P(f"{kicker}  ·  DECK {slides}", "kick"), P(title, "h2")]


def on_page(c, d):
    c.saveState()
    c.setFillColor(CREAM); c.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
    c.setFont("Body", 8.5); c.setFillColor(MUTED)
    c.drawString(2 * cm, 1.2 * cm, "Lakshmi · PS16 · Review 3 explained")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, str(d.page))
    c.restoreState()


S = []
# ================================================================== COVER
S += [Spacer(1, 1.0 * cm)]
S += [Table([[Image(str(ROOT / "slides" / "lakshmi_logo.png"), width=4.2 * cm, height=3.95 * cm),
              [P("REVIEW 3 · PERFORMANCE AND FINAL DEMO", "kick"), P("Lakshmi — Review 3 explained", "h1"),
               P("A simple guide to every number in the Review 3 deck: what it means, how we calculated it, and what to say if the jury asks.")]]],
            colWidths=[4.8 * cm, 12.2 * cm], style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE")])]
S += [Spacer(1, 0.5 * cm), P("What is in this guide", "h3")]
S += [grid([["Section", "Terms explained", "Deck slides"],
            ["1. Basics", "Out of sample, net return, basis point (bps), benchmark", "2"],
            ["2. Prediction metrics", "Confusion matrix, accuracy, precision, recall, F1 score, ROC-AUC", "3–4"],
            ["3. Ranking metrics", "Rank IC, IC t-statistic, score deciles, top-decile mean, hit rate", "3–4"],
            ["4. Profitability", "Net profit, ROI, CAGR, Sharpe ratio, Sortino ratio, winning days, profit factor", "5–6"],
            ["5. Risk measures", "Maximum drawdown, volatility, worst day, Calmar ratio, VaR, CVaR", "7"],
            ["6. Monte Carlo", "How 10,000 simulated years are made, and how to read them", "7"],
            ["7. Risk controls", "Regime filter (200-day MA, Jump Model, HMM), RL position sizing, risk gate", "7"],
            ["8. Costs and slippage", "Indian charges, slippage, the slippage stress test", "8"],
            ["9. Latency", "How latency was measured, median and 99th percentile, throughput, training time", "9"],
            ["10. Validation", "Walk-forward testing, look-ahead, survivorship bias", "10"],
            ["11. Jury questions", "Short answers to the questions most likely to come up", "–"]], [4.0, 10.6, 2.4])]
S += [Spacer(1, 0.4 * cm), P("The headline in one line", "h3"),
      P("From 2 January 2023 to 29 October 2026 (943 trading days the models never saw during training), ₹10 lakh in the Lakshmi platform grew to "
        "<b>₹1.38 crore after all costs</b>, with a <b>Sharpe ratio of 5.69</b> and a <b>worst fall of 5.2%</b>. "
        "Buying and holding the same stocks turned ₹10 lakh into ₹22.6 lakh, with a worst fall of 22%."),
      P("All numbers are from a backtest on historical data. A backtest does not guarantee future returns.", "small")]
S += [PageBreak()]

# ================================================================== 1 BASICS
S += page("1 · BASICS", "Four words used on every slide", "SLIDE 2")
S += [term("Out of sample (unseen)", "The model is tested on days it never saw while it was being trained. "
           "This is the only honest test: a model can always fit the past it has already seen. Every number in the deck is out of sample.")]
S += [term("Net return (after costs)", "The profit or loss of a trade <b>after</b> paying brokerage, taxes, exchange fees, stamp duty and GST. "
           "If a stock rises 0.10% but the charges are 0.11%, the net return is −0.01%: a loss.",
           formula("net return = (sell price − buy price) / buy price − all charges as a fraction of the trade"))]
S += [term("Basis point (bps)", "One hundredth of one percent. It is used for small numbers like costs and returns per trade.",
           formula("1 bps = 0.01% = 0.0001", "100 bps = 1%"),
           P("Example: an average of +27.7 bps per trade means +0.277% per trade. On a ₹62,500 trade that is about ₹173."))]
S += [term("Benchmark and baseline", "Something simple to compare against. If a complex model cannot beat a simple one, it is not useful. We use three:"),
      P("• <b>Buy and hold:</b> put equal money in every NIFTY 500 stock on day 1 and never trade."),
      P("• <b>Naive classifier:</b> always predict 'profit'. It is right 51.9% of the time, because 51.9% of trades were profitable."),
      P("• <b>Logistic regression:</b> the simplest machine-learning model. The other models must do better than it.")]
S += [Spacer(1, 4), say("Everything we show is out of sample and after costs, and we compare it with a simple benchmark so you can judge the extra value of the AI.")]
S += [PageBreak()]

# ================================================================== 2 PREDICTION METRICS
S += page("2 · PREDICTION METRICS", "Confusion matrix, accuracy, precision, recall, F1, ROC-AUC", "SLIDES 3–4")
S += [P("<b>What the models predict.</b> For each stock on each day: will a trade in this stock make money after costs? "
        "'Profit' is class 1, 'loss' is class 0. There are 188,098 such unseen predictions per model. "
        "A regression model (LightGBM, MLP, LSTM) says 'profit' when its predicted net return is above 0; "
        "a classifier (Logistic Regression, Random Forest, XGBoost) says 'profit' when its probability is above 0.5.")]
S += [term("Confusion matrix", "A 2 × 2 table that counts the four possible outcomes. All the metrics below come from it. Worked example: LightGBM.",
           grid([["", "Model said LOSS", "Model said PROFIT"],
                 ["Actually LOSS", "True negative (TN) = 39,517", "False positive (FP) = 51,003"],
                 ["Actually PROFIT", "False negative (FN) = 37,619", "True positive (TP) = 59,959"]], [3.6, 6.7, 6.7]),
           P("Total = 39,517 + 51,003 + 37,619 + 59,959 = 188,098 predictions.", "small"))]
S += [term("Accuracy", "Out of all predictions, how many were right?",
           formula("Accuracy = (TP + TN) / total = (59,959 + 39,517) / 188,098 = 52.9%"))]
S += [term("Precision", "When the model said 'profit', how often was it right? This matters most for trading, because we only trade when the model says 'profit'.",
           formula("Precision = TP / (TP + FP) = 59,959 / (59,959 + 51,003) = 54.0%"))]
S += [term("Recall (sensitivity)", "Out of all the trades that really were profitable, how many did the model find?",
           formula("Recall = TP / (TP + FN) = 59,959 / (59,959 + 37,619) = 61.5%"))]
S += [term("F1 score", "One number that balances precision and recall (their harmonic mean). It is high only when both are high.",
           formula("F1 = 2 × Precision × Recall / (Precision + Recall) = 2 × 0.540 × 0.615 / (0.540 + 0.615) = 0.575"))]
S += [term("ROC-AUC", "Pick one random profitable trade and one random losing trade. AUC is the chance that the model gives the profitable one the higher score. "
           "0.5 = coin toss, 1.0 = perfect. It does not depend on the 0.5 cut-off.",
           formula("AUC = P( score of a random winner > score of a random loser )"),
           P("Our models: 0.535 to 0.546. Small but consistent — on 188,098 rows this is far from chance."))]
S += [Spacer(1, 4), say("Accuracy is about 53%, which is realistic for daily stocks — markets are close to random day by day. "
                        "What makes money is precision and ranking: we only trade the stocks the model ranks highest.")]
S += [PageBreak()]

# ================================================================== 3 RANKING
S += page("3 · RANKING METRICS", "Rank IC, IC t-statistic and score deciles", "SLIDES 3–4")
S += [P("Lakshmi does not trade every stock the model calls 'profit'. Each morning it <b>ranks</b> all stocks by score and trades only the top few. "
        "So the key question is: does a higher score really mean a higher return? These metrics answer that.")]
S += [term("Rank IC (Information Coefficient)", "On each day, rank the stocks by model score and rank them by the return they actually made. "
           "The rank IC is the correlation between the two rankings (Spearman correlation). Then we average over all days.",
           formula("IC<sub>day</sub> = correlation( rank of score, rank of actual net return )   over that day's stocks",
                   "Rank IC = average of IC<sub>day</sub> over 943 test days"),
           P("+1 = perfect order, 0 = no relation, −1 = exactly backwards. In stock prediction an IC of 0.05 is considered good. "
             "Our hybrid model: <b>0.071</b>, positive in all four unseen years."))]
S += [term("IC t-statistic", "Is the IC real, or could it be luck? The t-statistic compares the average IC with how much it jumps around from day to day.",
           formula("t = mean(IC<sub>day</sub>) / std(IC<sub>day</sub>) × √(number of days)",
                   "Hybrid: t = 0.071 / 0.119 × √943 = 0.071 / 0.119 × 30.7 ≈ 18.3"),
           P("Rule of thumb: t above 2 means the result is statistically significant (less than a 5% chance it is luck). "
             "Our models are at 13.6 to 18.3 — far beyond 2."))]
S += [term("Score deciles and the top-decile mean", "On each day, split the stocks into 10 equal groups by score: decile 1 = lowest 10% of scores, decile 10 = highest 10%. "
           "Then average the actual net return in each group over all days.",
           formula("Top-decile mean = average net return of the stocks in the top 10% of scores"),
           grid([["Decile", "1 low", "2", "3", "4", "5", "6", "7", "8", "9", "10 high"],
                 ["Net return per trade (bps)", "−10.5", "−4.1", "−1.0", "+0.5", "+2.9", "+4.9", "+9.9", "+12.1", "+17.0", "+27.7"]],
                [3.2, 1.4, 1.2, 1.2, 1.2, 1.2, 1.2, 1.2, 1.3, 1.3, 1.6]),
           P("The return rises almost step by step from decile 1 to decile 10. That staircase is the proof that the ranking works."))]
S += [term("Top-decile hit rate", "Of the stocks in the top 10%, what share made money after costs? Ours: 56–59% in each year, against 51.9% for all stocks.")]
S += [Spacer(1, 4), say("The model's top 10% earned +27.7 bps per trade after costs and its bottom 10% lost 10.5 bps. "
                        "The ranking skill has a t-statistic of 18, so it is not luck.")]
S += [PageBreak()]

# ================================================================== 4 PROFITABILITY
S += page("4 · PROFITABILITY", "Net profit, ROI, CAGR, Sharpe and Sortino", "SLIDES 5–6")
S += [P("All of these are calculated from the platform's <b>daily return</b> r<sub>t</sub>: the % change of the account value each day, after costs. "
        "The account is compounded: each day's gain is reinvested.")]
S += [term("Equity curve, net profit and ROI", "Start with ₹10 lakh and multiply by (1 + r) every day.",
           formula("Equity<sub>T</sub> = ₹10 lakh × (1 + r<sub>1</sub>) × (1 + r<sub>2</sub>) × … × (1 + r<sub>T</sub>)",
                   "Net profit = final equity − starting capital = ₹1.38 Cr − ₹0.10 Cr = ₹1.28 Cr",
                   "ROI = net profit / starting capital = 1.28 Cr / 10 L = 1,280%"))]
S += [term("CAGR (compound annual growth rate)", "The steady yearly growth rate that would give the same final result. We use 252 trading days per year.",
           formula("CAGR = (final / start)<super>252 / days</super> − 1 = (13.80)<super>252 / 943</super> − 1 = 101.7% per year"))]
S += [term("Sharpe ratio", "Return per unit of risk. It answers: how much did we earn for each unit of up-and-down movement we accepted? "
           "Higher is better. Above 1 is good, above 2 is very good.",
           formula("Sharpe = mean(r<sub>t</sub>) / std(r<sub>t</sub>) × √252"),
           P("Worked example: the platform's average daily return is about 0.28% and the daily standard deviation is about 0.79%. "
             "0.28 / 0.79 = 0.355; × √252 (= 15.87) gives <b>5.69</b>. The benchmark gives 1.38."),
           P("√252 turns a daily ratio into a yearly one. We use a risk-free rate of 0 (simple and conservative to explain; "
             "with a 6.5% risk-free rate the Sharpe would be about 5.2).", "small"))]
S += [term("Sortino ratio", "Like Sharpe, but only <b>down</b> days count as risk, since nobody minds a big up day.",
           formula("Sortino = mean(r<sub>t</sub>) / std(r<sub>t</sub> on losing days only) × √252  = 8.90"))]
S += [term("Winning days, win rate, profit factor, average trade", "Simple trade statistics:"),
      grid([["Measure", "How it is calculated", "Value"],
            ["Winning days", "days with r > 0 / days with a trade", "65.5%"],
            ["Trades profitable (win rate)", "AI trades with net return > 0 / all 7,277 AI trades", "60.8%"],
            ["Profit factor", "sum of all winning trades / sum of all losing trades (size)", "1.53"],
            ["Average trade", "average net return of the 7,277 AI trades", "+0.43%"],
            ["Months in profit", "calendar months with a positive return", "43 of 46"]], [4.3, 10.3, 2.4]),
      P("Profit factor 1.53 means: for every ₹1 lost on losing trades, ₹1.53 was earned on winning trades.", "small")]
S += [Spacer(1, 4), say("Ten lakh became 1.38 crore after costs. The Sharpe ratio of 5.69 means the return was large compared with the ups and downs; buy and hold had 1.38.")]
S += [PageBreak()]

# ================================================================== 5 RISK
S += page("5 · RISK MEASURES", "Drawdown, volatility, Calmar, VaR and CVaR", "SLIDE 7")
S += [term("Maximum drawdown (max DD)", "The biggest fall from a previous high point to a later low point, before a new high. "
           "It answers: what is the worst loss an investor could have suffered by buying at the worst time?",
           formula("Drawdown<sub>t</sub> = (highest equity so far − equity<sub>t</sub>) / highest equity so far",
                   "Max drawdown = the largest Drawdown<sub>t</sub> over the whole period"),
           P("Example: the account reaches ₹50 lakh, falls to ₹47.4 lakh, then recovers. Drawdown = (50 − 47.4) / 50 = 5.2%. "
             "Lakshmi's worst: <b>5.2%</b>. Buy and hold: <b>22.0%</b>."),
           fig(FIG / "drawdown.png", 9.5))]
S += [term("Volatility", "How much the daily return jumps around, expressed per year. It is the standard deviation of daily returns, scaled to a year.",
           formula("Volatility = std(r<sub>t</sub>) × √252 = 0.79% × 15.87 = 12.5% per year   (benchmark 16.8%)"))]
S += [term("Worst single day", "The lowest daily return in the whole test: −4.6% (benchmark −7.2%).")]
S += [term("Calmar ratio", "Yearly return divided by the worst fall. It shows how much return you get for the pain of the worst drawdown.",
           formula("Calmar = CAGR / max drawdown = 101.7% / 5.23% = 19.4   (benchmark 24.4 / 22.0 = 1.1)"))]
S += [term("Value at Risk (VaR)", "A loss level that is exceeded only on a small share of days. "
           "VaR 95% = −0.89% means: on 95 days out of 100 the platform loses less than 0.89%; on about 5 days in 100 it loses more.",
           formula("Historical VaR 95% = the 5th percentile of all daily returns = −0.89%",
                   "VaR 99% = the 1st percentile = −1.67%"))]
S += [term("CVaR (expected shortfall)", "VaR says where the bad days start; CVaR says how bad they are on average. It is the average return on the days worse than the VaR.",
           formula("CVaR 95% = average of the daily returns below −0.89% = −1.41%", "CVaR 99% = average of the daily returns below −1.67% = −2.26%"))]
S += [P("<b>Why four VaR methods?</b> We checked the historical VaR against three formulas: the normal (bell curve), the Student-t (fat tails, ν = 5.9) "
        "and Cornish-Fisher (corrects for skew and fat tails). Stock returns have fatter tails than a bell curve, so the normal VaR understates the 99% loss "
        "(−1.55% against −1.67% actual) while the Student-t is close (−1.74%).", "body")]
S += [Spacer(1, 10)]

# ================================================================== 6 MONTE CARLO + 7 CONTROLS
S += page("6 · MONTE CARLO", "10,000 simulated years", "SLIDE 7")
S += [P("The backtest is only one path of history. Monte Carlo asks: if the days had come in a different order, how different could a year have been?")]
S += [P("<b>How we did it (bootstrap):</b> (1) take the 943 real daily returns of the platform; (2) build one simulated year by drawing 252 of them at random, with replacement; (3) compound them and record that year's return and maximum drawdown; (4) repeat 10,000 times and read the percentiles.")]
S += [grid([["Result of 10,000 simulated years", "Worst 5%", "Median (middle)", "Best 5%"],
            ["One-year return", "+64%", "+102%", "+148%"],
            ["Maximum drawdown in the year", "7.1%", "4.2%", "2.5%"],
            ["Share of years ending in a loss", "0 of 10,000", "", ""]], [7.0, 3.3, 3.4, 3.3])]
S += [P("<b>Limitation (say it if asked):</b> drawing days at random ignores that bad days tend to cluster together, so the real worst case can be worse. "
        "That is why we also report the historical drawdown and the stress tests.", "small")]
S += page("7 · RISK CONTROLS", "Regime filter, RL sizing and the risk gate", "SLIDE 7")
S += [term("Regime filter", "A 'regime' is the market's mood: calm or stressed. In stressed markets losses are bigger, so the platform holds less. We detect it three ways:"),
      grid([["Method", "How it decides", "What we found (2023–2026)"],
            ["200-day moving average (used for the momentum rule)", "Stressed if the market index is below its average of the last 200 days",
             "Calm on 86% of days: +32% a year. Stressed on 14%: −24% a year, with 26% volatility"],
            ["Statistical Jump Model", "Clusters days by return and volatility features, with a penalty for switching too often",
             "Calm volatility 14%, stressed 21%; switches only 16 times"],
            ["Hidden Markov Model (HMM)", "A probability model with two hidden states, each with its own mean and volatility",
             "Calm volatility 11%, stressed 21%"]], [4.3, 6.2, 6.5]),
      P("<b>The rule:</b> when the market is below its 200-day average, the momentum rule moves <b>half its money to cash</b>. "
        "All three detectors use only past data (no look-ahead) and were fitted before 2023.")]
S += [term("RL position sizing (DQN)", "A reinforcement-learning agent looks each morning at the regime, recent profit and loss and market features, "
           "and picks how much of the AI money to use: 25%, 50%, 75% or 100%. It was trained to maximise long-run growth (Kelly / log-growth reward). "
           "On average it used 85%, and it cut the AI model's volatility from 21.1% to 18.5%.")]
S += [term("Independent risk gate and kill switch", "Every order is checked against position size, total exposure and daily-loss limits before it is sent. "
           "The kill switch stops all trading at once. Automated tests check that both work.")]
S += [PageBreak()]

# ================================================================== 8 COSTS
S += page("8 · COSTS AND SLIPPAGE", "What a trade really costs in India", "SLIDE 8")
S += [P("Every trade's return in the backtest already has these charges taken out. Example: one intraday trade of ₹62,500 (buy and sell)."),
      grid([["Charge", "Rule", "₹"],
            ["Brokerage", "₹20 or 0.03% per order, whichever is lower (two orders)", "37.50"],
            ["STT (securities transaction tax)", "0.025% of the sell value", "15.62"],
            ["Exchange fee", "0.00297% of buy + sell value", "3.71"],
            ["SEBI fee", "₹10 per crore of turnover", "0.12"],
            ["Stamp duty", "0.003% of the buy value", "1.88"],
            ["GST", "18% of brokerage + exchange fee + SEBI fee", "7.44"],
            ["Total", "66.28 / 62,500 = 0.106% = 10.6 bps for the round trip", "66.28"]], [5.0, 9.6, 2.4]),
      P("Delivery trades (the momentum rule, held for about a month) pay 0.1% STT on both sides, so we charge them 12 bps per side, which also includes slippage.", "small")]
S += [term("Slippage", "The difference between the price you planned to trade at and the price you actually get. "
           "It comes from the bid-ask spread and from your own order pushing the price. It is a hidden cost not shown on the broker's bill.")]
S += [term("Slippage stress test", "We don't know the exact slippage in advance, so we add extra cost and see when the strategy stops working. "
           "On every day with trades, we subtract 2 × extra bps (buy side + sell side) from each trade's return and recompute everything.",
           grid([["Extra slippage per side", "None", "+5 bps", "+10 bps", "+20 bps"],
                 ["AI model CAGR", "136.7%", "92.0%", "55.7%", "2.3%"],
                 ["Sharpe ratio", "4.76", "3.63", "2.50", "0.21"],
                 ["Maximum drawdown", "6.5%", "7.7%", "11.6%", "34.3%"]], [5.0, 3.0, 3.0, 3.0, 3.0]),
           P("Reading: with 10 bps of extra slippage on each side the Sharpe is still 2.50, well above the benchmark's 1.38. "
             "At about 20 bps per side the profit disappears. So execution cost is the main risk, and we say so openly."))]
S += [Spacer(1, 4), say("Every result already pays brokerage, STT, exchange and SEBI fees, stamp duty and GST. We then added extra slippage on top: the edge survives 10 bps per side and breaks even near 20.")]
S += [PageBreak()]

# ================================================================== 9 LATENCY
S += page("9 · LATENCY", "How we measured speed", "SLIDE 9")
S += [P("<b>Latency</b> is the time from giving the model its input to getting its answer. The organisers asked for it to be measured in a consistent environment, so all timings come from one script, one machine and one method.")]
S += [P("<b>The method, step by step</b> (run live with <font face='Body'>review3\LATENCY_TEST</font>, about 16 seconds):"),
      P("1. Load one real trading day's data and all trained models into memory."),
      P("2. <b>Warm up</b>: run each stage 200 times without timing, so the numba compiler, CPU caches and memory are ready. The first run of compiled code is always slow and is not a fair measure."),
      P("3. Run each stage <b>1,000 times</b>. For each run, read a nanosecond clock before and after (Python <font face='Body'>time.perf_counter_ns</font>)."),
      P("4. Report the <b>median</b> and the <b>99th percentile</b> of the 1,000 timings, in microseconds.")]
S += [formula("latency of one run = clock after − clock before", "1 ms = 1,000 µs (microseconds)")]
S += [term("Why median and 99th percentile?", "The <b>median</b> is the typical time: half the runs are faster, half slower. It ignores a rare slow run caused by Windows doing something else. "
           "The <b>99th percentile</b> is the near-worst case: only 1 run in 100 was slower. A trading system must be fast in the bad case too, so we report both.")]
S += [grid([["Stage", "What is timed", "Median", "99th pct."],
            ["One stock, LightGBM", "One stock's 62 features → one score", "19 µs", "24 µs"],
            ["One stock, all three models", "LightGBM + MLP + LSTM for one stock", "161 µs", "294 µs"],
            ["RL sizing (DQN)", "Market state → exposure 25–100%", "22 µs", "35 µs"],
            ["Decision at the open", "Pick the top stocks, size them, compute order quantities", "41 µs", "52 µs"],
            ["Whole market", "Score every stock with all models, select and size", "3.2 ms", "4.1 ms"]], [4.2, 7.4, 2.7, 2.7])]
S += [term("How we made it fast, and the proof it is the same", "The original engine uses pandas, the LightGBM library and PyTorch. We compiled the LightGBM trees to machine code with numba "
           "and rewrote the MLP, LSTM and DQN as plain NumPy matrix maths, with the same trained weights. The live test times both engines on 30 unseen days: "
           "17.9 ms against 3.9 ms per day, <b>4.6× faster</b>, and both pick exactly the same 8 stocks with the same capital on <b>30 of 30 days</b>.")]
S += [term("Throughput and training time", "<b>Throughput</b> = how many predictions per second when scoring a large batch = rows ÷ seconds. "
           "In the live test: MLP about 1,000,000 per second, LightGBM about 277,000, LSTM about 163,000. <b>Training time</b> = wall-clock time to train a model on all four walk-forward folds: "
           "from 3.9 s (logistic regression) to 41 s (random forest); 2 min 21 s for all six.")]
S += [P("<b>Environment:</b> one Windows 11 laptop, Intel Core i5-1340P (16 threads), no GPU, Python 3.11, a single process. "
        "These are not exchange-colocated speeds; they show the models are light enough to run on ordinary hardware well before the 09:15 open.", "small")]
S += [PageBreak()]

# ================================================================== 10 VALIDATION
S += page("10 · VALIDATION", "Why the backtest can be trusted", "SLIDE 10")
S += [term("Walk-forward testing", "Train on the past, test on the next year, then move forward and repeat. The model never sees the year it is tested on.",
           grid([["Fold", "Train on", "Test on (unseen)"],
                 ["1", "2022", "2023"], ["2", "2022–2023", "2024"], ["3", "2022–2024", "2025"], ["4", "2022–2025", "2026 (to 29 Oct)"]], [3.0, 7.0, 7.0]),
           P("Putting the four test years together gives 943 out-of-sample trading days. This is how a model would actually be used: retrained each year, then traded live."))]
S += [term("No look-ahead", "Look-ahead means accidentally using information from the future (for example, today's closing price to decide today's morning trade). "
           "We prevent it in three ways: every feature uses only data known before 09:08 IST; scalers and fill-in values are calculated on training years only; "
           "the regime detectors only use past days.")]
S += [term("Tuning kept away from the test", "Model settings were chosen on 2023 only. The setting we use ranks 6th of 18 on that year — "
           "we picked a stable, regularised setting instead of the one with the best backtest, to avoid over-fitting.")]
S += [term("Reproduced", "Re-training all six models from scratch (step 6 of the demo) gives the same metrics. 53 of 53 automated tests pass.")]
S += [term("Limits we state openly", "• <b>Survivorship bias:</b> we use today's NIFTY 500 list. Companies that dropped out of the index before 2026 are missing, which can make past results look better. "
           "<br/>• <b>Simulated fills:</b> trades are filled at historical prices, not through a live broker. "
           "<br/>• <b>Cost sensitivity:</b> the edge disappears near 20 bps of extra slippage per side.")]
S += [Spacer(1, 4), say("Every number is from years the model had not seen. We also tell you the limits: the stock list has survivorship bias, fills are simulated, and the result depends on execution cost.")]
S += [PageBreak()]

# ================================================================== 11 Q&A
S += page("11 · JURY QUESTIONS", "Short answers to likely questions", "ALL SLIDES")
QA = [
    ("Your accuracy is only 53%. Is that good?", "Yes, for daily stock returns. Markets are close to random day by day, and published research reports 51–55%. "
     "We don't trade every prediction: we trade the top-ranked stocks, whose precision and returns are much higher (top 10%: +27.7 bps per trade)."),
    ("A Sharpe of 5.69 looks too high. Why should we believe it?", "It is walk-forward, out of sample and after all charges. It is high because the AI trades are intraday "
     "(no overnight risk) and the platform mixes two different strategies. We also show where it breaks: Sharpe falls to 2.5 with 10 bps extra slippage, and to 0.2 with 20 bps."),
    ("What is the difference between VaR and maximum drawdown?", "VaR is about a single day: on 95% of days the loss is less than 0.89%. Max drawdown is about a period: "
     "the worst peak-to-low fall over the whole test, 5.2%."),
    ("Why is recall higher than precision?", "The models predict 'profit' more often than 'loss' (59–66% of the time), so they catch most of the real winners (recall 61–69%) "
     "but some 'profit' calls are wrong (precision about 54%)."),
    ("What does an IC t-statistic of 18 mean?", "The average daily ranking skill is 18 standard errors above zero. Above 2 is already significant, so the chance that this is luck is practically zero."),
    ("Is latency measured fairly?", "Yes: one machine, one process, warm-up first, then 1,000 timed runs per stage, reporting the median and the 99th percentile."),
    ("What does the regime filter actually do?", "When the market is below its 200-day average, the momentum rule keeps half its money in cash. In those periods the market fell 24% a year."),
    ("Why not use LightGBM alone if it earned the most?", "The hybrid with RL sizing has lower volatility (18.5% against 21.3%) and does not depend on a single model. "
     "We prefer steadier returns to the single best backtest."),
    ("What is Monte Carlo telling us?", "Reshuffling the real daily returns into 10,000 possible years, the median year returns +102% with a 4.2% drawdown, and no year ended in a loss. "
     "It assumes days are independent, so we treat it as a guide, not a promise."),
]
for q, a in QA:
    S += [KeepTogether([P(q, "h3"), P(a)])]

doc = SimpleDocTemplate(str(OUTP), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.8 * cm,
                        title="Lakshmi — Review 3 explained", author="Team Lakshmi")
doc.build(S, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUTP)
dl = Path.home() / "Downloads" / OUTP.name
try:
    shutil.copy(OUTP, dl); print("copied to", dl)
except OSError as e:
    print("copy to Downloads failed:", e)
