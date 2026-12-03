"""Market data feed over the read-only NSE source folders (1-minute and daily OHLCV from Fyers).

All reads go through a circuit breaker + retry. When the source cannot be read, the feed reports DOWN and every
consumer (data-quality gate, pipeline) refuses to produce executable orders. Nothing here ever writes to the source.
"""
import hashlib, os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .. import config as C
from . import core
from .resilience import CircuitBreaker, retry

MIN_DIR = C.DAILY_DIR.parent / "1"                                   # 1-minute bars, Oct 2021 -> Oct 2026
RECENT_DIR = C.DAILY_DIR.parents[1] / "last_30_days" / "1"           # 1-minute bars, last ~21 sessions
SESSION_START, SESSION_END, BARS_PER_SESSION = "09:15", "15:29", 375

breaker = CircuitBreaker("market_data_feed", fail_threshold=3, cooldown_s=30)
_override_dirs = {}            # tests / failover can point the feed elsewhere


def source_dirs():
    return {"daily": Path(_override_dirs.get("daily", C.DAILY_DIR)), "minute": Path(_override_dirs.get("minute", MIN_DIR)),
            "recent": Path(_override_dirs.get("recent", RECENT_DIR))}


def set_source(kind, path):
    _override_dirs[kind] = str(path)
    load_minute.cache_clear()


def clear_source_overrides():
    _override_dirs.clear(); load_minute.cache_clear(); breaker.reset()


@retry(times=3, base_delay=0.05)
def _list(d: Path):
    if not d.is_dir():
        raise FileNotFoundError(f"source folder unavailable: {d}")
    return os.listdir(d)


def health() -> dict:
    out = {}
    for k, d in source_dirs().items():
        try:
            n = len(breaker.call(_list, d))
            out[k] = {"ok": n > 0, "files": n, "path": str(d)}
        except Exception as e:
            out[k] = {"ok": False, "error": str(e)[:200], "path": str(d)}
    ok = out["daily"]["ok"] and out["minute"]["ok"]
    return {"status": "UP" if ok else "DOWN", "sources": out, "breaker": breaker.snapshot()}


def is_up() -> bool:
    return health()["status"] == "UP"


def fingerprint(kind: str) -> dict:
    d = source_dirs()[kind]
    files = sorted(f for f in breaker.call(_list, d) if f.endswith(".csv.gz"))
    h = hashlib.sha256()
    tot, newest = 0, 0.0
    for f in files:
        st = (d / f).stat()
        tot += st.st_size; newest = max(newest, st.st_mtime)
        h.update(f"{f}:{st.st_size}:{int(st.st_mtime)}".encode())
    return {"source": kind, "fingerprint": h.hexdigest()[:24], "files": len(files), "bytes": tot,
            "newest_mtime": pd.Timestamp(newest, unit="s").isoformat() if newest else None}


def _file_for(sym: str, kind: str):
    d = source_dirs()[kind]
    for f in breaker.call(_list, d):
        if f.startswith(f"{sym}_1_") and f.endswith(".csv.gz"):
            return d / f
    return None


@lru_cache(maxsize=12)
def load_minute(sym: str, kind: str = "minute") -> pd.DataFrame:
    """All 1-minute bars of a symbol, timestamps converted to IST (naive)."""
    f = _file_for(sym, kind)
    if f is None:
        raise FileNotFoundError(f"no 1-minute file for {sym} in {kind}")

    def read():
        d = pd.read_csv(f, usecols=["timestamp_ist", "open", "high", "low", "close", "volume"], engine="pyarrow")
        ts = pd.to_datetime(d.pop("timestamp_ist"), utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        d.index = ts
        d.index.name = "ts"
        d = d.sort_index(kind="stable")
        return d.astype({"open": "float64", "high": "float64", "low": "float64", "close": "float64", "volume": "float64"})
    return breaker.call(read)


def minute_day(sym: str, day) -> pd.DataFrame:
    """Bars of one session. day: int YYYYMMDD, str or Timestamp."""
    d = pd.Timestamp(str(day))
    kind = "recent" if (_file_for(sym, "recent") is not None and d >= pd.Timestamp("2026-09-29")) else "minute"
    m = load_minute(sym, kind)
    s = d.normalize()
    i0, i1 = m.index.searchsorted(s), m.index.searchsorted(s + pd.Timedelta(days=1))
    return m.iloc[i0:i1]


def expected_session_index(day) -> pd.DatetimeIndex:
    d = pd.Timestamp(str(day)).normalize()
    return pd.date_range(d + pd.Timedelta("09:15:00"), d + pd.Timedelta("15:29:00"), freq="1min")


def volume_profile(sym: str, lookback_days: int = 20, before=None) -> pd.Series:
    """Average share of daily volume traded in each minute of the session (used by VWAP scheduling)."""
    m = load_minute(sym, "recent" if _file_for(sym, "recent") is not None else "minute")
    if before is not None:
        m = m[m.index < pd.Timestamp(str(before))]
    days = pd.Index(m.index.normalize().unique())[-lookback_days:]
    m = m[m.index.normalize().isin(days)]
    if m.empty:
        return pd.Series(1.0 / BARS_PER_SESSION, index=range(BARS_PER_SESSION))
    mins = (m.index.hour * 60 + m.index.minute) - (9 * 60 + 15)
    share = m.volume.groupby(m.index.normalize()).transform(lambda v: v / max(v.sum(), 1))
    prof = share.groupby(mins).mean().reindex(range(BARS_PER_SESSION)).fillna(0)
    return prof / prof.sum()


def spread_estimate_bps(sym: str, before=None, days: int = 10) -> float:
    """Corwin-Schultz (2012) high-low spread estimator on 1-minute bars, median over recent sessions.
    Quote data is not available for every stock, so this is an estimate from trade bars."""
    m = load_minute(sym, "recent" if _file_for(sym, "recent") is not None else "minute")
    if before is not None:
        m = m[m.index < pd.Timestamp(str(before))]
    keep = pd.Index(m.index.normalize().unique())[-days:]
    m = m[m.index.normalize().isin(keep)]
    if len(m) < 50:
        return np.nan
    h, l = np.log(m.high.to_numpy()), np.log(m.low.to_numpy())
    b = (h[1:] - l[1:]) ** 2 + (h[:-1] - l[:-1]) ** 2
    g = (np.maximum(h[1:], h[:-1]) - np.minimum(l[1:], l[:-1])) ** 2
    k = 3 - 2 * np.sqrt(2)
    a = (np.sqrt(2 * b) - np.sqrt(b)) / k - np.sqrt(np.maximum(g / k, 0))
    s = 2 * (np.exp(a) - 1) / (1 + np.exp(a))
    s = np.clip(s, 0, None)
    return float(np.nanmedian(s) * 1e4)


def constituents() -> pd.DataFrame:
    """Company / industry list (read-only copy of the NSE index file in the data folder)."""
    f = C.KOTAK / "data" / "global_raw" / "ind_nifty500list.csv"
    if f.exists():
        d = pd.read_csv(f)
        return d.rename(columns={"Symbol": "sym", "Industry": "sector", "Company Name": "company"})[["sym", "sector", "company"]]
    return pd.DataFrame(columns=["sym", "sector", "company"])


@lru_cache(maxsize=1)
def sector_map() -> dict:
    c = constituents()
    return dict(zip(c.sym, c.sector))


def corporate_actions() -> pd.DataFrame:
    f = C.KOTAK / "data" / "news" / "nse_corporate_actions.parquet"
    if not f.exists():
        return pd.DataFrame(columns=["symbol", "ex_date", "purpose"])
    c = pd.read_parquet(f, columns=["symbol", "series", "ex_date", "purpose"])
    c = c[(c.series == "EQ") & c.purpose.str.contains("split|bonus|sub-division|consolidat", case=False, na=False)]
    c["ex_date"] = pd.to_datetime(c.ex_date)
    return c


def holidays() -> set:
    """Optional official NSE holiday list: <data_dir>/nse_holidays.csv with a 'date' column."""
    f = core.data_dir() / "nse_holidays.csv"
    if f.exists():
        return set(pd.to_datetime(pd.read_csv(f)["date"]).dt.normalize())
    return set()
