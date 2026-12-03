# Review 2 — Command Prompt demo script

**One command per step:** open Command Prompt in the project folder and run these in order (files are in `review2\steps\`).

| Step | Command |
|---|---|
| 1 | `review2\steps\step1_data_preprocessing` |
| 2 | `review2\steps\step2_feature_engineering` |
| 3 | `review2\steps\step3_math_stat_modelling` (full tests: `step3b_statistical_tests_full`) |
| 4 | `review2\steps\step4_model_development` |
| 5 | `review2\steps\step5_signal_generation` |
| 6 | `review2\steps\step6_model_training` (all 4 years: add `full`) |
| 7 | `review2\steps\step7_model_testing` |
| 8 | `review2\steps\step8_optimization` |
| 9 | `review2\steps\step9_code_functional_progress` |
| 10 | `review2\steps\step10_web_terminal` |

**Easiest:** double-click `review2\DEMO.cmd` to get a numbered menu for every step below. You can also type the commands yourself, in order.

Open **Command Prompt** and go to the project once:
```
cd /d "C:\Users\sreeu\OneDrive\Desktop\kl hackathon"
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
```
**Using PowerShell instead** (the VS Code / Claude terminal is PowerShell)? Set it up like this, then write `& $PY` wherever this guide says `%PY%`:
```
cd "C:\Users\sreeu\OneDrive\Desktop\kl hackathon"
$PY = "C:\Users\sreeu\venvs\astraquant\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"
& $PY review2\showcase.py all
```
Or type `cmd` first to switch to Command Prompt; then the `%PY%` commands work exactly as written.

Each step below gives:
- the **command**
- what appears on screen
- a line to say

"Live" commands recompute everything from the raw data. "Show" commands print the saved results instantly. Use these when time is short.

---

## Criterion 1 — Data preprocessing and feature engineering (5 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 1a | `%PY% review2\01_data_preprocessing_feature_engineering\parse_raw_data.py` | File inventory (495 stocks × 4 resolutions, 2.55 GB of 1-minute data) and the parser running on 20 random stocks: 8.07 M rows → 8.06 M clean, 0 duplicates, 4,243 out-of-session bars removed, 109 bad price bars. Also the stray session 2022-08-13, and the minute-vs-daily reconciliation | "Every raw file goes through an explicit parser: schema, IST timestamps, session filter, OHLC checks. We found and removed a corrupt one-stock session." |
| 1b | `%PY% review2\01_data_preprocessing_feature_engineering\feature_engineering.py` | 24 price features recomputed from the cleaned panel; correlation with the production feature matrix (0.97–1.00 for 11 of 12 base features); groups; LSTM tensor shape | "Features use only data known before the open, and we verified them independently against what the models use." |
| 1c | `%PY% review2\showcase.py 1` | Full formatted report: inventory, parser quality, reconciliation, 62-feature catalogue with definitions, validation, importance ranking | "This is the pre-processed dataset and the selected features: deliverable 1." |

## Criterion 2 — Mathematical and statistical modelling (5 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 2a | `%PY% review2\02_mathematical_statistical_modelling\statistical_tests.py` *(3–6 min)* | ADF / KPSS, Jarque-Bera, ARCH-LM and GARCH(1,1) on the index and 450 stocks, plus intraday U-shape → test table | "Prices have a unit root, returns are stationary, tails are fat (kurtosis 4.2) and volatility clusters (GARCH persistence 0.95). Each result decided a modelling choice." |
| 2b | `%PY% review2\02_mathematical_statistical_modelling\regime_models.py` | Jump Model / HMM / 200-day MA fitted before 2023, filtered out of sample; volatility and return per regime | "Regimes split volatility 14% vs 21–26%. That is an input to the RL sizer." |
| 2c | `%PY% review2\02_mathematical_statistical_modelling\cost_and_risk_models.py` | Indian cost breakdown (brokerage, STT, exchange, SEBI, stamp, GST): 10.6 bps round trip intraday; VaR/CVaR four ways; Monte Carlo; Kelly fraction | "Everything is net of real Indian charges, and risk is measured from actual returns, not a normal curve." |
| 2d | `%PY% review2\showcase.py 2` | All of the above in one report | Point at the folder README for the full formulation (Kelly objective, LightGBM, LSTM, DQN, GARCH and Jump Model equations). |

## Criterion 3 — AI / ML / DL model development (10 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 3a | `%PY% review2\03_ai_ml_dl_model_development\model_cards.py` | Each saved model opened from disk: LightGBM 400 trees / 12,400 leaves; MLP 62→128→64→1 (16,385 parameters); LSTM 5×24 → 32 (12,033); DQN 7→32→4; checksums and training times | "Six learners plus a regime model and an RL agent, all real trained artefacts." |
| 3b | `%PY% review2\03_ai_ml_dl_model_development\explain_and_compare.py` | Models scored on 30 unseen 2026 days; rank correlations (LGB–MLP 0.59, LGB–LSTM 0.52); TreeSHAP additivity error 1e-16; drivers by feature group | "Trees and neural nets disagree, so blending reduces model risk. Every prediction is explained by exact SHAP values." |
| 3c | `%PY% review2\showcase.py 3` | Model cards, coefficients, diversity, SHAP and a worked example | "Here is why the top stock was ranked first." |

## Criterion 4 — Trading strategy and signal generation (5 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 4a | `%PY% review2\04_trading_signal_generation\generate_signals.py` | The morning pipeline replayed on 30 unseen days: TRADE / HOLD per candidate, DQN exposure, momentum BUY / SELL / HOLD / REDUCE / ADD at 66 rebalances, signal quality | "Scores become decisions before 09:15. The RL agent decides how much capital to use." |
| 4b | `%PY% review2\showcase.py 4` | Day-by-day summary, the full signal table for 29 Oct 2026 (rank, three model ranks, confidence, regime, exposure, quantity, realised return), quality, latest rebalance | "High-confidence trades earned +0.28% each against +0.11% for the rest, and TRADE beat the average stock." |
| 4c | `start_terminal.cmd`, then open http://localhost:8600 → **Live AI Signals** → *Run AI pipeline* | The same signals in the web terminal, with each stage's latency | Live demo. |

## Criterion 5 — Model training, testing and optimisation (5 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 5a | `%PY% review2\05_model_training_testing_optimization\train_walkforward_live.py --quick` *(~1 min)* | **Live training** of all 6 models on 2022–2025 and test on unseen 2026, with epoch losses for MLP and LSTM, then accuracy / F1 / AUC / rank IC per model | "Training happens here, live. Preprocessing is fitted on training years only." |
| 5b | `%PY% review2\05_model_training_testing_optimization\train_walkforward_live.py` *(~5 min)* | All 4 walk-forward folds, 2023 → 2026 | Use if time allows. |
| 5c | `%PY% review2\05_model_training_testing_optimization\evaluate_models.py` | Folds table; metrics on 188,098 unseen predictions per model; confusion matrices; score deciles | "Accuracy is about 53%, but ranking is strongly significant: IC t-stat 14–18, positive in every year. The top decile earns +27.7 bps against −10.5 for the bottom." |
| 5d | `%PY% review2\05_model_training_testing_optimization\tune_lightgbm.py` *(~2 min)* | 18-setting grid tuned on 2023 only, plus the learning curve | "Smaller trees and a slower learning rate generalise better. We kept a regularised setting rather than over-fitting one year." |
| 5e | `%PY% review2\05_model_training_testing_optimization\latency_benchmark.py` | Microsecond timings: decision at the open about 40 µs; full universe 88 ms → about 7 ms | "Optimised inference gives the same picks, more than 10× faster." |
| 5f | `%PY% review2\showcase.py 5` | All results incl. portfolio: integrated model CAGR 137%, Sharpe 4.76, max DD 6.5%; per-year IC; deciles; tuning; latency | "All of this is walk-forward, after costs. We state the survivorship bias and cost sensitivity openly." |

## Criterion 6 — Code implementation and functional progress (5 marks)

| # | Command | What appears | Say |
|---|---|---|---|
| 6a | `%PY% review2\06_code_implementation_functional_progress\end_to_end_check.py` | 6 / 6 PASS: data → models → signals → fast engine identical 30/30 → backtest → outputs | "The whole pipeline runs end to end on real data." |
| 6b | `%PY% -m pytest -q` *(~3 min)* | **53 passed** | "Automated tests cover risk limits, kill switch, feed outage, duplicate orders, security, SHAP and drift." |
| 6c | `%PY% review2\06_code_implementation_functional_progress\code_inventory.py` | 14,487 lines, 110 API endpoints, 53 tests, 20 pages | |
| 6d | `%PY% review2\showcase.py 6` | Code by area, endpoints, every test with its status, end-to-end steps, screenshot list | |
| 6e | `start_terminal.cmd` → http://localhost:8600 | The running Lakshmi trading terminal | Live demo of the dashboard, AI Intelligence, Model Zoo and Risk pages. |

---

**Everything in one go:** `%PY% review2\showcase.py all` prints a report of about 630 lines covering all six criteria.

**Re-run everything live:**
```
%PY% review2\showcase.py all --run
```
This takes about 15 minutes. It runs every script and then prints the report.

All scripts read the source data read-only and write only to their own `outputs\` folder. The live-training demo writes to `outputs\live_training\` and never overwrites the production models in `pretest\models\`.
