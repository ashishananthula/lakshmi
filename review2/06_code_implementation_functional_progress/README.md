# 6 · Code implementation and functional progress (5 marks)

**Deliverable:** working Python implementation.

| Script | What it does | Run time |
|---|---|---|
| `code_inventory.py` | Counts modules, lines, functions, API endpoints, test cases and web pages | ~2 s |
| `run_tests.py` | Runs the full pytest suite and saves a JUnit report | ~3 min |
| `end_to_end_check.py` | Runs the whole pipeline on real data (data → models → signals → fast engine → backtest → outputs) and checks each step | ~20 s |
| `outputs/screenshots/` | 8 screenshots of the running web terminal | – |

---

## 1. What is built (`outputs/inventory_summary.json`, `code_by_area.csv`)

| Area | Files | Lines | What it does |
|---|---|---|---|
| `astraquant/inst/` | 24 | 4,689 | Platform services: login and roles, independent risk engine with kill switch, cost-aware execution simulator, data-quality checks, audit trail, model registry and drift monitoring, health and backups |
| `pretest/` | 13 | 2,652 | Research and **model training**: `models_zoo.py` (6 ML/DL models, walk-forward), `integrate.py` (hybrid + DQN) |
| `web/` | 6 | 1,850 | Web trading terminal (vanilla JS + Plotly + charts), 20 pages |
| `server/` | 2 | 1,500 | FastAPI backend: **110 endpoints** (64 GET, 38 POST, 3 PUT, 3 DELETE, 1 PATCH) and 1 WebSocket |
| `review2/` | 15 | 1,507 | These evidence scripts |
| `astraquant/` (core) | 11 | 801 | Data loader, features, regime models, strategies, live inference, microsecond fast path |
| `tests/` | 4 | 733 | **53 automated tests** |
| **Total** | **79** | **14,487** | 1,852 functions, 41 classes |

Full lists: `code_inventory.csv`, `api_endpoints.csv` and `test_cases.csv`.

## 2. Architecture

```
NSE data (1-min + daily OHLCV, filings, results, delivery, F&O, deals, news)   read-only
      │  astraquant/data.py · review2/01 parsing
      ▼
Feature engine (62 pre-open features)                       astraquant/features.py
      ▼
Models: LightGBM · XGBoost · RF · LogReg · MLP · LSTM        pretest/models_zoo.py  →  pretest/models/
Regime: Jump Model · HMM · 200-day MA                        astraquant/regime.py
Hybrid rank + DQN sizing                                     pretest/integrate.py, astraquant/live.py
      ▼
Signals (TRADE/HOLD, BUY/SELL/HOLD)                          astraquant/strategies.py, inst/pipeline.py
      ▼
Independent risk approval · kill switch                      astraquant/inst/riskctl.py
      ▼
Cost-aware execution (paper / shadow)                        astraquant/inst/execution.py
      ▼
Backtest · paper trading · audit trail                       astraquant/backtest.py, paper.py, inst/audit.py
      ▼
FastAPI (110 endpoints + WebSocket)  →  web terminal          server/, web/
```

Fast inference engine (`astraquant/fastpath.py`): numba-compiled LightGBM trees and NumPy networks. It gives the same picks as the reference engine on 30 / 30 days.

## 3. Proof that it works

**Automated tests** (`run_tests.py` → `test_summary.json`, `test_results.csv`, `test_report.xml`): **53 / 53 passed** (Python 3.11, 13 Nov 2026). They cover:
- the trading pipeline end to end, with a complete decision chain from data to fill
- the risk engine rejects and resizes trades that break limits
- drawdown circuit breaker and kill switch (blocks orders; unlocking needs an approval)
- data-feed outage halts trading; corrupted data is detected
- duplicate orders are prevented (idempotency); live trading is refused because there is no broker adapter
- TreeSHAP explanations are exact; model-drift alerts fire
- login, MFA, lockout, rate limits, roles; credentials are never exposed; the audit log detects tampering
- backups and restore; the database failing does not trigger trades
- regression checks on every original endpoint

**End-to-end check** (`end_to_end_check.py` → `end_to_end_report.json`): **6 / 6 steps passed**

| Step | Result |
|---|---|
| 1 Data loads | 495 stocks, 1,241 days; 30 unseen 2026 days with 62 features; LSTM tensor 5 × 24 |
| 2 Models load | LightGBM 400 trees; DQN actions 0.25 / 0.5 / 0.75 / 1.0 |
| 3 Reference signals | 30 days, 8 picks a day |
| 4 Fast engine identical | 30 / 30 days, same picks and same exposure |
| 5 Momentum backtest runs | 981 days: CAGR 26.8%, Sharpe 1.19, max DD 24.8% |
| 6 Platform outputs present | Full platform 2023 → Oct 2026: CAGR 101.7%, Sharpe 5.69, max DD 5.2% (after costs) |

**Running terminal** (`outputs/screenshots/`):

| File | Page |
|---|---|
| `01_dashboard.jpg` | Trading dashboard: equity, positions P&L, holdings, market |
| `02_live_ai_signals.jpg` | Live AI signals on an unseen day: stage-by-stage latency, the 8 signals with each model's score, "identical to reference models" check |
| `03_ai_intelligence.jpg` | Model integrity, rank IC, drift alerts, monthly evaluation, leaderboard |
| `04_model_zoo.jpg` | All 6 models: accuracy, F1, AUC, CAGR, Sharpe, training time, latency |
| `05_risk_management.jpg` | Independent risk controller: VaR / CVaR / Monte Carlo, utilisation, sector exposure, kill switch |
| `06_strategy_overview.jpg` | Headline results and the 6-layer architecture |
| `07_portfolio_analytics.jpg` | Results per sleeve; backtest / paper / shadow / live clearly labelled |
| `08_system_health.jpg` | Health of 7 services, API latency, backups, recovery time |

The screenshots come from a separate demo copy of the terminal with its own temporary database, so the yellow "initial password" banner belongs to that demo login.

## 4. How to run everything

```
python pretest/models_zoo.py            # train + walk-forward test all ML / DL models
python pretest/integrate.py             # hybrid + DQN sizer
python run_platform.py                  # full backtest -> outputs/
start_terminal.cmd                      # web terminal on http://localhost:8600
python -m pytest                        # 53 tests
python review2/06_code_implementation_functional_progress/end_to_end_check.py
```

Environment: Python 3.11 venv with numpy, pandas, scikit-learn, LightGBM, XGBoost, PyTorch (CPU), hmmlearn, statsmodels, arch, numba, FastAPI, uvicorn and Plotly.

## 5. Progress timeline

| Stage | Built |
|---|---|
| Research | Intraday ML, FinBERT, a published-paper replication, momentum: tested and mostly rejected after costs (documented in the platform's Research Log) |
| Models | Pre-open model zoo (6 ML/DL models), walk-forward 2023 → Oct 2026 |
| Integration | LightGBM + MLP + LSTM hybrid, Jump Model regime, DQN Kelly sizer |
| Platform | astraquant engine, backtester, paper broker, FastAPI + WebSocket, web terminal |
| Speed | numba / NumPy fast path: full universe 88 ms → 5.5–7.5 ms; decision at the open about 40 µs |
| Institutional layer | Security, independent risk engine, execution simulator, data quality, audit, governance, reliability |
| Review 2 | Statistical tests, feature validation, tuning grid, evidence folders, 53 tests |

**Not built yet:** live order routing needs a broker API adapter and credentials. The platform runs in paper / shadow mode and refuses live orders by design.
