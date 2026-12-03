"""Data layer: NSE daily OHLCV panel for NIFTY 500 (cached locally) and AI model outputs."""
import os
import numpy as np
import pandas as pd
from . import config as C


def load_daily(refresh: bool = False) -> dict:
    """Returns dict of wide DataFrames (date x symbol): open, high, low, close, volume, value."""
    cache = C.CACHE / "daily_ohlcv.parquet"
    if cache.exists() and not refresh:
        long = pd.read_parquet(cache)
    else:
        frames = []
        for f in sorted(os.listdir(C.DAILY_DIR)):
            if not f.endswith(".csv.gz"):
                continue
            d = pd.read_csv(C.DAILY_DIR / f, usecols=[1, 2, 3, 4, 5, 6])
            d.columns = ["ts", "open", "high", "low", "close", "volume"]
            d["date"] = pd.to_datetime(d["ts"].str.slice(0, 10))
            d["sym"] = f.split("_1D_")[0]
            frames.append(d.drop(columns="ts").drop_duplicates("date"))
        long = pd.concat(frames, ignore_index=True)
        long.to_parquet(cache)
    panel = {k: long.pivot(index="date", columns="sym", values=k).sort_index() for k in ["open", "high", "low", "close", "volume"]}
    panel["value"] = panel["close"] * panel["volume"]
    return panel


def load_ai_scores() -> pd.DataFrame:
    """Walk-forward per-stock scores of every model (LightGBM, MLP, LSTM, ...) + actual net short return r_v2."""
    S = pd.read_parquet(C.ZOO / "scores.parquet")
    S["dt"] = pd.to_datetime(S.date.astype(str))
    return S


def load_rl_exposure() -> pd.Series:
    d = pd.read_csv(C.INTEG / "daily.csv", index_col=0, parse_dates=True)
    return d["exposure"]


def load_live_features():
    p = C.CACHE / "live_features.npz"
    if not p.exists():
        return None
    z = np.load(p, allow_pickle=True)
    meta = pd.read_parquet(C.CACHE / "live_rows.parquet")
    return meta, z["X"], z["SEQ"], list(z["feats"]), list(z["pf"])
