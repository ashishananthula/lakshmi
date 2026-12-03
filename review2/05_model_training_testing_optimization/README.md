# 5 · Model training, testing and optimisation (5 marks)

**Deliverable:** model training and testing results.

| Script | What it does | Run time |
|---|---|---|
| `evaluate_models.py` | Walk-forward test metrics for every model and year, confusion matrices, score deciles, portfolio results | ~1 min |
| `tune_lightgbm.py` | Real hyperparameter search for LightGBM: 18 settings, tuned on 2023 only | ~2–3 min |
| `latency_benchmark.py` | Measures the optimised inference engine on a real unseen day, before vs after | ~1 min |

Training code that produced the models: `pretest/models_zoo.py` (ML/DL) and `pretest/integrate.py` (hybrid + DQN).

---

## 1. Training protocol: expanding-window walk-forward (`outputs/walk_forward_folds.csv`)

| Test year | Trained on | Train rows | Test rows | Test days |
|---|---|---|---|---|
| 2023 | 2022 | 49,299 | 48,907 | 245 |
| 2024 | 2022–2023 | 98,206 | 49,049 | 246 |
| 2025 | 2022–2024 | 147,255 | 49,392 | 248 |
| 2026 (to 29 Oct) | 2022–2025 | 196,647 | 40,750 | 204 |

- **No future data in any prediction.** Every prediction comes from a model that never saw that year, so there are no random splits and no shuffling of time.
- **No leakage through preprocessing.** The imputer, scaler and LSTM sequence statistics are refit inside each fold on training years only.
- **RL is also walk-forward.** The DQN sizer is trained on earlier years only; 2023 runs at 1× because there is no history yet.
- **Total out-of-sample predictions:** 188,098 per model, from 2023 to Oct 2026.

## 2. Test results (`outputs/metrics_overall.csv`, `metrics_by_year.csv`)

Label = trade profitable **after costs**.

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | Rank IC (t-stat) | Top-decile hit rate |
|---|---|---|---|---|---|---|---|
| Logistic Regression | 53.4% | 54.3% | 64.4% | 0.589 | 0.542 | 0.057 (13.6) | 56.1% |
| Random Forest | 53.7% | 54.3% | 68.7% | 0.606 | 0.546 | 0.068 (15.8) | 57.3% |
| XGBoost | 53.6% | 54.2% | 67.3% | 0.601 | 0.545 | 0.062 (17.2) | 57.7% |
| LightGBM | 52.9% | 54.0% | 61.5% | 0.575 | 0.535 | 0.059 (16.8) | 56.9% |
| MLP | 53.6% | 54.5% | 64.0% | 0.589 | 0.545 | 0.069 (17.2) | 57.2% |
| LSTM | 53.3% | 54.5% | 61.2% | 0.577 | 0.544 | 0.063 (15.5) | 56.9% |
| **Hybrid (LGB + MLP + LSTM)** | – | – | – | – | – | **0.071 (18.3)** | 57.4% |

**Final integrated model** (hybrid + DQN sizing, `integrated_prediction_metrics.json`): accuracy 52.2%, precision 54.2%, recall 50.6%, F1 0.524, ROC-AUC 0.532.

**How to read this.**
- Daily direction is close to a coin flip, so accuracy is about 53% for every model.
- The **ranking** is strongly significant: rank IC t-statistics are 14–18, and the IC is positive in every test year for every model (`fig_ic_by_year.png`).
- The hybrid has the highest IC. Confusion matrices are in `confusion_matrices.json`.

**Score deciles** (`deciles.csv`, `fig_deciles.png`): average net return rises steadily from the lowest to the highest score decile. For the hybrid model:

| Decile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Avg net return (bps) | −10.5 | −4.1 | −1.0 | +0.5 | +2.9 | +4.9 | +9.9 | +12.1 | +17.0 | **+27.7** |

**Portfolio results** (top picks, after costs, 1×, `leaderboard_portfolio.csv`, `integrated_model.csv`):

| | CAGR | Sharpe | Max DD | Winning picks | Profit factor |
|---|---|---|---|---|---|
| LightGBM | 205% | 5.36 | 7.3% | 60.4% | 1.60 |
| MLP | 177% | 4.75 | 6.7% | 60.5% | 1.50 |
| LSTM | 157% | 4.44 | 8.4% | 60.2% | 1.47 |
| XGBoost | 125% | 4.46 | 6.3% | 60.3% | 1.47 |
| **Integrated (hybrid + DQN)** | **137%** | **4.76** | **6.5%** | **60.8%** | **1.53** |

Integrated model by unseen year: +120% (2023), +103% (2024), +171% (2025), +108% (2026 to Oct).

**Caveats.** The stock list is today's NIFTY 500 (survivorship bias). Results are very sensitive to execution cost: +5 bps per side brings the CAGR to 92%, +10 bps to 56%, +20 bps to about 2%.

## 3. Optimisation

### a) Hyperparameter search (`tune_lightgbm.py` → `tuning_grid.csv`, `tuning_summary.json`, `fig_tuning.png`)

**Setup:** 18 LightGBM settings, trained on 2022 and scored on 2023. 2024–2026 are never used, so they stay unseen.

| Setting | Mean validation rank IC |
|---|---|
| num_leaves 15 / 31 / 63 | 0.048 / 0.047 / 0.043 |
| min_data_in_leaf 100 / 500 / 2000 | 0.049 / 0.045 / 0.045 |
| learning_rate 0.03 / 0.06 | 0.048 / 0.045 |

- **What works:** smaller trees and the slower learning rate generalise better; very deep trees (63 leaves) over-fit.
- **Best vs production:** the best point (31 leaves, min leaf 100, lr 0.03) scores IC 0.055. The production setting (31 leaves, min leaf 500, lr 0.03) ranks 6th of 18 at 0.048, inside the top third.
- **Why production was not switched:** all settings lie in a narrow band (0.040–0.055), and choosing the single best point on one year risks over-fitting that year. Production keeps the more regularised setting, which uses five times more data per leaf as later folds grow.
- **Learning curve:** validation IC rises from 0.037 at 25 rounds to 0.047 by about 300 rounds, then levels off. So 400 rounds neither under- nor over-trains.

### b) Training cost (`leaderboard_portfolio.csv`, `train_sec`, all 4 folds)

| Model | Training time |
|---|---|
| Logistic Regression | 3.9 s |
| LightGBM | 14.4 s |
| XGBoost | 23.3 s |
| MLP | 24.9 s |
| LSTM | 33.1 s |
| Random Forest | 41.0 s |
| DQN | 53 s |

### c) Inference speed (`latency_benchmark.py` → `latency_now.csv`, `latency_before_after.csv`)

Same predictions as the original models, checked on 30/30 days, but re-implemented for speed:
- numba-compiled LightGBM trees
- NumPy versions of the MLP, LSTM and DQN
- pre-computed scaling
- argsort-based ranking

| Stage | Before | Now (this run) | Speed-up |
|---|---|---|---|
| LightGBM, one stock | 157 µs | 24 µs | 6.6× |
| DQN position sizing | 5,010 µs | 21 µs | ~240× |
| Decision at the open (select + size + qty) | – | 41 µs | – |
| Full universe: all models + selection + sizing | 87,900 µs | 7,461 µs | 11.8× |

- **Measurement:** 1,000 timed repetitions after warm-up; medians shown, 99th percentiles in the CSV.
- **Load matters:** timings depend on what else the machine is running. An earlier run in an isolated process measured the full universe at 5.5 ms and all three models on one stock at about 0.1 ms; this run shows 7.5 ms and 0.8 ms.
