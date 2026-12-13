---
title: Lakshmi
emoji: 📈
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# AstraQuant X 2026 — Prep Notes

24-hour Intelligent Trading & Applied AI Hackathon · KL University, Aziz Nagar
**Starts 13 Nov 2026, 8:30 AM → ends 14 Nov 2026, 8:30 AM**

---

## 1. Environment (already set up)

The virtual environment lives **outside OneDrive** (so OneDrive doesn't try to sync thousands of library files):
`C:\Users\sreeu\venvs\astraquant`

Activate in PowerShell:
```powershell
C:\Users\sreeu\venvs\astraquant\Scripts\Activate.ps1
```
If PowerShell blocks the script, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

Installed: numpy, pandas, scipy, scikit-learn, lightgbm, xgboost, statsmodels, torch (CPU), matplotlib, plotly, streamlit, ta, joblib, pyarrow, jupyter, hmmlearn. (Verified: all import, LSTM + HMM run.)

Install anything extra with: `python -m pip install <name>` (plain `pip` is not on PATH).

Run a dashboard: `streamlit run app.py`

## 2. Suggested folder layout (create on the day)

```
data/          <- market data copied in from the team's shared folder
notebooks/     <- EDA / experiments
src/           <- features.py, labels.py, models.py, backtest.py, risk.py, latency.py
models/        <- saved trained models (.pkl / .pt)
reports/       <- charts, metrics tables for slides
app.py         <- Streamlit dashboard (live replay demo)
slides/        <- review presentations
```

---

## 3. Marks checklist (tick as you go)

### Review 1 — Problem & Research Design (20)
- [ ] Problem statement + market relevance (4)
- [ ] Literature review + existing strategies (3)
- [ ] Dataset identification + understanding (4) — source, frequency, date range, rows, columns, missing values
- [ ] AI/ML/DL methodology (5) — baselines → tree model → deep model
- [ ] Math formulation + architecture diagram (4)

### Review 2 — Model Development (35)
- [ ] Preprocessing + feature engineering (5)
- [ ] Mathematical / statistical modelling (5) — stationarity (ADF), return distribution, volatility
- [ ] AI/ML/DL model (10)  ← biggest R2 item
- [ ] Buy/Sell/Hold signal generation (5)
- [ ] Training, testing, tuning (5) — walk-forward, hyperparameter search
- [ ] Working Python code (5)

### Review 3 — Performance & Final Demo (45)
- [ ] Prediction results (8) — Accuracy, Precision, Recall, F1, confusion matrix
- [ ] Profitability (10)  ← biggest single item — Net Profit, ROI, Sharpe, vs baselines
- [ ] Risk + transaction costs (6) — Max Drawdown, Volatility, fees + slippage included
- [ ] Efficiency + latency (6) — inference µs/prediction, throughput, training time
- [ ] Backtesting + validation (5) — walk-forward, out-of-sample
- [ ] Live demo / deployment (6) — Streamlit replay dashboard
- [ ] Innovation, presentation, Q&A (4)

> **Organiser note:** accuracy alone will NOT decide the winner. Results must include transaction costs, slippage and risk. Latency must be measured in a consistent environment.

---

## 4. Formulas for the math slide

| Item | Formula |
|---|---|
| Log return | r_t = ln(P_t / P_{t-1}) |
| Label (cost-aware) | Buy if r_{t+h} > c, Sell if r_{t+h} < −c, else Hold (c = fees + slippage) |
| Strategy return | R_t = pos_{t-1} · r_t − c · \|pos_t − pos_{t-1}\| |
| Net profit | Σ R_t × capital |
| ROI | (Final equity − Initial) / Initial |
| Sharpe (annualised) | mean(R) / std(R) × √N   (N = bars per year) |
| Volatility | std(R) × √N |
| Max drawdown | max_t (peak_t − equity_t) / peak_t |
| Win rate | winning trades / total trades |
| Profit factor | Σ gross profits / \|Σ gross losses\| |
| Vol-target sizing | pos = signal × (σ_target / σ̂_t), capped |
| Classification loss | Cross-entropy: −Σ y_k log p_k |
| Latency | median & p99 of per-prediction time (µs); throughput = predictions / sec |

## 5. Literature to cite (R1, 3 marks)
- Avellaneda & Stoikov (2008) — High-frequency trading in a limit order book
- Almgren & Chriss (2000) — Optimal execution of portfolio transactions
- Fischer & Krauss (2018) — Deep learning with LSTM networks for financial market predictions
- Gu, Kelly & Xiu (2020) — Empirical asset pricing via machine learning
- Zhang, Zohren & Roberts (2019) — DeepLOB: deep CNNs for limit order books
- López de Prado (2018) — Advances in Financial Machine Learning (triple-barrier labels, purged CV)

## 6. Likely Q&A — have an answer ready
- How did you avoid look-ahead bias / data leakage? (walk-forward, features use only past data, scaler fit on train only)
- Why not random train/test split? (time-series ordering)
- What happens to profit if costs double? (show cost-sensitivity chart)
- Why this model over LSTM / over LightGBM? (accuracy vs latency trade-off)
- Is the Sharpe realistic? Over how many trades? Out of sample?
- How would this run live? (streaming features → model → risk check → order)

## 7. CHOSEN APPROACH — "RegimeGuard"

**Title:** Regime-Aware, Cost-Aware Meta-Labelling Ensemble for Intraday Trading

**Problem:** ML trading models look accurate but lose money after fees/slippage because they over-trade and ignore market regime. We build a system that only trades when the expected edge beats the cost, sized by risk.

**Pipeline**
1. **Features** — returns (multi-lag), realised volatility, RSI/MACD/Bollinger, volume z-score, order-flow imbalance (if LOB available), time-of-day.
2. **Regime layer (statistics)** — **Statistical Jump Model** (k-means with a jump penalty, solved by dynamic programming) as the main regime filter, with a 2–3 state Gaussian HMM as the comparison baseline. Shu, Yu & Mulvey (2024, arXiv 2402.05272) found jump-model regimes beat HMM and buy-and-hold on return, Sharpe and max drawdown. Regime becomes a feature and a risk switch (cut exposure in the bad regime).
3. **Cost-aware triple-barrier labels** — take-profit / stop-loss = k·σ_t, time barrier h bars; a move only counts if > fees + slippage (idea from TLOB: threshold = spread).
4. **Primary models** — baselines (buy & hold, MA crossover, logistic regression) → LightGBM → LSTM / 1D-CNN. Report all side by side.
5. **Meta-labelling (secondary model)** — predicts "will this primary signal be profitable after costs?" → trade / skip + confidence. Cuts turnover = protects profit after costs.
6. **Risk layer** — position = signal × meta-probability × (σ_target / σ̂_t), cap; no new trades in volatile regime; daily max-loss stop.
7. **Validation** — walk-forward with purge/embargo; out-of-sample test set never touched.
8. **Latency** — µs per prediction (median, p99), throughput, LightGBM vs LSTM trade-off table.
9. **Demo** — Streamlit replay: live ticks → signal → regime → equity curve, drawdown, cost slider.

**Headline result slide:** "Primary model alone: Sharpe X before costs → Y after costs. With meta-labelling + regime filter: turnover ↓ Z%, Sharpe after costs ↑." Ablation table = innovation marks.

**Why it beats the alternatives**
| Approach | Weakness vs rubric |
|---|---|
| Plain LSTM price prediction | Accuracy-only trap; organiser explicitly penalises it |
| DeepLOB / TLOB transformers | Needs order-book data; slow on CPU (latency marks); LOBCAST benchmark shows big out-of-sample drops |
| Reinforcement learning (DQN/PPO) | Unstable to train in 24 h, hard to defend in Q&A |
| **RegimeGuard** | Hits every row: math (HMM, barriers, sizing), ML + DL, costs, risk, latency, backtest, demo |

**Key papers behind it**
- López de Prado (2018) — triple-barrier labels, meta-labelling, purged CV
- Berti & Kasneci (2025) TLOB — cost/spread-based labelling (arXiv 2502.15757)
- Briola, Bartolucci & Aste (2024) — accuracy ≠ tradable signal (arXiv 2403.09267)
- Prata et al. (2024) LOBCAST — DL models degrade out-of-sample (arXiv 2308.01915)
- Lim, Zohren & Roberts (2019) — DL momentum; profits vanish above ~4–5 bps cost (arXiv 1904.04912)
- Hamilton (1989) — regime-switching models (HMM foundation)
- Shu, Yu & Mulvey (2024) — jump models beat HMM for downside-risk reduction (arXiv 2402.05272)
- Moreira & Muir (2017, J. Finance) — volatility-managed portfolios: Sharpe +25% on market, +50–100% on factors
- Joubert (2022, J. Financial Data Science 4(3)) — meta-labelling theory: higher Sharpe, lower drawdown
- Gu, Kelly & Xiu (2020) — ML in asset pricing; trees/NNs beat linear models
- Fischer & Krauss (2018) — LSTM for market prediction

**Extra library needed:** `python -m pip install hmmlearn`

## 8. Day-of timeline
| Hours | Focus |
|---|---|
| 0–3 | Problem, load data, R1 slides + math |
| 3–12 | Features, baselines, ML/DL models, signals, cost-aware backtest (R2) |
| 12–18 | Tuning, risk layer, latency benchmark, metrics table |
| 18–22 | Streamlit dashboard, final slides |
| 22–24 | Rehearse demo, Q&A prep, record backup demo video |

## 9. Pre-test findings (13 Nov, on kotakn 1-min data, walk-forward OOS 2023 → Oct 2026, 3 bps/side cost)

| Test | Best variant | Return | Sharpe | Max DD | Gross edge vs cost |
|---|---|---|---|---|---|
| 5-min, 10 stocks, 30-min hold | meta + JM regime | −20% | −5.5 | 20% | 0.6 bps vs 6 bps |
| 15-min, 10 stocks, 2-hr hold | meta + JM regime | −11% | −2.7 | 11% | 0.9 bps vs 6 bps |
| Daily, NIFTY 50, 09:45→15:20 | time-series ML | −15% | −0.55 | 27% | 4.3 bps vs 6 bps |
| Daily, NIFTY 50, long-short top/bottom 5 | + JM regime | −26% | −1.14 | 35% | 2.4 bps vs 6 bps |
| Intraday momentum (first 30 min → last 30 min) | — | −42% | −4.9 | 43% | 0.3 bps vs 6 bps |
| Buy & hold, NIFTY 50 equal-weight | — | +76% | 1.22 | 17% | — |

Takeaways: models find real but tiny signal (zero-cost Sharpe 0.7–2.2; rank IC 0.013, t = 2.3), costs wipe it out.
Meta-labelling and regime filter consistently cut losses and drawdown — that is the defensible result.
Scripts + outputs: `pretest/` (regimeguard_test.py, daily_test.py, results/).

### FinBERT news-sentiment test (ProsusAI/finbert, 44,656 Google News headlines, 477 NIFTY 500 stocks, Nov 2025 → Oct 2026)

| Strategy (3 bps/side intraday, 12 bps/side delivery) | Return | Sharpe | Max DD |
|---|---|---|---|
| FinBERT long/short, open → close, all headlines | −16% | −1.43 | 22% |
| FinBERT, relevant headlines only | −18% | −1.32 | 25% |
| FinBERT, relevant, ZERO cost | −7% | −0.40 | 18% |
| Lexicon sentiment (baseline) | −36% | −3.05 | 37% |
| FinBERT 5-day swing | −15% | −2.62 | 16% |
| Buy & hold NIFTY 500 EW | −0.4% | 0.06 | 14% |

Key finding: news is priced in at the OPEN. Strong-positive headlines → +39 bps opening gap, then −2 bps open→close; FinBERT vs gap rank-corr +0.085, vs open→close −0.015.
FinBERT beats the lexicon (−16% vs −36%) but has no tradable intraday edge with date-only timestamps. Needs real-time news before the open.
FinBERT speed on CPU: 27 headlines/s batch, 76 ms per headline (too slow for HFT path; fine for pre-market scoring).

### Monthly momentum portfolio (NIFTY 500, top 20, 12 bps/side, Nov 2022 → Oct 2026)

| Strategy | Total | CAGR | Sharpe | Max DD | 2023 | 2024 | 2025 | 2026 YTD |
|---|---|---|---|---|---|---|---|---|
| Momentum top 20 | +161% | 27.9% | 1.13 | 30% | **+97%** | +23% | −4% | +15% |
| + 200-DMA regime | +141% | 25.3% | 1.14 | 25% | +92% | +23% | −5% | +11% |
| + Jump-Model regime | +74% | 15.2% | 0.84 | 27% | +40% | +19% | −3% | +8% |
| NIFTY 500 EW buy & hold | +139% | 25.0% | 1.41 | 21% | +62% | +37% | +7% | 0% |

⚠ Survivorship bias: universe = TODAY's NIFTY 500 list, which inflates every number above (EW buy & hold +62% in 2023 is far above the real index). Momentum did NOT beat buy & hold on Sharpe here.

### Disciplined variant search (16 paper-backed variants, selected on 2023–25 Sharpe, 2026 untouched)
Selected: **vol-adjusted momentum top 20 monthly + 200-DMA filter** → 2023–25: CAGR 33.6%, Sharpe 1.40, MaxDD 25% (2023 +81%, 2024 +43%, 2025 −9%) → **2026 YTD hold-out: +10.5%, Sharpe 0.75, MaxDD 9.3%** vs market −0.1%.
No variant reached 60% YTD in 2026 (best in hindsight: weekly momentum +28.5%). Full table: `pretest/results/variant_search/variants.csv`.

### Replication: Yaqin et al. 2026 (VUBETA) — FinBERT + RSI<40 + MA20 pullback + MA50 trend, exit at first profitable close
Paper (30 NASDAQ stocks, Feb 2024–Feb 2026): FinBERT +123%, Sharpe 2.01, MaxDD 25%.
Ours (NIFTY 500, Nov 2025–Oct 2026, 0.12%/side):
| Variant | Return | Sharpe | MaxDD | Trades | Win rate |
|---|---|---|---|---|---|
| Paper rules exactly | −9.8% | −0.21 | 20% | 54 | 83% |
| Strict no-look-ahead (news d → trade d+2 open) | +21.9% | 1.05 | 18% | 51 | 86% |
| + 5% stop-loss | −19.6% | −1.03 | 21% | 54 | 69% |
| RSI+MA only (no sentiment) | −9.4% | −0.50 | 16% | 1545 | 81% |
| Buy & hold EW | −0.4% | 0.06 | 14% | — | — |
High win rates are an artefact of "hold until profitable" exit (losers held, 3–5 still open at end). 51–54 trades = too few to trust; the +21.9% is not distinguishable from luck.

### Model D v6 at 1x (no leverage) — bar replay, quarterly walk-forward, 2023 → 29 Oct 2026 (script: pretest/model_d_1x.py)
| Year | Compounded | Sharpe | Max DD | Win days |
|---|---|---|---|---|
| 2023 | +250% | 5.2 | 7.8% | 62% |
| 2024 | +368% | 5.8 | 8.9% | 65% |
| 2025 | +259% | 5.7 | 6.0% | 61% |
| 2026 (to 29 Oct) | +193% | 5.8 | 7.0% | 66% |
| All (3.8 yrs) | Rs 10k → Rs 17.3 lakh (CAGR 296%) | 5.6 | 8.9% | 63% |
Avg trade +0.50% net; 46/46 months positive. Extra slippage per side: +5 bps → CAGR 211%, +10 bps → 144%, +20 bps → 50% (Sharpe 1.7).
Caveats: 2021–22 is training data (no 5th year); replay fills at the open, tiny capital, today's NIFTY 500 list, many research rounds on the same data.

## 10. PS16 build: ML / DL / RL model zoo on Model D (pretest/models_zoo.py, dashboard pretest/app.py)
Same 62 pre-open features, same portfolio rule (pool 30 → gap-up → short top 8, 1x), yearly walk-forward 2023–2026.

| Model | Family | Acc | F1 | AUC | Pick win % | CAGR | Sharpe | MaxDD | Latency µs |
|---|---|---|---|---|---|---|---|---|---|
| Logistic Regression | ML linear | .534 | .589 | .542 | 58.4 | 109% | 3.7 | 8.3% | 1713 |
| Random Forest | ML bagging | .537 | .606 | .546 | 59.7 | 103% | 3.4 | 10.6% | 43197 |
| XGBoost | ML boosting | .536 | .601 | .545 | 60.3 | 125% | 4.5 | 6.3% | 6823 |
| LightGBM | ML boosting | .529 | .575 | .535 | 60.4 | 205% | 5.4 | 7.3% | 157 |
| Model D HGB tree | ML | .520 | .474 | .534 | 61.3 | 230% | 5.4 | 8.3% | — |
| MLP | DL | .536 | .589 | .545 | 60.5 | 177% | 4.8 | 6.7% | 189 |
| LSTM (5-day seq) | DL | .533 | .576 | .544 | 60.2 | 157% | 4.4 | 8.4% | 829 |
| Rank ensemble | Ensemble | .525 | .530 | .536 | 60.7 | 161% | 4.6 | 8.0% | — |
| Model D v6 full rules | reference | — | — | — | — | 296% | 5.6 | 8.9% | — |
RL (DQN exposure 0/0.5/1x, trained 2023–24, test 2025–26): CAGR 42%, Sharpe 3.25, MaxDD 4.2% vs always-1x 126%, Sharpe 4.2, MaxDD 6.5% → RL cuts risk but costs return.
Run dashboard: `C:\Users\sreeu\venvs\astraquant\Scripts\streamlit.exe run pretest\app.py`

### Integrated model: LightGBM 50% + MLP 25% + LSTM 25% score, DQN (Kelly reward) sizing 0.25–1x, walk-forward 2023–Oct 2026
Acc .522 | F1 .524 | AUC .532 | pick win 60.8% | CAGR 136.7% | Sharpe 4.76 | MaxDD 6.6% | latency 1.27 ms/stock (LGBM+MLP+LSTM+DQN)
Yearly: 2023 +120%, 2024 +103%, 2025 +171%, 2026 +108%. LightGBM alone (1x): CAGR 205%, Sharpe 5.36, MaxDD 7.3% → integration lowers risk but not return.

## 11. AstraQuant platform (PS16) — how to run
```
astraquant/            package: config, data, features, regime, strategies, risk, backtest, paper, live
run_platform.py        full pipeline -> outputs/   (python run_platform.py [--alloc 0.5])
export_live_features.py  latest 30 days of pre-open features for live inference -> data_cache/
platform_app.py        Streamlit platform (7 pages)
pretest/models/        trained LightGBM, MLP, LSTM, DQN, XGBoost, RF, LogReg
```
1. `C:\Users\sreeu\venvs\astraquant\Scripts\python.exe run_platform.py`
2. `C:\Users\sreeu\venvs\astraquant\Scripts\streamlit.exe run platform_app.py`

Platform result (50% AI sleeve + 50% momentum, Rs 10 lakh, 2023-01-02 → 2026-10-29, no leverage):
CAGR 101.7% · Sharpe 5.69 · Sortino 8.90 · MaxDD 5.2% · win days 65.5% · Rs 10 L → Rs 138 L.
Yearly: 2023 +99%, 2024 +74%, 2025 +106%, 2026 YTD +93%.

### Low-latency engine (astraquant/fastpath.py) — same signals, microseconds
LightGBM trees flattened + numba-compiled; MLP/LSTM/DQN as NumPy maths with trained weights; no pandas/sklearn on the hot path.
Verified identical picks + RL exposure on 30/30 unseen days (LightGBM bit-identical, MLP/LSTM within 1e-6).
Warm latency (isolated process): auction critical path 40 µs · single stock LightGBM 17 µs · single stock all 3 models 102 µs ·
DQN 21 µs · full 200-stock universe 5.5 ms (≈27 µs/stock; was 88 ms). Table: outputs/latency_fastpath.csv

## 12. AstraQuant Terminal (FastAPI + web UI, replaces Streamlit for the demo)
Start: double-click `start_terminal.cmd` (or `python -m uvicorn server.app:app --port 8600`) → open http://localhost:8600
```
server/app.py   FastAPI: REST API over the astraquant engine + WebSocket /ws/replay (live paper trading)
web/            index.html, styles.css, app.js  (Plotly bundled locally - works offline)
```
Pages: Dashboard · Live AI Signals (runs saved models, µs pipeline) · Paper Trading (WebSocket replay, play/pause/scrub)
· Backtest Lab (re-runs strategies, compares with previous run) · Model Zoo · Risk Monitor · Stock Explorer · Research Log.
ASTRA_PUBLIC=1 (default) hides trade direction, entry filter, universe rule and base model in the UI. Set ASTRA_PUBLIC=0 for the full internal view.

## 13. Institutional layer (security, risk control, AI ops, execution, data quality, governance, reliability)
Code: `astraquant/inst/` (engine) + `server/inst_api.py` (API, auth middleware) + `web/ops.js` (9 operations pages). Tests: `tests/`.

**First start.** All `/api` routes and the replay WebSocket now need a signed-in user. On first start the server creates the
Super Admin `admin` with a random password written to `%LOCALAPPDATA%\AstraQuant\secrets\initial_admin.txt` (never printed).
Sign in, change the password (Security Center), enable MFA, create users for the other roles, then delete that file.

**Where state lives.** `ASTRA_DATA_DIR` (default `%LOCALAPPDATA%\AstraQuant`, outside OneDrive): `astraquant.db` (SQLite, WAL),
`secrets\master.key` (32 random bytes; or set `ASTRA_MASTER_KEY`), `backups\`, `model_store\` (versioned model copies).
Schema changes are numbered SQL files in `astraquant/inst/migrations/` applied at start-up (checksummed; an edited applied
migration stops the server). The NSE source folder is only ever read.

| Module | Implemented | Partial / not available |
|---|---|---|
| 1 Security | JWT (HS256, 15 min) + rotating httpOnly refresh cookie with reuse detection; PBKDF2-SHA256 passwords + policy; TOTP MFA; 6 roles / 11 permissions enforced server-side; lockout (5 fails / 15 min); login + API rate limits; optional IP allow-list; idle (30 min) + absolute (12 h) session expiry; session revocation; Fernet-encrypted broker-credential vault (write-only); suspicious-login heuristics; security headers + CSP; audit of every auth event; Security Center page | TLS: run with `deploy/make_tls_cert.py` + uvicorn `--ssl-*` (self-signed) or a reverse proxy. Secrets manager is file/env based, not a cloud KMS |
| 2 Risk | Independent controller (never sees model scores) approves / resizes / rejects every order: order value, position, gross exposure (no leverage), sector, ADV participation, min liquidity, daily-loss and drawdown breakers, regime scaling, portfolio VaR99; historical / parametric / Cornish-Fisher / Monte-Carlo VaR & CVaR; historical + hypothetical stress; correlation; liquidity; utilisation; kill switch (blocks orders, cancels pending simulated orders, disables automation, recovery needs approval); limit changes via approval | Kill switch cannot liquidate: the simulated broker has no liquidation and it says so |
| 3 AI | Exact TreeSHAP per signal (LightGBM `pred_contrib`, sums to the prediction), confidence (score percentile + model agreement, OOD-penalised) with historical decile win-rate calibration, OOD score vs training scaler stats, feature drift (SMD / spread ratio), prediction drift (PSI), concept drift (60-day rank IC vs 2023-25 baseline), monthly evaluation, sha256 model registry, approval-gated promotion / rollback, inference refuses mismatching model files | Automated retraining is not wired (needs the training feature store of `pretest/models_zoo.py`) |
| 4 Execution | Indian charges (brokerage, STT, exchange, SEBI, stamp, GST - configurable), Corwin-Schultz spread from 1-min bars, square-root impact, liquidity, expected exit cost and net edge, guardrails, MARKET / TWAP / VWAP (historical volume profile) child orders filled on real 1-minute bars with a participation cap (real partial fills), idempotent `client_order_id`, lifecycle events, quality score, high-value orders need approval | Paper / shadow only. Smart order routing has only NSE data (BSE not connected). Live broker adapter needs broker API + credentials |
| 5 Data quality | Missing rows/candles, duplicates, OHLC rules, non-positive prices, unexplained jumps vs NSE split/bonus records, abnormal volume, out-of-session / weekend bars, special sessions, daily-vs-minute reconciliation, freshness vs the traded day, feed circuit breaker, dataset fingerprints (versions), 0-100 score, gate that blocks orders (override only by approval, never for a feed outage) | Holiday list is the consensus calendar unless `nse_holidays.csv` is placed in the data dir; automatic feed recovery = retry + circuit breaker (no live feed) |
| 6 Dashboards | 9 new pages in the existing terminal; every metric from the API, labelled BACKTEST / SIMULATED / PAPER / SHADOW / LIVE | No live-trading data exists |
| 7 Portfolio | Equal / inverse-vol / risk-parity / min-variance / shrunk max-Sharpe (Ledoit-Wolf), risk contributions, attribution, utilisation, what-if block-bootstrap simulator with crash / stressed-regime / high-vol scenarios, vol target, drawdown stop, assumptions + uncertainty bands, digital twin, allocation changes via approval | Only two strategy sleeves exist, so optimisation is between two return streams |
| 8 Strategy lab | Registry + versions + parameters, profiles, leaderboard, walk-forward by year, sensitivity grid with IS/OOS rank correlation, block-bootstrap robustness, decay detector, shadow trading, live(paper)-vs-backtest, research journal, deployment via approval | Parameter re-runs are implemented for the momentum strategy (AI sleeve re-training not wired) |
| 9 Governance | Append-only hash-chained audit log (DB triggers + verify + CSV/JSON export), per-trade hash-chained decision chain (market data → features → prediction → strategy → risk → execution → order → fill → portfolio), four-eyes approvals for limits, kill-switch recovery, models, strategies, settings, overrides, high-value orders, live activation; compliance control map | The compliance table maps platform controls to SEBI/NSE themes; it is not a claim of regulatory compliance |
| 10 Reliability | Liveness/readiness, per-service health (API, DB, feed, AI, risk, execution, workers), p50/p95/p99 latency, error rates, Prometheus `/metrics` (+ `deploy/prometheus.yml`), resource use, background jobs with run log, scheduled SQLite backups with integrity check + restore test (RPO/RTO), retry + circuit breaker, fail-closed trading on DB / feed / model failures | Single process; no Grafana instance is shipped (queries are in `deploy/prometheus.yml`) |

**Restore** (server stopped): `python -m astraquant.inst.reliability restore <backup.db>` · **Manual backup**: `python -m astraquant.inst.reliability backup`

**Tests:** `C:\Users\sreeu\venvs\astraquant\Scripts\python.exe -m pytest tests -q` (isolated temp data dir; covers the 10 critical scenarios,
auth/RBAC, data validation, execution, migrations, backups, and regression of the original endpoints).

## 13. Statistical tests for Review 2 (pretest/stat_tests.py → outputs/stats/)
Run: `python pretest/stat_tests.py` (~5.5 min). Data: NIFTY 500 daily panel (1 stray 1-stock record on 2022-08-13 removed), 20-stock 1-min sample, platform returns, AI labels.
- Stationarity: log prices non-stationary (index ADF p=0.74; 96% of stocks fail to reject a unit root); log returns stationary (ADF p≈0, KPSS p=0.10; 94% of 450 stocks pass both tests) → model returns, not prices.
- Distribution: not normal (index JB p≈0, excess kurtosis 4.2, skew −1.0; Student-t ν≈3; 1.4% of days beyond 3σ vs 0.27% under a normal distribution; 99% VaR −3.3% empirical vs −2.5% normal; 100% of stocks reject normality) → rank-based features and empirical VaR/CVaR.
- Volatility: clusters (ARCH-LM p=2e-12; 77% of stocks have ARCH effects); GARCH(1,1)-t α=0.28, β=0.67, persistence 0.95, half-life 13 days; vol 22.6% below the 200-DMA vs 14.8% above (Levene p≈0) → regime filter and vol targeting.
- Predictability: weak (Ljung-Box p=0.03, Hurst 0.58, 5-day variance ratio 1.11, p=0.07); 1-min returns lag-1 autocorr −0.08, kurtosis 30; open-30-min vol 2.4× midday (U-shape).
- Labels: 237,397 stock-days, 51.7% positive (balanced).
