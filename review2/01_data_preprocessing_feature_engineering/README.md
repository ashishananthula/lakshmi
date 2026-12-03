# 1 · Data preprocessing and feature engineering (5 marks)

**Deliverable:** pre-processed dataset and selected features.

| Script | What it shows | Run time |
|---|---|---|
| `parse_raw_data.py` | How every raw file is read, checked and cleaned | ~15 s |
| `feature_engineering.py` | How the 62 features are built, validated and selected | ~5 s |

Run from the project root:
```
python review2/01_data_preprocessing_feature_engineering/parse_raw_data.py
python review2/01_data_preprocessing_feature_engineering/feature_engineering.py
```
Both scripts only **read** the source data (the `kotakn` folder is never modified) and write to `outputs/`.

---

## 1. Raw data we parse

| Source | Files / rows | Format |
|---|---|---|
| Fyers NSE 1-minute OHLCV | 495 files, 2.55 GB gzip, ~229 M bars | `symbol, timestamp_ist, open, high, low, close, volume, resolution, data_type` |
| Fyers NSE daily / weekly / monthly | 495 files each | same schema |
| NSE announcements | 822,327 rows | symbol, timestamp, description, text |
| NSE results + XBRL figures | 86,307 + 9,024 rows | period, revenue, net profit, EPS |
| NSE board meetings / corporate actions | 87,778 / 11,613 rows | meeting date, purpose / ex-date, purpose |
| NSE delivery | 2,812,246 rows | traded qty, deliverable qty, delivery % |
| NSE F&O daily | 242,646 rows | futures OI, volume, options OI, basis |
| NSE bulk & block deals | 111,100 rows | client, side, quantity, price |
| News (Google News + FinBERT, GDELT) | 47,960 headlines, 88,026 GDELT rows | headline, time, FinBERT scores |

Full list: `outputs/file_inventory.csv`, `outputs/alt_data_inventory.csv`. Raw lines: `outputs/raw_samples.txt`.

## 2. Parsing and cleaning rules (`parse_minute()` in `parse_raw_data.py`)

1. **Schema check:** the header must equal the expected 9 columns (passed for all sampled files).
2. **Timestamps:** parsed with their `+05:30` offset and converted to IST. Daily candles are stamped 05:30 IST (00:00 UTC), so only the date is kept for them.
3. **Sort and de-duplicate** on timestamp (0 duplicates found).
4. **Session filter:** keep bars from 09:15 to 15:29. This removed 4,243 pre-open or post-close bars from 8.07 M (0.05%).
5. **OHLC consistency:** high ≥ max(open, close), low ≤ min(open, close), high ≥ low, prices > 0. 109 bad bars (0.0014%) were dropped.
6. **Missing values:** 0 in the sample.
7. **Stray sessions** (daily panel): a date is dropped if fewer than half the usual number of stocks have a bar. This found **2022-08-13**, a record with only one stock, which would otherwise show a fake 25% market fall.
8. **Reconciliation:** 1-minute bars aggregated to a day match the daily files exactly for high and low (99.95% of days within 0.5%) and for the open (99.7%). The close differs by a median of 0.19%. This is expected: NSE's official close is a weighted average of the last 30 minutes, not the last trade (`outputs/daily_minute_reconciliation.csv`).

Quality of the 20-stock random sample (`outputs/minute_parsing_report.csv`): 94.8% of trading days have all 375 bars. The daily panel has 495 stocks × 1,240 days. Its 10% empty cells are stocks that listed or joined the index after Oct 2021, not errors (`outputs/daily_panel_report.json`).

## 3. Feature engineering: 62 features in 7 groups

Every feature uses only information available **before the open** of the trading day (yesterday and earlier). Full definitions and statistics are in `outputs/feature_catalogue.csv`.

| Group | # | Examples |
|---|---|---|
| Price & volatility | 24 | `peak = ln(H₁/C₂)`, `yday = ln(C₁/C₂)`, `giveback = ln(H₁/C₁)`, `clv = (C₁−L₁)/(H₁−L₁)`, `range`, `hi20`, `sigma`, volatility-scaled versions, cross-sectional ranks |
| Delivery & volume | 6 | delivery %, deviation from 20-day average, relative volume / trades / trade size |
| Fundamentals | 4 | profit and revenue YoY growth, loss flag, age of results |
| Derivatives (F&O) | 8 | OI change, relative OI, futures and option volume, put-call ratio, basis |
| Corporate filings | 13 | material and results filings before, on and after the day; tone; order wins; queries |
| Results calendar | 3 | days to and since results; results-today flag |
| Bulk & block deals | 4 | deal flag, count, block flag, net direction |

(Subscript 1 = previous trading day, 2 = two days ago.)

**Validation:** `feature_engineering.py` independently recomputes the 24 price features from the cleaned daily panel. It then compares them with the production feature matrix on 30 unseen 2026 trading days (`outputs/feature_validation.csv`):
- 11 of the 12 base price features correlate 0.99–1.00 with production, and `y_gap` 0.97.
- `sigma` is 0.89, because our check uses a simple 20-day standard deviation while production uses its own volatility estimator.
- The ranks differ slightly because production ranks within that day's tradable universe.

**LSTM input:** a tensor of shape (stocks × 5 days × 24 price features), plus 38 static features for the dense head (`outputs/lstm_sequence_example.csv`, `lstm_sequence_shape.json`).

## 4. Feature selection

1. **Leakage screen:** a feature is kept only if it is known before 09:08 IST. Filings are matched by their exchange timestamp.
2. **Importance:** LightGBM gain per feature and per group (`outputs/feature_importance.csv`, `group_importance.csv`, `fig_group_importance.png`). Price & volatility gives 63% of the gain, delivery & volume 16%, fundamentals 7.7%, F&O 6.7%, filings 3.4%, results calendar 2.9%, deals 0.3%.
3. **Redundancy:** only 3 pairs of price features have |ρ| > 0.9 (`outputs/redundant_pairs.csv`, `fig_feature_correlation.png`). Tree models tolerate this, so all are kept.
4. **Frozen list:** the final 62 features are versioned in `pretest/models/features.json`, so training and live inference use exactly the same inputs.

**Pre-processed dataset:** 237,397 labelled stock-days (2022 → Oct 2026), about 49,000 per year, 51.7% positive labels.
- **Label:** net return after costs, and its sign for classifiers.
- **Scaling:** median imputation and standard scaling are fitted on training years only, and values are clipped to ±6σ.
