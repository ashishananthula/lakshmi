# 2 · Mathematical and statistical modelling (5 marks)

What we modelled mathematically, which statistical tests we ran on the NSE data, and what each result decided.

| Script | What it does | Run time |
|---|---|---|
| `statistical_tests.py` | Stationarity, distribution, volatility and predictability tests on the market index, 450 individual stocks and 8 M one-minute bars | ~5.5 min |
| `regime_models.py` | Statistical Jump Model, Gaussian HMM and 200-day MA regimes, fitted before 2023 and filtered out of sample | ~10 s |
| `cost_and_risk_models.py` | Indian cost model, VaR / CVaR four ways, Monte Carlo, Kelly sizing | ~5 s |

All outputs are in `outputs/`.

---

## A. Mathematical formulation

**Returns.** rᵢ,ₜ = ln(Pᵢ,ₜ / Pᵢ,ₜ₋₁). Models see returns and ranks, never price levels (prices are non-stationary, see C).

**Transaction cost** for a trade of value V (Indian equity, `cost_and_risk_models.py`):

| Charge | Intraday | Delivery |
|---|---|---|
| Brokerage | min(₹20, 0.03%·V) per side | 0 |
| STT | 0.025% on the sell side | 0.1% on buy and sell |
| Exchange fee | 0.00297%·V | 0.00297%·V |
| SEBI fee | ₹10 per crore | ₹10 per crore |
| Stamp duty | 0.003% on the buy side | 0.015% on the buy side |
| GST | 18% of (brokerage + exchange + SEBI) | same |

These charges come to 10.6 bps round trip for a ₹62,500 intraday trade and 22.2 bps for delivery (`outputs/cost_breakdown.csv`). On top of the charges:
- slippage ≈ ½ the bid-ask spread
- market impact ≈ k·σ·√(Q / ADV), with k = 0.7

**Cost-aware label.** yᵢ,ₜ = 1 if the trade's return **after all costs** is > 0, else 0. LightGBM and the neural networks regress on the net return itself.

**Portfolio objective (Kelly / log-growth).**
max E[ ln(1 + Rₚ,ₜ) ] s.t. Σᵢ |wᵢ,ₜ| ≤ 1 (no leverage), drawdown ≤ limit, with Rₚ,ₜ = Σᵢ wᵢ,ₜ rᵢ,ₜ − cₜ.
The growth-optimal fraction is f* = μ/σ². Here f* = 45.7, so the 1× no-leverage cap always binds. The RL agent therefore chooses only how much of the allowed 1× to use: 0.25, 0.5, 0.75 or 1.0 (`outputs/kelly.json`, `kelly.csv`).

**Model equations** (detailed in folder 3):
- LightGBM: F(x) = Σₘ η fₘ(x), minimising Σ ℓ(y, F(x)) + Σₘ (γTₘ + ½λ‖wₘ‖²)
- LSTM: cₜ = fₜ⊙cₜ₋₁ + iₜ⊙c̃ₜ, hₜ = oₜ⊙tanh(cₜ)
- Hybrid score: sᵢ = 0.5·rank(LightGBM) + 0.25·rank(MLP) + 0.25·rank(LSTM)
- DQN update: Q(s,a) ← Q + α[ rₜ + γ maxₐ′ Q(s′,a′) − Q ], with reward rₜ = ln(1 + a·Rₜ)

**Volatility model.** GARCH(1,1) with Student-t errors: σ²ₜ = ω + α ε²ₜ₋₁ + β σ²ₜ₋₁.

**Regime models** (`regime_models.py`). The input xₜ has three parts: a fast trend EWMA(r, 5), a volatility term ln √EWMA(r², 10), and a slow trend EWMA(r, 20).
- **Statistical Jump Model:** min Σₜ ‖zₜ − μ_{sₜ}‖² + λ Σₜ 1[sₜ ≠ sₜ₋₁], with K = 2 and λ = 15. It is k-means with a penalty for switching state.
- **Gaussian HMM:** 2 states, decoded with a **causal forward filter**, so today's state never uses tomorrow's data.
- **200-day moving average:** stressed when the index is below its 200-day average.

**Risk measures.**
- VaR_α = −q₁₋α(R) and CVaR_α = −E[R | R ≤ q₁₋α]
- Sharpe = √252 · mean(R) / std(R)
- MDD = maxₜ (peakₜ − Eₜ) / peakₜ

---

## B. What we used, and why

| Finding (section C) | Modelling choice |
|---|---|
| Prices have a unit root, returns are stationary | Features are log returns, ratios and cross-sectional ranks |
| Returns are fat-tailed and skewed | Rank-based features, tree models (robust to outliers), clipping to ±6σ, VaR measured from actual returns |
| Volatility clusters (GARCH persistence 0.95) | Volatility-scaled features (`peak_s`, `range_s`, …), volatility targeting, RL position sizing |
| Volatility differs strongly by regime | Jump Model / HMM / 200-day MA regime as an input to the RL sizer and the momentum filter |
| Linear predictability is weak | Learn non-linear patterns (trees, NN); label after costs; judge models on net Sharpe, not accuracy |
| Intraday volatility is U-shaped, highest at the open | Decide before the open; execution and slippage models weight the opening minutes |

---

## C. Statistical test results (`statistical_tests.py` → `outputs/test_table.csv`, `summary.json`, `per_stock.csv`)

Data:
- NIFTY 500 equal-weight index, 1,239 daily returns (Oct 2021 → Oct 2026), after removing one stray session
- 450 stocks with 500+ days
- 20 random stocks' 1-minute bars (8.05 M)

| Test | Result | Conclusion |
|---|---|---|
| ADF + KPSS on log price (index) | ADF p = 0.74, KPSS p = 0.01 | Non-stationary |
| ADF + KPSS on log returns (index) | ADF p ≈ 0, KPSS p = 0.10 | Stationary |
| Stocks: price level | 95.8% fail to reject a unit root | Never model prices |
| Stocks: returns | 93.8% pass both ADF and KPSS | Model returns |
| Jarque-Bera (index) | JB = 1,130, p ≈ 0 | Not normal |
| Excess kurtosis / skew (index) | 4.19 / −1.04; Student-t ν ≈ 3 | Fat left tail |
| 3σ days | 1.37% vs 0.27% under a normal | 5× more extremes |
| 99% VaR, empirical vs normal | −3.29% vs −2.51% | A normal model under-states risk |
| Stocks rejecting normality | 100% (median kurtosis 4.1, median ν ≈ 4) | Use ranks and robust losses |
| ARCH-LM (index, 10 lags) | p = 2.4×10⁻¹² | Volatility clusters |
| Stocks with ARCH effects | 76.9% (squared returns autocorrelated in 79.3%) | Volatility is predictable |
| GARCH(1,1)-t (index) | α = 0.28, β = 0.67, ν = 3.9, persistence 0.95, half-life 13 days | Shocks persist about 2 weeks |
| Ljung-Box on returns (index) | p = 0.03 (stocks: 23.8% reject) | Weak linear memory |
| Hurst exponent / 5-day variance ratio | 0.58 / 1.11 (p = 0.07) | Close to a random walk, mild persistence |
| Volatility by 200-day MA regime | 22.6% below vs 14.8% above; Levene p ≈ 0 | Regimes differ |
| 1-minute returns | lag-1 autocorrelation −0.08, kurtosis 30; first 30 minutes 2.4× midday volatility | Opening minutes dominate risk |
| Labels | 237,397 stock-days, 51.7% positive | Balanced classes |

Figures:
- `fig_distribution.png`: Q-Q plot and log-scale histogram
- `fig_volatility.png`: return clusters, GARCH and realised volatility
- `fig_intraday.png`: intraday U-shape
- `fig_acf.png`: autocorrelation of returns vs squared returns

## D. Regime model results (`regime_models.py`, out of sample 2023 → Oct 2026)

| Model | Stressed days | Volatility: normal → stressed | Switches |
|---|---|---|---|
| Jump Model | 37% | 14.1% → 20.6% | 16 (spells average 59 days) |
| HMM | 55% | 10.6% → 20.6% | 34 (spells average 28 days) |
| 200-day MA | 14% | 14.6% → 26.3%; return +32% → −24% a year | 19 |

The Jump Model and HMM separate **volatility** regimes, and their stable spells show the switching penalty working. The 200-day MA separates **direction**. They agree on 58–76% of days (`outputs/regime_agreement.json`), so they carry different information. That is why the RL sizer receives the regime as an input instead of a hard on/off rule. Chart: `fig_regimes.png`.

## E. Risk model results (`cost_and_risk_models.py`)

Platform daily returns, 943 days, after costs:

| | Historical | Normal | Student-t (ν = 5.9) | Cornish-Fisher |
|---|---|---|---|---|
| 95% VaR | −0.89% | −1.01% | −0.96% | −0.93% |
| 99% VaR | −1.67% | −1.55% | −1.74% | −2.04% |
| 99% CVaR | −2.26% | −1.81% | −2.31% | – |

- **Monte Carlo** (10,000 bootstrap paths of one year): median return +101%; 5–95% range +64% to +148%; median worst drawdown −4.2%; 5% worst case −7.1%.
- This resampling treats days as independent, so it ignores volatility clustering and is optimistic. Backtest returns do not guarantee future returns (`outputs/monte_carlo.json`, `fig_var.png`).
