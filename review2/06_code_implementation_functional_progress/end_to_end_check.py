"""Functional end-to-end check of the whole pipeline on real data (no server needed).

  1. Data      : daily panel loads (495 stocks) and the live feature matrix loads (30 unseen 2026 days).
  2. Models    : all saved models load (LightGBM, MLP, LSTM, DQN).
  3. Signals   : the reference engine (pandas/PyTorch) produces each day's decisions.
  4. Fast path : the microsecond engine produces IDENTICAL picks and exposure on every day.
  5. Backtest  : the momentum strategy runs end to end on the full panel with costs.
  6. Outputs   : the platform's backtest results exist and their headline numbers are reported.

Outputs -> outputs/: end_to_end_report.json, fast_vs_reference.csv
Run:  python review2/06_code_implementation_functional_progress/end_to_end_check.py      (~1 min)
"""
import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, out_dir  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUT = out_dir(__file__)
rep, t0 = {}, time.time()


def step(name, fn):
    a = time.time()
    try:
        info = fn()
        rep[name] = dict(status="PASS", seconds=round(time.time() - a, 2), **(info or {}))
    except Exception as e:                                            # report, never hide, a failure
        rep[name] = dict(status="FAIL", seconds=round(time.time() - a, 2), error=f"{type(e).__name__}: {e}"[:300])
    print(f"{rep[name]['status']:4}  {name}  ({rep[name]['seconds']} s)")


from astraquant import data  # noqa: E402
S = {}


def s1():
    S["panel"] = data.load_daily()
    rows, X, SEQ, feats, pf = data.load_live_features()
    return dict(stocks=int(S["panel"]["close"].shape[1]), panel_days=int(len(S["panel"]["close"])), live_days=int(rows.date.nunique()),
                features=len(feats), lstm_tensor=list(SEQ.shape[1:]))


def s2():
    from astraquant.live import LiveEngine
    S["le"] = LiveEngine()
    return dict(lightgbm_trees=S["le"].lgb.num_trees(), dqn_actions=list(map(float, S["le"].actions)))


def s3():
    S["ref"] = {d: S["le"].run_day(d) for d in S["le"].days()}
    return dict(days=len(S["ref"]), picks_per_day=int(np.median([len(o["picks"]) for o in S["ref"].values()])))


def s4():
    from astraquant.fastpath import FastEngine
    fe, le = FastEngine(S["le"]), S["le"]
    rows = []
    for d, o in S["ref"].items():
        m = (le.rows.date == d).to_numpy()
        R = le.rows[m]
        st = o["state"][fe.state_keys].to_numpy(np.float32)
        sc, _ = fe.score(le.X[m], le.SEQ[m])
        sel, expo, qty = fe.auction_path(sc, R.gap.to_numpy(), R.open.to_numpy().astype(float), st, C.CAPITAL * C.ALLOC_AI)
        same = list(R.sym.to_numpy()[sel]) == list(o["picks"].sym) and abs(expo - o["exposure"]) < 1e-9
        rows.append(dict(day=d, identical=same, exposure_ref=o["exposure"], exposure_fast=expo))
    F = pd.DataFrame(rows)
    F.to_csv(OUT / "fast_vs_reference.csv", index=False)
    if not F.identical.all():
        raise AssertionError(f"{int((~F.identical).sum())} day(s) differ")
    return dict(days_identical=f"{int(F.identical.sum())}/{len(F)}")


def s5():
    from astraquant.strategies import MomentumMA200
    from astraquant.backtest import metrics
    r, _ = MomentumMA200(top_n=20, regime="ma200", cost_bps=C.DELIVERY_COST_BPS).run(S["panel"])
    m = metrics(r)
    return dict(days=int(len(r)), **{k: round(float(v), 2) for k, v in m.items() if isinstance(v, (int, float, np.floating))})


def s6():
    sm = pd.read_csv(C.OUT / "summary.csv", index_col=0)
    p = sm.loc["PLATFORM (combined)"]
    return dict(platform_cagr_pct=round(p["CAGR_%"], 1), sharpe=round(p.Sharpe, 2), max_dd_pct=round(p["MaxDD_%"], 1),
                days=int(p.Days), note="backtest 2023 -> Oct 2026, after costs, walk-forward models")


for name, fn in [("1 data loads", s1), ("2 models load", s2), ("3 reference signals", s3), ("4 fast engine identical", s4),
                 ("5 momentum backtest runs", s5), ("6 platform outputs present", s6)]:
    step(name, fn)
rep["_all_passed"] = all(v["status"] == "PASS" for k, v in rep.items() if not k.startswith("_"))
rep["_total_seconds"] = round(time.time() - t0, 1)
json.dump(rep, open(OUT / "end_to_end_report.json", "w"), indent=2, default=str)
print(json.dumps(rep, indent=1, default=str))
