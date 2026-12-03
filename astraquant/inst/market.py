"""Broker-terminal data: symbol search, quotes, movers, candles, watchlists, funds / positions / holdings.

Prices come from the read-only NSE daily and 1-minute files. The data ends on the last session in the files, so every
quote carries its `asof` date - this is a historical / paper environment, not a live feed.
"""
import json
from functools import lru_cache

import numpy as np
import pandas as pd

from .. import config as C
from . import audit, core, db, marketdata as MD
from .security import AuthError, Principal

DEFAULT_WATCH = ["RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "SBIN", "BHARTIARTL", "LT", "ITC", "AXISBANK",
                 "KOTAKBANK", "BAJFINANCE", "MARUTI", "SUNPHARMA", "TATASTEEL", "SAIL"]
MAX_LISTS, MAX_SYMS = 5, 50


def _panel():
    from . import dataquality
    return dataquality.panel()


def asof() -> pd.Timestamp:
    return _panel()["close"].index.max()


@lru_cache(maxsize=1)
def _names():
    c = MD.constituents()
    syms = set(_panel()["close"].columns)
    c = c[c.sym.isin(syms)]
    extra = sorted(syms - set(c.sym))
    return pd.concat([c, pd.DataFrame({"sym": extra, "sector": "Unknown", "company": extra})], ignore_index=True)


def search(q: str, limit=15) -> list:
    q = (q or "").strip().upper()
    if not q:
        return []
    n = _names()
    m = n[n.sym.str.contains(q, regex=False) | n.company.str.upper().str.contains(q, regex=False)].copy()
    m["rank"] = np.where(m.sym == q, 0, np.where(m.sym.str.startswith(q), 1, 2))
    m = m.sort_values(["rank", "sym"]).head(limit)
    return [{"symbol": r.sym, "company": r.company, "sector": r.sector, "exchange": "NSE"} for r in m.itertuples()]


def quotes(syms) -> dict:
    p = _panel()
    c = p["close"]
    d = asof()
    i = c.index.get_loc(d)
    yr = c.index[max(0, i - 251):i + 1]
    out = {}
    for s in syms:
        if s not in c.columns or pd.isna(c.at[d, s]):
            continue
        prev = c[s].iloc[:i].dropna()
        pc = float(prev.iloc[-1]) if len(prev) else np.nan
        ltp = float(c.at[d, s])
        out[s] = {"symbol": s, "ltp": ltp, "prev_close": pc, "change": ltp - pc, "change_pct": 100 * (ltp / pc - 1) if pc else None,
                  "open": float(p["open"].at[d, s]), "high": float(p["high"].at[d, s]), "low": float(p["low"].at[d, s]),
                  "volume": float(p["volume"].at[d, s]), "high_52w": float(p["high"][s].reindex(yr).max()),
                  "low_52w": float(p["low"][s].reindex(yr).min())}
    return core.clean({"asof": d.strftime("%Y-%m-%d"), "quotes": out})


@lru_cache(maxsize=4)
def _index_series():
    r = _panel()["close"].pct_change(fill_method=None)
    ew = r.mean(axis=1).fillna(0)
    return 1000 * (1 + ew).cumprod()


def movers(n=8) -> dict:
    p = _panel()
    c = p["close"]
    d = asof()
    i = c.index.get_loc(d)
    ch = (c.iloc[i] / c.iloc[i - 1] - 1).dropna() * 100
    val = p["value"].iloc[i].dropna()
    idx = _index_series()
    row = lambda s: {"symbol": s, "ltp": float(c.at[d, s]), "change_pct": float(ch[s])}
    return core.clean({
        "asof": d.strftime("%Y-%m-%d"),
        "index": {"name": "NIFTY 500 EW (computed)", "level": float(idx.iloc[-1]), "change_pct": float(100 * (idx.iloc[-1] / idx.iloc[-2] - 1)),
                  "x": [x.strftime("%Y-%m-%d") for x in idx.index[-120:]], "y": idx.iloc[-120:].round(2).tolist()},
        "breadth": {"advances": int((ch > 0).sum()), "declines": int((ch < 0).sum()), "unchanged": int((ch == 0).sum())},
        "gainers": [row(s) for s in ch.nlargest(n).index], "losers": [row(s) for s in ch.nsmallest(n).index],
        "active": [dict(row(s), value_cr=float(val[s] / 1e7)) for s in val.nlargest(n).index if s in ch.index]})


def candles(sym: str, interval: str = "D", days: int = 120, before: str = None) -> dict:
    """OHLCV bars. Intraday intervals come from the 1-minute NSE files (IST); `before` (YYYY-MM-DD) pages back in history.
    `t` is epoch seconds of the IST wall-clock time (chart libraries then display IST without conversion)."""
    p = _panel()
    if sym not in p["close"].columns:
        raise AuthError(404, "unknown_symbol", "Unknown symbol")
    if interval == "D":
        s = p["close"][sym].dropna()
        if before:
            s = s[s.index < pd.Timestamp(before)]
        idx = s.index[-days:]
        df = pd.DataFrame({k: p[k][sym].reindex(idx) for k in ("open", "high", "low", "close", "volume")})
        more = len(s) > len(idx)
    else:
        if interval not in ("1", "3", "5", "10", "15", "30", "60"):
            raise AuthError(400, "bad_interval", "interval must be 1, 3, 5, 10, 15, 30, 60 or D")
        m = MD.load_minute(sym, "minute")
        m = m[~m.index.duplicated()]
        if before:
            m = m[m.index < pd.Timestamp(before)]
        allsess = pd.Index(m.index.normalize().unique())
        sess = allsess[-max(1, min(days, 60)):]
        more = len(allsess) > len(sess)
        m = m[m.index.normalize().isin(sess)]
        if interval == "1":
            df = m
        else:
            df = m.groupby(m.index.normalize()).apply(
                lambda g: g.resample(f"{interval}min", origin="start").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}))
            df.index = df.index.droplevel(0)
        df = df.dropna()
    t = (df.index.view("int64") // 10 ** 9 if df.index.dtype == "datetime64[ns]" else df.index.astype("datetime64[s]").astype("int64")).tolist()
    return core.clean({"symbol": sym, "interval": interval, "t": t,
                       "x": [x.strftime("%Y-%m-%d %H:%M" if interval != "D" else "%Y-%m-%d") for x in df.index],
                       **{k: df[k].round(2).tolist() for k in ("open", "high", "low", "close")}, "volume": df.volume.tolist(),
                       "more": bool(more), "first": df.index.min().strftime("%Y-%m-%d") if len(df) else None})


@lru_cache(maxsize=1)
def _minute_coverage():
    """Per symbol 1-minute file coverage, read from the file names of the read-only NSE folder (no file is opened)."""
    out = {}
    for f in MD.breaker.call(MD._list, MD.source_dirs()["minute"]):
        if f.endswith(".csv.gz") and "_1_" in f:
            sym, rest = f.split("_1_", 1)
            a, b = rest.replace(".csv.gz", "").split("_to_")
            out[sym] = (a, b)
    return out


def universe() -> dict:
    """Every NIFTY 500 symbol in the data with its latest daily quote and 1-minute coverage."""
    p = _panel()
    c = p["close"]
    d = asof()
    i = c.index.get_loc(d)
    ch = (c.iloc[i] / c.iloc[i - 1] - 1) * 100
    cov = _minute_coverage()
    rows = []
    for r in _names().itertuples():
        s = r.sym
        if s not in c.columns or pd.isna(c.at[d, s]):
            continue
        a, b = cov.get(s, (None, None))
        rows.append({"symbol": s, "company": r.company, "sector": r.sector, "ltp": float(c.at[d, s]),
                     "change_pct": None if pd.isna(ch[s]) else float(ch[s]), "volume": float(p["volume"].at[d, s]),
                     "value_cr": float(p["value"].at[d, s] / 1e7), "minute_from": a, "minute_to": b})
    return core.clean({"asof": d.strftime("%Y-%m-%d"), "n": len(rows), "with_minute": sum(1 for x in rows if x["minute_from"]),
                       "rows": sorted(rows, key=lambda x: -(x["value_cr"] or 0))})


# ------------------------------------------------------------------ watchlists (per user)
def watchlists(p: Principal) -> list:
    rows = db.q("SELECT position, name, symbols FROM watchlists WHERE user_id=? ORDER BY position", (p.user_id,))
    if not rows:
        syms = [s for s in DEFAULT_WATCH if s in _panel()["close"].columns]
        for k in range(1, MAX_LISTS + 1):
            db.x("INSERT INTO watchlists(user_id,position,name,symbols,updated_at) VALUES(?,?,?,?,?)",
                 (p.user_id, k, f"Watchlist {k}", json.dumps(syms if k == 1 else []), core.now_iso()))
        rows = db.q("SELECT position, name, symbols FROM watchlists WHERE user_id=? ORDER BY position", (p.user_id,))
    for r in rows:
        r["symbols"] = json.loads(r["symbols"])
    return rows


def save_watchlist(p: Principal, position: int, symbols=None, name=None):
    if not 1 <= position <= MAX_LISTS:
        raise AuthError(400, "bad_list", "Watchlist number must be 1-5")
    watchlists(p)
    if symbols is not None:
        valid = set(_panel()["close"].columns)
        symbols = list(dict.fromkeys(s.upper() for s in symbols))
        bad = [s for s in symbols if s not in valid]
        if bad:
            raise AuthError(400, "unknown_symbol", f"Unknown symbols: {', '.join(bad[:5])}")
        if len(symbols) > MAX_SYMS:
            raise AuthError(400, "too_many", f"A watchlist holds at most {MAX_SYMS} symbols")
        db.x("UPDATE watchlists SET symbols=?, updated_at=? WHERE user_id=? AND position=?", (json.dumps(symbols), core.now_iso(), p.user_id, position))
    if name is not None:
        name = name.strip()[:24] or f"Watchlist {position}"
        db.x("UPDATE watchlists SET name=?, updated_at=? WHERE user_id=? AND position=?", (name, core.now_iso(), p.user_id, position))
    return watchlists(p)


# ------------------------------------------------------------------ funds / positions / holdings (paper account)
def account(mode: str = "paper") -> dict:
    from . import riskctl
    cap = riskctl.limits()["capital_rs"]
    led = {r["kind"]: r["a"] for r in db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode=? GROUP BY kind", (mode,))}
    pos = db.q("SELECT strategy, symbol, qty, avg_price, realized_pnl, updated_at FROM positions WHERE mode=? ORDER BY updated_at DESC", (mode,))
    q = quotes([r["symbol"] for r in pos])["quotes"]
    used, unreal = 0.0, 0.0
    for r in pos:
        lt = q.get(r["symbol"], {}).get("ltp")
        r["ltp"] = lt
        r["unrealized_pnl"] = (lt - r["avg_price"]) * r["qty"] if (lt and r["qty"]) else 0.0
        r["pnl"] = r["realized_pnl"] + r["unrealized_pnl"]
        r["value"] = abs(r["qty"]) * (lt or r["avg_price"])
        used += abs(r["qty"]) * r["avg_price"]
        unreal += r["unrealized_pnl"]
    realized, charges = led.get("realized_pnl", 0.0), led.get("charges", 0.0)
    today = db.q1("SELECT MAX(trade_date) d FROM ledger WHERE mode=?", (mode,))["d"]
    day = db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode=? AND trade_date=? GROUP BY kind", (mode, today)) if today else []
    return core.clean({
        "mode": mode, "asof": asof().strftime("%Y-%m-%d"),
        "funds": {"opening_balance": cap, "realized_pnl": realized, "charges": charges, "unrealized_pnl": unreal,
                  "used_margin": used, "available_margin": cap + realized + charges - used, "net_worth": cap + realized + charges + unreal,
                  "margin_rule": "No leverage: margin = 100% of position value"},
        "last_session": {"trade_date": today, "pnl": sum(x["a"] for x in day)},
        "positions": pos,
        "open_positions": sum(1 for r in pos if r["qty"]),
    })


def holdings() -> dict:
    """Momentum sleeve holdings at the end of the paper replay, with average cost from each holding's entry day."""
    h = pd.read_parquet(C.OUT / "mom_holdings.parquet")
    eq = pd.read_parquet(C.OUT / "equity.parquet")
    p = _panel()
    c = p["close"]
    last = h.date.max()
    cur = h[h.date == last]
    mom_eq = float(eq.mom_equity.iloc[-1])
    rows = []
    for r in cur.itertuples():
        hist = h[h.sym == r.sym].date.drop_duplicates().sort_values()
        gaps = (hist.diff().dt.days > 7).cumsum()
        start = hist[gaps == gaps.iloc[-1]].iloc[0]
        avg = float(c.at[start, r.sym]) if start in c.index else np.nan
        ltp = float(c[r.sym].dropna().iloc[-1])
        prev = float(c[r.sym].dropna().iloc[-2])
        qty = int(r.w * mom_eq // ltp)
        rows.append({"symbol": r.sym, "qty": qty, "avg_price": avg, "ltp": ltp, "invested": qty * avg, "current": qty * ltp,
                     "pnl": qty * (ltp - avg), "pnl_pct": 100 * (ltp / avg - 1) if avg else None, "day_change_pct": 100 * (ltp / prev - 1),
                     "since": start.strftime("%Y-%m-%d"), "sector": MD.sector_map().get(r.sym, "Unknown")})
    inv = sum(x["invested"] for x in rows); cur_v = sum(x["current"] for x in rows)
    return core.clean({"asof": last.strftime("%Y-%m-%d"), "rows": sorted(rows, key=lambda x: -x["current"]),
                       "invested": inv, "current": cur_v, "pnl": cur_v - inv, "pnl_pct": 100 * (cur_v / inv - 1) if inv else None,
                       "day_pnl": sum(x["current"] * x["day_change_pct"] / (100 + x["day_change_pct"]) for x in rows),
                       "basis": "Momentum sleeve of the paper replay (backtest-driven), not a demat account"})
