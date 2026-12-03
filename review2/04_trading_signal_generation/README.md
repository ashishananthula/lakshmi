# 4 · Trading strategy and signal generation (5 marks)

**Deliverable:** Buy / Sell / Hold signals or trading decisions.

| Script | What it does | Run time |
|---|---|---|
| `generate_signals.py` | Re-creates the platform's morning decisions on 30 unseen 2026 days, plus every momentum rebalance 2023 → Oct 2026, and measures signal quality | ~15 s |

Outputs (`outputs/`):
- `ai_signals_2026.csv`: one row per candidate per day, with every field of the signal
- `ai_signal_summary.csv`: per day: trades, RL exposure, regime, sleeve return
- `momentum_signals.csv`, `momentum_signal_counts.csv`: BUY / SELL / HOLD / REDUCE / ADD at each rebalance
- `signal_quality.json`: realised outcome of the signals
- `signal_schema.json`: what a signal record contains
- `fig_signals.png`

---

## 1. The strategy: two sleeves, 50 / 50 of capital

| | AI intraday sleeve | Momentum sleeve |
|---|---|---|
| Decision | daily, before 09:15 | monthly rebalance |
| Model | LightGBM + MLP + LSTM hybrid, DQN sizing | 6- and 12-month volatility-adjusted momentum + 200-day MA filter |
| Signals | **TRADE / HOLD** | **BUY / SELL / HOLD / REDUCE / ADD** |
| Holding period | open → 14:48, or the stop is hit | about a month |
| Costs | intraday charges and slippage inside every trade's net return | 12 bps per side |

## 2. AI sleeve: the morning pipeline

| Time (IST) | Step | Rule |
|---|---|---|
| 09:00 | Features | 62 features per stock, from data known before the open (folder 1) |
| 09:05 | Predict | LightGBM, MLP and LSTM each score every stock (folder 3) |
| 09:06 | Rank | Hybrid score = 0.50·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM). The top 8 after the entry filters → **TRADE**; every other candidate → **HOLD** |
| 09:07 | Size | DQN reads the regime and recent results and deploys 25 / 50 / 75 / 100% of the sleeve. Each trade gets exposure ÷ 8 of the sleeve; qty = ⌊capital ÷ open price⌋ |
| 09:08 | Risk check | The platform's risk engine independently approves, resizes or rejects each order (cost, liquidity, exposure, data quality, kill switch) |
| 09:15 | Execute | Enter at the open; exit by 14:48 or at the volatility stop |

**What a signal records** (`signal_schema.json`; the platform also stores these):
- signal, rank and hybrid score
- each model's rank
- **confidence**: 1 − std(the three model ranks) / 0.5, where 1 means the three models agree
- regime
- RL exposure, capital and quantity
- top TreeSHAP features (folder 3)
- the risk decision with its reason
- timestamp and model version

## 3. Results on 30 unseen 2026 days (`signal_quality.json`)

**Days:** 30, from 16 Sep to 29 Oct 2026.

**Signals:** 233 TRADE and 667 HOLD among the top 30 candidates each day.

**DQN sizing:** 100% of capital on 25 days and 25% on 5 days.

| Group | Signals | Avg net return per signal | Positive |
|---|---|---|---|
| TRADE | 233 | **+0.19%** | 57.9% |
| HOLD (top-30 candidates not traded) | 667 | +0.24% | 55.9% |
| All stocks (no model) | 5,999 | +0.13% | 52.0% |

- **TRADE vs the market.** TRADE signals beat the average stock by about 0.06% per trade after costs.
- **HOLD candidates.** On these 30 days, the high-ranked candidates that were not traded did slightly better on average, though fewer of them were positive. That says the model's top-30 ranking carries signal, and the extra entry filters did not add return in this short window.
- **Confidence works.** TRADE signals with above-median model agreement earned +0.28% each, against +0.11% for the rest.
- **Sample size.** 30 days is a small sample. The full 2023 → Oct 2026 walk-forward results are in folder 5.

## 4. Momentum sleeve (`momentum_signals.csv`)

**Rebalances:** 66 from 2023 to Oct 2026, with 1,720 signals in total.

| Signal | Count | Meaning |
|---|---|---|
| BUY | 420 | Stock enters the top 20 by momentum |
| SELL | 400 | Stock leaves the top 20 |
| HOLD | 520 | Stays in the top 20 at the rebalance |
| REDUCE | 200 | Weight halved: index fell below its 200-day MA (50% to cash) |
| ADD | 180 | Weight restored: index back above its 200-day MA |

The backtest blotter has 598 buy and 600 sell orders. That is more than 420 / 400 because it also counts the REDUCE and ADD trades as orders.
