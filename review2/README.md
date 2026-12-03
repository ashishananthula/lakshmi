# Review 2 — AI / ML / DL model development (35 marks): evidence folders

**Live demo in Command Prompt:**
- Double-click **`DEMO.cmd`** for a menu.
- Or follow **[`DEMO_COMMANDS.md`](DEMO_COMMANDS.md)**: every command, what it prints and what to say, criterion by criterion.
- `python review2\showcase.py all` prints the full detailed report.
- `python review2\05_model_training_testing_optimization\train_walkforward_live.py --quick` trains all 6 models live.

Each folder matches one evaluation criterion. It holds runnable scripts (they read the data read-only and write only to their own `outputs/`), the generated tables and charts, and a README that explains them.

| Folder | Criterion | Marks | Start with |
|---|---|---|---|
| [`01_data_preprocessing_feature_engineering`](01_data_preprocessing_feature_engineering/README.md) | Data preprocessing and feature engineering | 5 | how raw files are parsed and cleaned; 62 features built, validated and selected |
| [`02_mathematical_statistical_modelling`](02_mathematical_statistical_modelling/README.md) | Mathematical and statistical modelling | 5 | full formulation, stationarity / distribution / volatility tests, regime models, cost and risk models |
| [`03_ai_ml_dl_model_development`](03_ai_ml_dl_model_development/README.md) | AI / ML / DL model development | 10 | how the statistics shaped the models; 6 learners + regime + DQN; how the models differ; TreeSHAP |
| [`04_trading_signal_generation`](04_trading_signal_generation/README.md) | Trading strategy and signal generation | 5 | TRADE / HOLD and BUY / SELL / HOLD signals with every field, and their realised quality |
| [`05_model_training_testing_optimization`](05_model_training_testing_optimization/README.md) | Model training, testing and optimisation | 5 | walk-forward folds, per-year metrics, score deciles, tuning grid, latency |
| [`06_code_implementation_functional_progress`](06_code_implementation_functional_progress/README.md) | Code implementation and functional progress | 5 | 14.5k lines, 110 endpoints, 53/53 tests, end-to-end check, screenshots |

**Expected deliverables → where they are**

| Deliverable | Where |
|---|---|
| Pre-processed dataset and selected features | 01 (`feature_catalogue.csv`, `feature_validation.csv`, `feature_importance.csv`) |
| Developed ML / DL model | 03 (`model_cards.json`) + `pretest/models/` |
| Buy / Sell / Hold signals or trading decisions | 04 (`ai_signals_2026.csv`, `momentum_signals.csv`) |
| Model training and testing results | 05 (`metrics_overall.csv`, `metrics_by_year.csv`, `deciles.csv`, `tuning_grid.csv`) |
| Working Python implementation | 06 (`end_to_end_report.json`, `test_summary.json`, screenshots) |

**Re-run everything** from the project root (about 10 minutes in total):
```
python review2/01_data_preprocessing_feature_engineering/parse_raw_data.py
python review2/01_data_preprocessing_feature_engineering/feature_engineering.py
python review2/02_mathematical_statistical_modelling/statistical_tests.py
python review2/02_mathematical_statistical_modelling/regime_models.py
python review2/02_mathematical_statistical_modelling/cost_and_risk_models.py
python review2/03_ai_ml_dl_model_development/model_cards.py
python review2/03_ai_ml_dl_model_development/explain_and_compare.py
python review2/04_trading_signal_generation/generate_signals.py
python review2/05_model_training_testing_optimization/evaluate_models.py
python review2/05_model_training_testing_optimization/tune_lightgbm.py
python review2/05_model_training_testing_optimization/latency_benchmark.py
python review2/06_code_implementation_functional_progress/code_inventory.py
python review2/06_code_implementation_functional_progress/end_to_end_check.py
python review2/06_code_implementation_functional_progress/run_tests.py
```
Shared settings (paths, colours, feature groups) live in `_common.py`.

**Honest notes**
- Results come from walk-forward tests on unseen years, after costs.
- The stock list is today's NIFTY 500, so the history has survivorship bias.
- Results are sensitive to execution cost (see folder 5).
- There is no live broker connection; the platform runs in paper / shadow mode.
