"""Exports the pre-open feature rows of the last 30 trading days (NIFTY 500 top-200 universe) so the
dashboard can run the saved LightGBM / MLP / LSTM / DQN models live. Reads kotakn caches read-only."""
import os, sys
sys.dont_write_bytecode = True
K = r"C:\Users\sreeu\OneDrive\Desktop\kotakn"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, K)
CACHE = os.path.join(HERE, "data_cache"); os.makedirs(CACHE, exist_ok=True)
os.chdir(CACHE)
import json, numpy as np, pandas as pd  # noqa: E402
import improve_model_d13 as r13  # noqa: E402

meta = json.load(open(os.path.join(HERE, "pretest", "models", "features.json")))
FEATS, PF, SEQ = meta["features"], meta["price_features"], meta["seq_len"]
T, U, extra = r13.load()
T = T.sort_values(["sym", "date"]).reset_index(drop=True)
for c in FEATS:
    T[c] = T[c].astype(np.float64).replace([np.inf, -np.inf], np.nan).clip(-1e6, 1e6).astype(np.float32)
g = T.groupby("sym")
seq = np.stack([g[PF].shift(k).to_numpy(np.float32) for k in range(SEQ - 1, -1, -1)], axis=1)
last_days = np.sort(T.date.unique())[-30:]
m = ((T.ytv_rank <= 200) & T.date.isin(last_days)).to_numpy()
rows = T.loc[m, ["date", "sym", "gap", "sigma", "yday", "r_v2", "open"]].reset_index(drop=True)
rows.to_parquet("live_rows.parquet")
np.savez_compressed("live_features.npz", X=T.loc[m, FEATS].to_numpy(np.float32), SEQ=seq[m],
                    feats=np.array(FEATS), pf=np.array(PF))
print(f"exported {m.sum()} rows, days {last_days[0]} -> {last_days[-1]}")
