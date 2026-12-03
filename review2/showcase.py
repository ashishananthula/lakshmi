"""REVIEW 2 SHOWCASE - prints a detailed console report for each evaluation criterion.

Usage (from the project root, in Command Prompt):
    python review2\\showcase.py 1            criterion 1  data preprocessing + feature engineering
    python review2\\showcase.py 2            criterion 2  mathematical + statistical modelling
    python review2\\showcase.py 3            criterion 3  AI / ML / DL model development
    python review2\\showcase.py 4            criterion 4  trading strategy + signal generation
    python review2\\showcase.py 5            criterion 5  training, testing, optimisation
    python review2\\showcase.py 6            criterion 6  code implementation + functional progress
    python review2\\showcase.py all          everything, one after the other
Add --run to re-compute that criterion's results first (the scripts run live and print their own progress), e.g.
    python review2\\showcase.py 4 --run
"""
import json, os, subprocess, sys, time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.system("")                                                      # enable ANSI colours in Windows cmd
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
B, G, Y, C, DIM, R0 = "\033[1m", "\033[32m", "\033[33m", "\033[36m", "\033[2m", "\033[0m"
pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30); pd.set_option("display.max_colwidth", 60)
F = {1: HERE / "01_data_preprocessing_feature_engineering", 2: HERE / "02_mathematical_statistical_modelling",
     3: HERE / "03_ai_ml_dl_model_development", 4: HERE / "04_trading_signal_generation",
     5: HERE / "05_model_training_testing_optimization", 6: HERE / "06_code_implementation_functional_progress"}
SCRIPTS = {1: ["parse_raw_data.py", "feature_engineering.py"], 2: ["regime_models.py", "cost_and_risk_models.py", "statistical_tests.py"],
           3: ["model_cards.py", "explain_and_compare.py"], 4: ["generate_signals.py"],
           5: ["evaluate_models.py", "train_walkforward_live.py --quick", "tune_lightgbm.py", "latency_benchmark.py"],
           6: ["code_inventory.py", "end_to_end_check.py", "run_tests.py"]}
TITLE = {1: "DATA PREPROCESSING & FEATURE ENGINEERING", 2: "MATHEMATICAL & STATISTICAL MODELLING",
         3: "AI / ML / DL MODEL DEVELOPMENT", 4: "TRADING STRATEGY & SIGNAL GENERATION",
         5: "MODEL TRAINING, TESTING & OPTIMISATION", 6: "CODE IMPLEMENTATION & FUNCTIONAL PROGRESS"}


def banner(t):
    print(f"\n{B}{C}{'#' * 104}\n##  {t}\n{'#' * 104}{R0}")


def sec(t):
    print(f"\n{B}{Y}--- {t} {'-' * max(3, 96 - len(t))}{R0}")


def csv(n, path, **kw):
    p = F[n] / "outputs" / path
    return pd.read_csv(p, **kw) if p.exists() else None


def js(n, path):
    p = F[n] / "outputs" / path
    return json.load(open(p, encoding="utf-8")) if p.exists() else None


def show(df, cols=None, n=None, fmt=None):
    if df is None:
        print(f"  {DIM}(output not found - run with --run){R0}"); return
    d = df[cols] if cols else df
    d = d.head(n) if n else d
    if fmt:
        d = d.copy()
        for c, f in fmt.items():
            if c in d:
                d[c] = d[c].map(lambda v: f.format(v) if pd.notna(v) else "")
    print("  " + d.to_string(index=False).replace("\n", "\n  "))


def kv(d, keys=None):
    for k, v in (d or {}).items():
        if keys is None or k in keys:
            print(f"  {k:<34} {v}")


def run(n):
    for s in SCRIPTS[n]:
        name, *args = s.split()
        print(f"\n{B}{G}> python {F[n].relative_to(ROOT)}\\{name} {' '.join(args)}{R0}", flush=True)
        a = time.time()
        r = subprocess.run([sys.executable, str(F[n] / name), *args], cwd=ROOT)
        print(f"{G}  finished in {time.time() - a:.0f}s (exit {r.returncode}){R0}")


# ======================================================================================================== 1
def c1():
    sec("1.1  Raw files parsed (read-only source)")
    show(csv(1, "file_inventory.csv"))
    show(csv(1, "alt_data_inventory.csv"), ["table", "rows", "columns"])
    sec("1.2  1-minute parser - quality report on a random 20-stock sample")
    r = csv(1, "minute_parsing_report.csv")
    if r is not None:
        print(f"  raw rows {r.raw_rows.sum():,} -> clean rows {r.clean_rows.sum():,}  |  schema ok {r.schema_ok.all()}  |  duplicates "
              f"{r.duplicate_timestamps.sum()}  |  outside-session bars removed {r.outside_session_bars.sum():,}  |  bad OHLC "
              f"{r.ohlc_inconsistent_bars.sum()}  |  missing {r.missing_values.sum()}  |  complete sessions {r.complete_sessions_pct.mean():.1f}%")
        show(r, ["sym", "raw_rows", "clean_rows", "sessions", "complete_sessions_pct", "outside_session_bars", "ohlc_inconsistent_bars"], 8)
    sec("1.3  Daily panel + stray-session cleaning")
    kv(js(1, "daily_panel_report.json"), ["stocks", "raw_days", "first", "last", "missing_cells_pct", "stray_sessions", "days_after_cleaning"])
    sec("1.4  Reconciliation: 1-minute bars aggregated to a day vs daily file")
    rc = csv(1, "daily_minute_reconciliation.csv")
    if rc is not None:
        show(rc.groupby("field")[["median_abs_diff_pct", "pct_days_within_0_5pct"]].mean().round(3).reset_index())
    sec("1.5  Feature catalogue: 62 features in 7 groups (all known before the open)")
    cat = csv(1, "feature_catalogue.csv")
    if cat is not None:
        show(cat.groupby("group").agg(features=("feature", "size"), examples=("feature", lambda s: ", ".join(s[:5]))).reset_index())
        show(cat, ["feature", "group", "definition", "missing_pct"], 12)
    sec("1.6  Validation: our recomputed price features vs the production matrix (30 unseen 2026 days)")
    show(csv(1, "feature_validation.csv"), ["feature", "rows", "correlation"], 24)
    sec("1.7  Feature selection: LightGBM gain by group + top features")
    show(csv(1, "group_importance.csv"))
    fi = csv(1, "feature_importance.csv")
    if fi is not None:
        show(fi.rename(columns={fi.columns[0]: "feature"}), ["rank", "feature", "group", "share_pct"], 12)
    lj = js(1, "lstm_sequence_shape.json"); print(f"\n  LSTM input tensor: {lj}" if lj else "")


# ======================================================================================================== 2
def c2():
    sec("2.1  Statistical tests on NSE data (stationarity, distribution, volatility, predictability)")
    show(csv(2, "test_table.csv"))
    s = js(2, "summary.json")
    if s:
        sec("2.2  Cross-section of 450 stocks")
        kv(s["cross_section"])
        sec("2.3  GARCH(1,1)-t on the market index")
        kv({k: round(v, 4) if isinstance(v, float) else v for k, v in s["index"]["garch"].items()})
        sec("2.4  Volatility by regime (index vs its 200-day MA) and intraday pattern")
        kv(s["regimes"]); kv(s["intraday_1min"])
    sec("2.5  Regime models out of sample 2023 -> Oct 2026 (Jump Model / HMM / 200-day MA)")
    show(csv(2, "regime_stats.csv"))
    print(f"  agreement: {(js(2, 'regime_agreement.json') or {}).get('agreement_share')}")
    sec("2.6  Indian transaction-cost model (round trip)")
    show(csv(2, "cost_breakdown.csv"), ["product", "trade_value_rs", "brokerage_rs", "stt_rs", "exchange_rs", "stamp_rs", "gst_rs", "total_rs", "round_trip_bps"])
    sec("2.7  Risk models on platform daily returns: VaR / CVaR four ways")
    show(csv(2, "var_cvar.csv"))
    sec("2.8  Monte Carlo (10,000 one-year paths) and Kelly sizing")
    kv(js(2, "monte_carlo.json")); kv(js(2, "kelly.json")); show(csv(2, "kelly.csv"))


# ======================================================================================================== 3
def c3():
    sec("3.1  Every trained model, read from its saved file")
    show(csv(3, "architecture_table.csv"))
    cards = js(3, "model_cards.json") or {}
    for k in ["LightGBM", "MLP", "LSTM", "DQN"]:
        if k in cards:
            c = cards[k]
            print(f"  {B}{k}{R0}: " + "  |  ".join(f"{x}={c[x]}" for x in ["trees", "total_leaves", "layers", "sequence_input", "network",
                                                                          "parameters", "objective", "sha256_16", "train_seconds_all_folds"] if x in c))
    sec("3.2  Logistic-regression baseline: largest coefficients")
    show(csv(3, "logreg_top_coefficients.csv").rename(columns={"Unnamed: 0": "feature"}) if csv(3, "logreg_top_coefficients.csv") is not None else None, n=8)
    sec("3.3  Model diversity on unseen 2026 days (mean daily rank correlation) -> why we blend")
    show(csv(3, "model_rank_correlation.csv").rename(columns={"Unnamed: 0": "pair"}) if csv(3, "model_rank_correlation.csv") is not None else None)
    print("  hybrid score = 0.50 rank(LightGBM) + 0.25 rank(MLP) + 0.25 rank(LSTM)")
    sec("3.4  Explainability: exact TreeSHAP (prediction = bias + sum of contributions)")
    kv(js(3, "shap_additivity.json"))
    show(csv(3, "shap_global_groups.csv"))
    sec("3.5  Worked example: why the top stock was ranked first")
    show(csv(3, "shap_example.csv"), ["feature", "group", "value", "contribution"], 10, {"value": "{:.4f}", "contribution": "{:+.5f}"})


# ======================================================================================================== 4
def c4():
    s = csv(4, "ai_signals_2026.csv")
    sec("4.1  AI sleeve - daily summary on 30 unseen 2026 days (DQN exposure + regime)")
    show(csv(4, "ai_signal_summary.csv"), n=30)
    if s is not None:
        last = s.date.max()
        sec(f"4.2  Signals for {last}: top-30 candidates -> TRADE / HOLD with every field")
        show(s[s.date == last], ["rank", "sym", "signal", "hybrid_score", "rank_lightgbm", "rank_mlp", "rank_lstm", "confidence", "regime",
                                 "rl_exposure", "capital_rs", "qty", "open_price", "realised_net_return_pct"], 15)
        print(f"\n  totals: {s.signal.value_counts().to_dict()} over {s.date.nunique()} days")
    sec("4.3  Signal quality (realised net return after costs)")
    q = js(4, "signal_quality.json")
    if q:
        show(pd.DataFrame(q["by_signal"]).T.reset_index().rename(columns={"index": "signal"}))
        print("  TRADE by model confidence:", q["trade_by_confidence"])
    sec("4.4  Momentum sleeve - BUY / SELL / HOLD / REDUCE / ADD at 66 monthly rebalances")
    show(csv(4, "momentum_signal_counts.csv"))
    m = csv(4, "momentum_signals.csv")
    if m is not None:
        d = m.date.max(); print(f"\n  latest rebalance {d}:"); show(m[m.date == d].sort_values("signal"), n=25)
    sec("4.5  What every signal record stores")
    kv(js(4, "signal_schema.json"))


# ======================================================================================================== 5
def c5():
    sec("5.1  Walk-forward folds (expanding window, no shuffling)")
    show(csv(5, "walk_forward_folds.csv"))
    sec("5.2  Test results on 188,098 unseen predictions per model (label = profitable after costs)")
    show(csv(5, "metrics_overall.csv"), fmt={c: "{:.3f}" for c in ["accuracy", "precision", "recall", "f1", "roc_auc", "rank_ic", "top_decile_hit"]}
         | {"ic_tstat": "{:.1f}", "top_decile_net_pct": "{:.3f}"})
    print("  final integrated model (hybrid + DQN):", js(5, "integrated_prediction_metrics.json"))
    sec("5.3  By test year (rank IC is positive in every year for every model)")
    by = csv(5, "metrics_by_year.csv")
    if by is not None:
        show(by.pivot(index="model", columns="year", values="rank_ic").round(3).reset_index())
    sec("5.4  Score deciles: higher score -> higher realised net return (bps)")
    d = csv(5, "deciles.csv")
    if d is not None:
        show(d.pivot(index="model", columns="decile", values="avg_net_return_bps").round(1).reset_index())
    sec("5.5  Portfolio results (top picks, after costs, 1x)")
    show(csv(5, "leaderboard_portfolio.csv"), ["model", "cagr_pct", "sharpe", "max_dd_pct", "pick_win_rate", "profit_factor", "train_sec"],
         fmt={"cagr_pct": "{:.1f}", "sharpe": "{:.2f}", "max_dd_pct": "{:.1f}", "pick_win_rate": "{:.1f}", "profit_factor": "{:.2f}", "train_sec": "{:.1f}"})
    show(csv(5, "integrated_model.csv"), ["model", "cagr_pct", "sharpe", "sortino", "max_dd_pct", "pick_win_pct", "profit_factor"],
         fmt={"cagr_pct": "{:.1f}", "sharpe": "{:.2f}", "sortino": "{:.2f}", "max_dd_pct": "{:.1f}", "pick_win_pct": "{:.1f}", "profit_factor": "{:.2f}"})
    lt = F[5] / "outputs" / "live_training" / "live_walkforward_summary.csv"
    if not lt.exists():
        lt = F[5] / "outputs" / "live_training" / "live_walkforward_summary_quick.csv"
    if lt.exists():
        sec("5.6  Live re-training run (train_walkforward_live.py) - " + ("2026 fold only" if "quick" in lt.name else "4 unseen years"))
        show(pd.read_csv(lt).round(3))
    sec("5.7  Hyperparameter optimisation (18 LightGBM settings, tuned on 2023 only)")
    g = csv(5, "tuning_grid.csv")
    show(g, ["rank_by_ic", "num_leaves", "min_data_in_leaf", "learning_rate", "val_rank_ic", "val_top_decile_bps", "production"], 8)
    t = js(5, "tuning_summary.json")
    if t:
        print(f"  production setting ranks {t['production_rank_by_ic']} of {t['grid_size']}; mean IC by setting: {t['mean_ic_by_setting']}")
    show(csv(5, "learning_curve.csv").T.reset_index() if csv(5, "learning_curve.csv") is not None else None)
    sec("5.8  Inference-speed optimisation (microseconds, median of 1,000 runs)")
    show(csv(5, "latency_before_after.csv")); show(csv(5, "latency_now.csv"))


# ======================================================================================================== 6
def c6():
    sec("6.1  Code base by area")
    show(csv(6, "code_by_area.csv"))
    kv(js(6, "inventory_summary.json"))
    sec("6.2  API endpoints (sample)")
    e = csv(6, "api_endpoints.csv")
    if e is not None:
        print("  by method:", e.method.value_counts().to_dict()); show(e, n=20)
    sec("6.3  Automated tests")
    kv(js(6, "test_summary.json"))
    show(csv(6, "test_results.csv"), ["test", "status", "seconds"], 60, {"seconds": "{:.2f}"})
    sec("6.4  End-to-end functional check")
    r = js(6, "end_to_end_report.json") or {}
    for k, v in r.items():
        if isinstance(v, dict):
            extra = ", ".join(f"{a}={b}" for a, b in v.items() if a not in ("status", "seconds"))
            print(f"  {G if v['status'] == 'PASS' else ''}{v['status']}{R0}  {k:<28} {v['seconds']:>6}s  {DIM}{extra[:120]}{R0}")
    print(f"  all passed: {r.get('_all_passed')}")
    sec("6.5  Screenshots of the running terminal")
    for p in sorted((F[6] / "outputs" / "screenshots").glob("*.jpg")):
        print("  ", p.relative_to(ROOT))
    print("\n  start the terminal:  start_terminal.cmd   ->  http://localhost:8600")


SECTIONS = {1: c1, 2: c2, 3: c3, 4: c4, 5: c5, 6: c6}
if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    which = list(SECTIONS) if not args or args[0] == "all" else [int(a) for a in args]
    for n in which:
        banner(f"CRITERION {n} - {TITLE[n]}")
        print(f"  folder: {F[n].relative_to(ROOT)}   |   README: {(F[n] / 'README.md').relative_to(ROOT)}")
        if "--run" in sys.argv:
            run(n)
        SECTIONS[n]()
    print(f"\n{G}{B}Done.{R0}")
