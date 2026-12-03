# 3 · AI / ML / DL model development (10 marks)

**Deliverable:** developed ML / DL model.

This folder shows how the maths and statistics in folder 2 shaped the models, what every model is, and how the final models behave on unseen 2026 data.

| Script | What it does | Run time |
|---|---|---|
| `model_cards.py` | Opens every saved model file and reports its real architecture, size, settings and checksum | ~5 s |
| `explain_and_compare.py` | Runs LightGBM, MLP and LSTM on 30 unseen 2026 days, measures how much they differ, builds the hybrid score and explains predictions with exact TreeSHAP | ~10 s |

Training code: `pretest/models_zoo.py` (all ML/DL models, walk-forward) and `pretest/integrate.py` (hybrid + DQN). Saved models: `pretest/models/`.

---

## 1. From statistics to model design

| Statistical result (folder 2) | Model-design decision |
|---|---|
| Prices non-stationary, returns stationary | Inputs are returns, ratios and ranks. The target is a **return**, not a price |
| Fat tails (kurtosis 4.2, ν ≈ 3) | Tree models split on ranks/thresholds, so outliers don't dominate. NN inputs are scaled and clipped to ±6σ. LightGBM has min 500 rows per leaf |
| Volatility clusters (GARCH persistence 0.95) | Volatility-scaled features (`peak_s`, `range_s`, `give_s`, `yday_s`). The RL agent sizes positions from recent volatility |
| Regimes differ (vol 22.6% vs 14.8%) | Jump Model / HMM / 200-day MA regime is part of the RL state |
| Weak linear predictability (Hurst 0.58, LB p = 0.03) | Non-linear learners (boosted trees, MLP, LSTM). Rank-blend several models to reduce variance |
| Costs ≈ 10 bps per round trip vs a small edge | Targets are **after costs**; models are judged on net Sharpe, not accuracy |
| Daily returns have short memory | LSTM looks at a 5-day window. Longer windows add noise |

## 2. The models (`outputs/model_cards.json`, `architecture_table.csv`)

| Model | Type | Architecture / settings | Size | Target |
|---|---|---|---|---|
| Logistic Regression | ML baseline | median impute → scale → L2 logistic, C = 0.05 | 63 parameters | profitable after costs (0/1) |
| Random Forest | ML · bagging | 200 trees, depth 10, min leaf 200, 25% row and 30% feature sampling | 42,556 nodes | profitable after costs (0/1) |
| XGBoost | ML · boosting | 400 trees, depth 5, lr 0.04, 80% row / column sampling, min child weight 50 | 400 trees | profitable after costs (0/1) |
| **LightGBM (core)** | ML · leaf-wise boosting | 400 rounds, 31 leaves, lr 0.03, min 500 rows per leaf, 80% feature and row bagging, L2 = 5 | 400 trees, 12,400 leaves | **net return after costs** (regression) |
| MLP | DL · feed-forward (PyTorch) | 62 → 128 → 64 → 1, ReLU, dropout 0.2, Adam lr 1e-3, weight decay 1e-5, batch 2048, 8 epochs | 16,385 parameters | net return (MSE) |
| LSTM | DL · recurrent (PyTorch) | 5 days × 24 price features → LSTM(32); concatenated with 38 static features → 64 → 1; dropout 0.2, 6 epochs | 12,033 parameters | net return (MSE) |
| Jump Model / HMM | Statistical regime | K = 2 states, switching penalty λ = 15 / Gaussian HMM with a causal filter | – | market regime |
| DQN | RL · deep Q-network | state of 7 inputs (market-wide pre-open move, dispersion, average volatility, strategy return yesterday and over 5 days, 20-day strategy volatility, regime) → 32 → 4 actions; γ = 0.9, Adam 1e-3, 60 epochs | 388 parameters | capital to deploy: 25 / 50 / 75 / 100% |

**Equations**
- LightGBM: F(x) = Σₘ η fₘ(x); each tree minimises Σ ℓ(y, F(x)) + γT + ½λ‖w‖² using gradient and Hessian statistics, growing the leaf with the largest gain.
- MLP: ŷ = W₃ σ(W₂ σ(W₁x + b₁) + b₂) + b₃, with σ = ReLU.
- LSTM:
  - gates: iₜ = σ(Wᵢ[hₜ₋₁, xₜ]), fₜ = σ(W_f[·]), oₜ = σ(Wₒ[·])
  - cell: c̃ₜ = tanh(W_c[·]), cₜ = fₜ⊙cₜ₋₁ + iₜ⊙c̃ₜ, hₜ = oₜ⊙tanh(cₜ)
  - output: ŷ = head([h₅, static])
- DQN: Q(s,a) ← Q(s,a) + α[ r + γ maxₐ′ Q(s′,a′) − Q(s,a) ], with the Kelly reward r = ln(1 + a·R) (log-growth).

**Hybrid ensemble:** s = 0.50·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM), with ranks taken within each day.

## 3. Why three models: diversity (`explain_and_compare.py` → `outputs/model_rank_correlation.csv`)

Mean daily rank correlation on 30 unseen 2026 days:

| Pair | Rank correlation |
|---|---|
| LightGBM vs MLP | 0.59 |
| LightGBM vs LSTM | 0.52 |
| MLP vs LSTM | 0.77 |

The trees and the neural networks disagree substantially, so blending them diversifies model risk. The two neural networks are more alike, which is why LightGBM gets half the weight.

## 4. Explainability: exact TreeSHAP (`outputs/shap_*.csv`, `fig_shap_*.png`)

LightGBM's `pred_contrib=True` gives exact Shapley values for tree ensembles: prediction = bias + Σ contributions. Over 5,999 predictions, the largest difference between the two sides is 1×10⁻¹⁶ (`shap_additivity.json`), i.e. machine precision.

What drives predictions on unseen 2026 data (share of mean |SHAP|):

| Group | Share |
|---|---|
| Price & volatility | 62.3% |
| Derivatives (F&O) | 16.2% |
| Delivery & volume | 9.4% |
| Fundamentals | 5.4% |
| Corporate filings | 4.2% |
| Results calendar | 2.1% |
| Bulk & block deals | 0.3% |

**Worked example:** the top-ranked stock on 29 Oct 2026 has prediction 0.648% = bias 0.064% + feature contributions 0.584%. The largest contributions come from its two-day peak, how much of yesterday's high it gave back, and its 5-day run-up (`shap_example.csv`, `fig_shap_example.png`). The trading platform stores this explanation with every signal.

Results and comparisons of all models are in folder 5.
