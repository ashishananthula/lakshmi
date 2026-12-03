"""Feature engineering on wide (date x symbol) price panels. Every feature uses past data only."""
import numpy as np
import pandas as pd


def returns(close: pd.DataFrame) -> pd.DataFrame:
    return close.pct_change(fill_method=None)


def realized_vol(close: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    return np.log(close).diff().rolling(n, min_periods=int(n * 0.8)).std() * np.sqrt(252)


def rsi(close: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def macd_hist(close: pd.DataFrame) -> pd.DataFrame:
    m = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    return (m - m.ewm(span=9, adjust=False).mean()) / close


def volume_z(volume: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    lv = np.log1p(volume)
    return (lv - lv.rolling(n).mean()) / lv.rolling(n).std()


def momentum_score(close: pd.DataFrame, value: pd.DataFrame, liq_cut: float = 0.2) -> pd.DataFrame:
    """Vol-adjusted 6m and 12m momentum skipping the last month (Jegadeesh-Titman; NSE momentum index style).
    Average of cross-sectional ranks; the least liquid 20% are excluded."""
    lr = np.log(close).diff()
    vol = lr.rolling(252, min_periods=200).std()
    m6 = close.shift(21) / close.shift(126) - 1
    m12 = close.shift(21) / close.shift(252) - 1
    liq = value.rolling(63, min_periods=40).median().rank(axis=1, pct=True) >= liq_cut
    rk = lambda x: x.where(liq).rank(axis=1, pct=True)
    return (rk(m6 / vol) + rk(m12 / vol)) / 2


def snapshot(panel: dict, date) -> pd.DataFrame:
    """Per-stock feature table for one date (used by the dashboard)."""
    c = panel["close"]
    i = c.index.get_indexer([pd.Timestamp(date)], method="pad")[0]
    win = slice(max(0, i - 300), i + 1)
    cc, vv, val = c.iloc[win], panel["volume"].iloc[win], panel["value"].iloc[win]
    t = pd.DataFrame({
        "close": cc.iloc[-1],
        "ret_1d_%": 100 * returns(cc).iloc[-1],
        "ret_20d_%": 100 * (cc.iloc[-1] / cc.iloc[-21] - 1),
        "vol_20d_%": 100 * realized_vol(cc).iloc[-1],
        "rsi_14": rsi(cc).iloc[-1],
        "macd_hist": macd_hist(cc).iloc[-1],
        "volume_z": volume_z(vv).iloc[-1],
        "momentum_score": momentum_score(cc, val).iloc[-1],
    })
    return t.dropna(subset=["close"])
