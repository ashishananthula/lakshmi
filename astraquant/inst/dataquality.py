"""Module 5 - market data validation, 0-100 Data Quality Score and the execution gate.

Checks (daily panel = 495 NSE stocks x 5 years; 1-minute bars = sampled / requested symbols):
  completeness   missing daily rows vs the consensus exchange calendar; missing 1-minute candles per session
  consistency    OHLC rules (low <= open,close <= high, low <= high), duplicate timestamps
  validity       non-positive prices, unexplained price jumps, abnormal volume, bars outside 09:15-15:29, weekend dates
  freshness      business days between the newest bar and the trading day being executed
  reliability    reconciliation of daily bars against aggregated 1-minute bars + feed circuit-breaker state
Corporate actions: price jumps on split/bonus ex-dates are checked against NSE corporate-action records.
"""
import json, time

import numpy as np
import pandas as pd

from .. import config as C, data as D
from . import audit, core, db, governance, marketdata as MD

WEIGHTS = {"completeness": 0.25, "consistency": 0.20, "validity": 0.20, "freshness": 0.20, "reliability": 0.15}
_panel = {}


def panel():
    if "p" not in _panel:
        _panel["p"] = D.load_daily()
    return _panel["p"]


def set_panel(p):          # tests inject corrupted copies
    _panel["p"] = p


def _bdays(a, b) -> int:
    return int(max(0, np.busday_count(pd.Timestamp(a).date(), pd.Timestamp(b).date())))


def freshness_score(last_date, as_of) -> tuple:
    lag = _bdays(last_date, as_of)
    mx = float(db.get_setting("dq_max_staleness_days"))
    score = 100.0 if lag <= 1 else max(0.0, 100.0 * (1 - (lag - 1) / (2 * mx)))
    return score, lag


# ------------------------------------------------------------------ daily panel checks (vectorised)
def check_daily(p=None, as_of=None) -> dict:
    p = p or panel()
    o, h, l, c, v = (p[k] for k in ("open", "high", "low", "close", "volume"))
    issues = []
    cal_count = c.notna().sum(1)
    calendar = c.index[cal_count >= 0.5 * c.shape[1]]                      # consensus trading calendar
    weekend_all = c.index[c.index.day_of_week >= 5]
    weekend = weekend_all[~weekend_all.isin(calendar)]                     # weekend rows outside any real session
    special = weekend_all[weekend_all.isin(calendar)]                      # e.g. Muhurat / special Saturday sessions
    hol = MD.holidays()
    off_cal = [d for d in c.index if d not in set(calendar) or d in hol]
    first = c.apply(lambda s: s.first_valid_index())
    exp = pd.DataFrame(False, index=calendar, columns=c.columns)
    for s, f in first.items():
        if f is not None:
            exp.loc[exp.index >= f, s] = True
    cc = c.reindex(calendar)
    missing = (exp & cc.isna())
    miss_by_sym = missing.sum()
    n_exp = int(exp.values.sum())
    present = c.notna()
    bad_ohlc = present & ((h < l) | (h < np.maximum(o, c) - 1e-6) | (l > np.minimum(o, c) + 1e-6))
    nonpos = present & ((c <= 0) | (o <= 0) | (h <= 0) | (l <= 0))
    neg_vol = present & (v < 0)
    r = np.log(c / c.shift(1))
    # price jumps: |log return| > 20% that are not explained by a split / bonus ex-date
    ca = MD.corporate_actions()
    ca_keys = set(zip(ca.symbol, ca.ex_date.dt.normalize()))
    jumps = (r.abs() > np.log(1.2))
    js = jumps.stack()
    js = js[js]
    unexplained, explained = [], []
    for (d, s) in js.index:
        rec = {"date": d.strftime("%Y-%m-%d"), "sym": s, "ret_pct": round(100 * (np.exp(r.at[d, s]) - 1), 2)}
        near = any((s, d - pd.Timedelta(days=k)) in ca_keys for k in range(0, 4))
        (explained if near else unexplained).append(rec)
    # abnormal volume: > 20x the trailing 60-day median
    med = v.rolling(60, min_periods=20).median().shift(1)
    abn_vol = present & (v > 20 * med) & (med > 0)
    ab = abn_vol.stack()
    ab = ab[ab]
    rows = int(present.values.sum())
    last = c.index.max()
    as_of = pd.Timestamp(as_of) if as_of is not None else last
    fs, lag = freshness_score(last, as_of)
    comp = 100.0 * (1 - missing.values.sum() / max(n_exp, 1))
    cons = 100.0 * (1 - bad_ohlc.values.sum() / max(rows, 1)) - min(20.0, 5.0 * len(weekend))
    val = 100.0 * (1 - (nonpos.values.sum() + neg_vol.values.sum() + len(unexplained) + 0.2 * len(ab)) / max(rows, 1) * 50)
    if len(miss_by_sym[miss_by_sym > 0]):
        issues.append({"check": "missing_daily_rows", "severity": "warning", "count": int(missing.values.sum()),
                       "top": {k: int(x) for k, x in miss_by_sym.sort_values(ascending=False).head(10).items() if x > 0}})
    if bad_ohlc.values.any():
        bo = bad_ohlc.stack(); bo = bo[bo]
        issues.append({"check": "ohlc_inconsistent", "severity": "critical", "count": int(len(bo)),
                       "examples": [{"date": d.strftime("%Y-%m-%d"), "sym": s} for d, s in bo.index[:10]]})
    if nonpos.values.any():
        issues.append({"check": "non_positive_price", "severity": "critical", "count": int(nonpos.values.sum())})
    if neg_vol.values.any():
        issues.append({"check": "negative_volume", "severity": "critical", "count": int(neg_vol.values.sum())})
    if len(weekend):
        issues.append({"check": "weekend_dates", "severity": "warning", "count": len(weekend), "dates": [d.strftime("%Y-%m-%d") for d in weekend[:10]]})
    if len(special):
        issues.append({"check": "special_weekend_sessions", "severity": "info", "count": len(special),
                       "dates": [d.strftime("%Y-%m-%d") for d in special[:10]],
                       "note": "Weekend sessions traded by most stocks (e.g. Muhurat / special sessions) - verify against the NSE circular"})
    if off_cal:
        issues.append({"check": "off_calendar_dates", "severity": "info", "count": len(off_cal),
                       "dates": [d.strftime("%Y-%m-%d") for d in off_cal[:10]]})
    if unexplained:
        issues.append({"check": "unexplained_price_jump", "severity": "warning", "count": len(unexplained), "examples": unexplained[:15],
                       "note": "Close-to-close move above 20% with no split/bonus record - often genuine news, check before use"})
    if explained:
        issues.append({"check": "corporate_action_jump", "severity": "info", "count": len(explained), "examples": explained[:15],
                       "note": "Jump on a split/bonus ex-date: series is not back-adjusted around this date"})
    if len(ab):
        issues.append({"check": "abnormal_volume", "severity": "info", "count": int(len(ab)),
                       "examples": [{"date": d.strftime("%Y-%m-%d"), "sym": s} for d, s in ab.index[-10:]]})
    if lag > 1:
        issues.append({"check": "stale_data", "severity": "critical" if fs < float(db.get_setting("dq_min_score")) else "warning",
                       "lag_business_days": lag, "last_bar": last.strftime("%Y-%m-%d"), "as_of": as_of.strftime("%Y-%m-%d")})
    # per-symbol score (used by the gate for the symbols an order touches)
    sym_rows = present.sum()
    sym_bad = bad_ohlc.sum() + nonpos.sum()
    uj = pd.Series(0, index=c.columns, dtype=float)
    for u in unexplained:
        uj[u["sym"]] += 1
    exp_sym = exp.sum()
    sym_score = (100 * (1 - miss_by_sym / exp_sym.clip(lower=1)) * 0.5 + 100 * (1 - (sym_bad + uj) / sym_rows.clip(lower=1) * 20).clip(0, 1) * 0.5)
    last_by_sym = c.apply(lambda s: s.last_valid_index())
    stale_sym = [s for s, d in last_by_sym.items() if d is not None and _bdays(d, last) > 2]
    for s in stale_sym:
        sym_score[s] = min(sym_score[s], 50.0)
    if stale_sym:
        issues.append({"check": "symbol_feed_stopped", "severity": "warning", "count": len(stale_sym), "symbols": stale_sym[:20]})
    return {"components": {"completeness": max(0.0, comp), "consistency": max(0.0, cons), "validity": max(0.0, min(100.0, val)),
                           "freshness": fs}, "issues": issues, "symbol_scores": {k: round(float(x), 2) for k, x in sym_score.items()},
            "stats": {"symbols": int(c.shape[1]), "rows": rows, "calendar_days": len(calendar), "first": c.index.min().strftime("%Y-%m-%d"),
                      "last": last.strftime("%Y-%m-%d"), "lag_business_days": lag, "missing_rows": int(missing.values.sum())}}


# ------------------------------------------------------------------ 1-minute checks
def check_minute_symbol(sym: str, days=None, kind: str = None) -> dict:
    """Validate 1-minute bars of one symbol (all sessions in the file, or only `days`)."""
    kind = kind or ("recent" if MD._file_for(sym, "recent") is not None else "minute")
    m = MD.load_minute(sym, kind)
    if days is not None:
        keep = pd.DatetimeIndex([pd.Timestamp(str(d)) for d in days])
        m = m[m.index.normalize().isin(keep)]
    if m.empty:
        return {"sym": sym, "sessions": 0, "score": 0.0, "issues": [{"check": "no_data", "severity": "critical"}]}
    issues = []
    dup = int(m.index.duplicated().sum())
    tod = m.index.hour * 60 + m.index.minute
    outside = int(((tod < 9 * 60 + 15) | (tod > 15 * 60 + 29)).sum())
    weekend = int((m.index.day_of_week >= 5).sum())
    o, h, l, c, v = (m[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
    bad = int(((h < l) | (h < np.maximum(o, c) - 1e-6) | (l > np.minimum(o, c) + 1e-6) | (c <= 0)).sum())
    sess = m.index.normalize()
    per = pd.Series(1, index=m.index).groupby(sess).count()
    half_days = per[per < 200].index          # special sessions (e.g. Muhurat) are short by design
    exp_bars = sum(MD.BARS_PER_SESSION for d in per.index if d not in half_days) + int(per.reindex(half_days).sum())
    uniq = m[~m.index.duplicated()]
    present = int(len(uniq[(uniq.index.hour * 60 + uniq.index.minute >= 555) & (uniq.index.hour * 60 + uniq.index.minute <= 929)]))
    missing = max(0, exp_bars - present)
    lr = np.diff(np.log(np.where(c > 0, c, np.nan)))
    same_day = sess[1:] == sess[:-1]
    lr = np.where(same_day, lr, np.nan)
    mad = np.nanmedian(np.abs(lr - np.nanmedian(lr))) * 1.4826 or 1e-4
    spikes = int(np.nansum((np.abs(lr) > max(10 * mad, 0.05))))
    vmed = np.nanmedian(v[v > 0]) if (v > 0).any() else 0
    vol_spikes = int((v > 50 * vmed).sum()) if vmed else 0
    zero_vol = int((v == 0).sum())
    if dup: issues.append({"check": "duplicate_timestamps", "severity": "critical", "count": dup})
    if bad: issues.append({"check": "ohlc_inconsistent", "severity": "critical", "count": bad})
    if outside: issues.append({"check": "outside_session", "severity": "warning", "count": outside})
    if weekend: issues.append({"check": "weekend_bars", "severity": "warning", "count": weekend})
    if missing: issues.append({"check": "missing_candles", "severity": "warning" if missing / max(exp_bars, 1) < 0.02 else "critical",
                               "count": missing, "expected": exp_bars,
                               "worst_sessions": {d.strftime("%Y-%m-%d"): int(MD.BARS_PER_SESSION - n) for d, n in per.nsmallest(5).items() if n < MD.BARS_PER_SESSION}})
    if spikes: issues.append({"check": "price_spike", "severity": "info", "count": spikes})
    if vol_spikes: issues.append({"check": "abnormal_volume", "severity": "info", "count": vol_spikes})
    if zero_vol: issues.append({"check": "zero_volume_bars", "severity": "info", "count": zero_vol})
    n = max(len(m), 1)
    comp = 100 * present / max(exp_bars, 1)
    cons = 100 * (1 - (dup + bad) / n)
    val = 100 * (1 - (outside + weekend + spikes * 0.2) / n)
    score = 0.4 * comp + 0.35 * cons + 0.25 * max(0, val)
    return {"sym": sym, "sessions": int(len(per)), "bars": int(len(m)), "expected": exp_bars, "missing": missing,
            "score": round(float(score), 2), "issues": issues, "first": m.index.min().isoformat(), "last": m.index.max().isoformat()}


def reconcile(sym: str, days: int = 10) -> dict:
    """Daily bar vs the same session rebuilt from 1-minute bars (close, high, low, volume)."""
    p = panel()
    kind = "recent" if MD._file_for(sym, "recent") is not None else "minute"
    m = MD.load_minute(sym, kind)
    m = m[~m.index.duplicated()]
    g = m.groupby(m.index.normalize()).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                           close=("close", "last"), volume=("volume", "sum"))
    g = g.iloc[-days:]
    rows = []
    for d, r in g.iterrows():
        if d not in p["close"].index or sym not in p["close"].columns:
            rows.append({"date": d.strftime("%Y-%m-%d"), "ok": False, "reason": "daily bar missing"}); continue
        dc, dh, dl, dv = (p[k].at[d, sym] for k in ("close", "high", "low", "volume"))
        cd = abs(r.close / dc - 1) if dc else np.nan
        vd = abs(r.volume / dv - 1) if dv else np.nan
        ok = bool(cd <= 0.005 and (vd <= 0.10 or np.isnan(vd)) and r.high <= dh * 1.005 and r.low >= dl * 0.995)
        rows.append({"date": d.strftime("%Y-%m-%d"), "ok": ok, "close_diff_pct": round(100 * cd, 3), "volume_diff_pct": round(100 * vd, 2)})
    agree = float(np.mean([r["ok"] for r in rows])) if rows else 0.0
    return {"sym": sym, "agreement": agree, "rows": rows}


# ------------------------------------------------------------------ full scan -> stored report
def run_scan(as_of=None, minute_symbols=None, sample: int = 12, by: str = "system") -> dict:
    t0 = time.time()
    feed = MD.health()
    if feed["status"] != "UP":
        rep = {"components": {k: 0.0 for k in WEIGHTS}, "issues": [{"check": "feed_unavailable", "severity": "critical", "detail": feed}],
               "symbol_scores": {}, "stats": {}}
        return _store("full", as_of, rep, t0, feed)
    rep = check_daily(as_of=as_of)
    p = panel()
    syms = list(minute_symbols or [])
    if not syms:
        liquid = p["value"].iloc[-20:].mean().sort_values(ascending=False).index
        syms = list(liquid[:: max(1, len(liquid) // sample)][:sample])        # deterministic spread across liquidity
    minute, recon = [], []
    for s in syms:
        try:
            minute.append(check_minute_symbol(s))
            recon.append(reconcile(s))
        except Exception as e:
            minute.append({"sym": s, "score": 0.0, "issues": [{"check": "read_error", "severity": "critical", "detail": str(e)[:200]}]})
    agree = float(np.mean([r["agreement"] for r in recon])) if recon else 0.0
    br = MD.breaker.snapshot()
    rel = 100 * agree * (1.0 if br["state"] == "CLOSED" else 0.5)
    rep["components"]["reliability"] = rel
    mscore = float(np.mean([m["score"] for m in minute])) if minute else 100.0
    rep["components"]["completeness"] = 0.6 * rep["components"]["completeness"] + 0.4 * min(100.0, mscore)
    for m in minute:
        rep["symbol_scores"][m["sym"]] = round(min(rep["symbol_scores"].get(m["sym"], 100.0), m["score"]), 2)
        for i in m["issues"]:
            if i["severity"] == "critical":
                rep["issues"].append(dict(i, sym=m["sym"], source="1-minute"))
    if agree < 0.9:
        rep["issues"].append({"check": "reconciliation_mismatch", "severity": "warning", "agreement": agree})
    rep["minute"] = minute
    rep["reconciliation"] = recon
    for k in ("daily", "minute", "recent"):
        try:
            fp = MD.fingerprint(k)
            db.x("INSERT OR IGNORE INTO data_versions(ts,source,fingerprint,files,bytes,newest_mtime,detail) VALUES(?,?,?,?,?,?,?)",
                 (core.now_iso(), k, fp["fingerprint"], fp["files"], fp["bytes"], fp["newest_mtime"], None))
            rep.setdefault("versions", {})[k] = fp["fingerprint"]
        except Exception as e:
            rep.setdefault("versions", {})[k] = f"unavailable: {e}"
    out = _store("full", as_of, rep, t0, feed)
    audit.log(by, "dq.scan", "dq_report", out["id"], {"score": out["score"], "status": out["status"]})
    return out


def _store(scope, as_of, rep, t0, feed):
    comps = rep["components"]
    for k in WEIGHTS:
        comps.setdefault(k, 0.0)
    score = round(sum(WEIGHTS[k] * comps[k] for k in WEIGHTS), 2)
    crit = [i for i in rep["issues"] if i.get("severity") == "critical"]
    thr = float(db.get_setting("dq_min_score"))
    status = "FAIL" if (score < thr or crit) else ("WARN" if any(i.get("severity") == "warning" for i in rep["issues"]) else "PASS")
    extra = {k: rep[k] for k in ("minute", "reconciliation", "stats", "versions") if k in rep}
    extra["feed"] = feed
    rid = db.x("INSERT INTO dq_reports(ts,scope,as_of,score,components,issues,symbol_scores,status,data_version,duration_ms) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (core.now_iso(), scope, None if as_of is None else str(as_of), score, core.dumps(comps), core.dumps(rep["issues"]),
                core.dumps(rep.get("symbol_scores", {})), status, core.dumps(extra), 1000 * (time.time() - t0)))
    return latest(rid=rid)


def latest(rid=None, with_symbols=False) -> dict:
    r = db.q1("SELECT * FROM dq_reports WHERE id=?", (rid,)) if rid else db.q1("SELECT * FROM dq_reports ORDER BY id DESC LIMIT 1")
    if not r:
        return None
    for k in ("components", "issues", "data_version"):
        r[k] = json.loads(r[k]) if r[k] else None
    ss = json.loads(r.pop("symbol_scores") or "{}")
    thr = float(db.get_setting("dq_min_score"))
    r["symbols_below_threshold"] = {k: v for k, v in ss.items() if v < thr}
    if with_symbols:
        r["symbol_scores"] = ss
    r["details"] = r.pop("data_version")
    return r


def history(limit=50):
    return db.q("SELECT id,ts,scope,as_of,score,status,duration_ms FROM dq_reports ORDER BY id DESC LIMIT ?", (limit,))


# ------------------------------------------------------------------ execution gate
def gate(symbols, trade_day, strategy: str = "") -> dict:
    """Decide whether orders on `symbols` for `trade_day` may be executed. Fail closed."""
    reasons = []
    feed = MD.health()
    if feed["status"] != "UP":
        reasons.append("market data feed unavailable")
    rep = latest(with_symbols=True)
    thr = float(db.get_setting("dq_min_score"))
    if rep is None:
        reasons.append("no data-quality report yet - run a scan")
    else:
        if any(i.get("severity") == "critical" and i.get("check") not in ("stale_data",) for i in rep["issues"]):
            reasons.append("latest data-quality report has critical issues")
        if rep["components"].get("consistency", 0) < thr:
            reasons.append("consistency below threshold")
        for s in symbols:
            sc = rep.get("symbol_scores", {}).get(s)
            if sc is not None and sc < thr:
                reasons.append(f"{s}: data quality {sc:.0f} < {thr:.0f}")
    # freshness is judged against the day being traded, using the panel as it stands now
    try:
        last = panel()["close"].index.max()
        fs, lag = freshness_score(min(last, pd.Timestamp(str(trade_day))), pd.Timestamp(str(trade_day)))
        if pd.Timestamp(str(trade_day)) > last + pd.offsets.BDay(1):
            reasons.append(f"no market data for {pd.Timestamp(str(trade_day)).date()} (latest bar {last.date()})")
        elif pd.Timestamp(str(trade_day)) <= last and pd.Timestamp(str(trade_day)) not in panel()["close"].index:
            reasons.append(f"{pd.Timestamp(str(trade_day)).date()} is not a trading session in the data (holiday / no data)")
        elif fs < thr:
            reasons.append(f"data stale by {lag} business days")
    except Exception as e:
        reasons.append(f"daily data unavailable: {e}")
    if reasons:
        ov = governance.active_override("dq_override", strategy or "global") or governance.active_override("dq_override", "global")
        if ov and "market data feed unavailable" not in reasons:
            return {"ok": True, "overridden": True, "override": ov, "reasons": reasons}
    return {"ok": not reasons, "overridden": False, "reasons": reasons, "report_id": rep["id"] if rep else None,
            "score": rep["score"] if rep else None, "feed": feed["status"]}


@governance.handler("dq_override")
def _dq_override(p, appr, by):
    return {"override_key": p["key"], "valid_until": p["valid_until"], "note": "execution allowed despite failed data-quality gate"}
