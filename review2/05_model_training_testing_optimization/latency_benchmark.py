"""Inference-speed optimisation: measures the optimised engine on a real unseen trading day.

Optimisations in astraquant/fastpath.py (identical outputs to the original models - checked on 30/30 days):
  LightGBM trees flattened to arrays + numba-compiled traversal · MLP / LSTM / DQN as raw NumPy with the trained weights
  · imputer and scaler pre-computed as vectors · ranking with argsort / argpartition instead of pandas.
Each stage is run 20 times to warm up, then timed 1,000 times; median and 99th percentile in microseconds.
"Before" = the first implementation (pandas + scikit-learn + PyTorch), measured earlier on the same machine.

Outputs -> outputs/: latency_now.csv, latency_before_after.csv
Run:  python review2/05_model_training_testing_optimization/latency_benchmark.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import out_dir  # noqa: E402
import pandas as pd  # noqa: E402
from threadpoolctl import threadpool_limits  # noqa: E402
from astraquant.fastpath import FastEngine, benchmark  # noqa: E402
from astraquant.live import LiveEngine  # noqa: E402

OUT = out_dir(__file__)
le = LiveEngine()
fe = FastEngine(le)
day = le.days()[-1]
with threadpool_limits(1):
    benchmark(fe, day, reps=200)                     # extra warm-up pass (JIT compile + caches)
    res = benchmark(fe, day, reps=1000)
n = res.pop("_n_stocks")
LABEL = {"AUCTION critical path (filter+top8+DQN+qty)": "Decision at the open (select + size + order qty)",
         "FULL path (all models + selection + sizing)": "Full universe: all models + selection + sizing"}
rows = [dict(stage=LABEL.get(k, k), median_us=round(v["median_us"], 1), p99_us=round(v["p99_us"], 1)) for k, v in res.items()]
now = pd.DataFrame(rows)
now["scope"] = now.stage.map(lambda s: "one stock" if s.startswith("Single stock") else "full daily universe")
now.to_csv(OUT / "latency_now.csv", index=False)
print("day", day); print(now.to_string(index=False))

before = pd.DataFrame([
    ["Single stock: LightGBM", 157, "Single stock: LightGBM"],
    ["Single stock: LightGBM + MLP + LSTM", 1174, "Single stock: all 3 models"],
    ["DQN position sizing", 5010, "DQN sizing (NumPy)"],
    ["Full universe: all models + selection + sizing", 87900, "Full universe: all models + selection + sizing"]],
    columns=["stage", "before_us", "key"])
m = before.merge(now, left_on="key", right_on="stage", suffixes=("", "_now"))
m["speed_up_x"] = (m.before_us / m.median_us).round(1)
m[["stage", "before_us", "median_us", "p99_us", "speed_up_x"]].rename(columns={"median_us": "after_median_us", "p99_us": "after_p99_us"}).to_csv(
    OUT / "latency_before_after.csv", index=False)
print(m[["stage", "before_us", "median_us", "speed_up_x"]].to_string(index=False))
