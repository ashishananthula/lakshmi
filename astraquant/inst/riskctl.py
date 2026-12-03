"""Module 2 - independent portfolio risk controller.

The controller never sees model scores. It receives a proposed order (symbol, side, qty, price, strategy, mode) and
the current book, and returns APPROVE / MODIFY (smaller qty) / REJECT with the rule that fired. The pipeline and the
order API both call authorize(); nothing reaches the broker adapter without an APPROVE/MODIFY decision.
"""
import json
from functools import lru_cache

import numpy as np
import pandas as pd

from .. import config as C
from . import audit, core, db, governance, marketdata as MD
from .security import AuthError, Principal

DEFAULT_LIMITS = {
    "capital_rs": (float(C.CAPITAL), "Capital the limits are measured against (Rs)"),
    "max_order_value_pct": (0.10, "Largest single order as a share of capital"),
    "max_position_pct": (0.12, "Largest position in one stock as a share of capital"),
    "max_gross_exposure": (1.0, "Gross exposure / capital (1.0 = no leverage)"),
    "max_sector_pct": (0.40, "Gross exposure to one sector as a share of capital"),
    "max_adv_participation": (0.02, "Order quantity as a share of 20-day average daily volume"),
    "min_adv_value_rs": (5e7, "Minimum 20-day average traded value of a stock (Rs)"),
    "max_daily_loss_pct": (0.03, "Daily loss that trips the circuit breaker (share of capital)"),
    "max_drawdown_pct": (0.15, "Drawdown from peak that trips the circuit breaker"),
    "var99_limit_pct": (0.04, "1-day 99% historical VaR of the book after the order (share of capital)"),
    "bad_regime_scale": (0.5, "Order size multiplier when the regime model flags a stressed market"),
}


def ensure_limits():
    for k, (v, d) in DEFAULT_LIMITS.items():
        db.x("INSERT OR IGNORE INTO risk_limits(key,value,description,updated_at,updated_by) VALUES(?,?,?,?,?)",
             (k, v, d, core.now_iso(), "system"))


def limits() -> dict:
    return {r["key"]: r["value"] for r in db.q("SELECT key,value FROM risk_limits")}


def limits_table():
    return db.q("SELECT * FROM risk_limits ORDER BY key")


def request_limit_change(key, value, by: Principal, reason=""):
    if key not in DEFAULT_LIMITS:
        raise AuthError(400, "bad_limit", "Unknown risk limit")
    value = float(value)
    if value <= 0 or (key.endswith("_pct") and value > 1) or (key == "max_gross_exposure" and value > 1.0):
        raise AuthError(400, "bad_value", "Value out of range (no leverage above 1.0x; percentages are fractions)")
    return governance.request("risk_limit_change", f"Risk limit {key}: {limits().get(key)} -> {value}",
                              {"key": key, "value": value, "old": limits().get(key), "reason": reason}, by)


@governance.handler("risk_limit_change")
def _apply_limit(p, appr, by):
    db.x("UPDATE risk_limits SET value=?, updated_at=?, updated_by=? WHERE key=?",
         (p["value"], core.now_iso(), f"{appr['requested_by']} (approved by {by.username})", p["key"]))
    return {"applied": {p["key"]: p["value"]}}


# ------------------------------------------------------------------ kill switch
def kill_state() -> dict:
    return db.q1("SELECT * FROM kill_switch WHERE id=1")


def activate_kill_switch(reason: str, by: Principal) -> dict:
    if not by.can("kill_switch"):
        raise AuthError(403, "forbidden", "Kill switch needs the 'kill_switch' permission")
    if not reason or len(reason.strip()) < 3:
        raise AuthError(400, "reason_required", "Give a reason")
    ts = core.now_iso()
    with db.tx() as c:
        c.execute("UPDATE kill_switch SET active=1, reason=?, activated_by=?, activated_at=?, recovered_by=NULL, recovered_at=NULL, "
                  "recovery_approval_id=NULL WHERE id=1", (reason, by.username, ts))
        pend = c.execute("SELECT id FROM orders WHERE status IN ('NEW','SUBMITTED','PARTIALLY_FILLED') AND mode IN ('paper','shadow')").fetchall()
        for o in pend:
            c.execute("UPDATE orders SET status='CANCELLED', reject_reason='kill switch', updated_at=? WHERE id=?", (ts, o["id"]))
            c.execute("INSERT INTO order_events(order_id,ts,status,detail) VALUES(?,?,?,?)", (o["id"], ts, "CANCELLED", '{"by":"kill switch"}'))
        c.execute("UPDATE kill_switch SET cancelled_orders=? WHERE id=1", (len(pend),))
    db.put_setting("auto_execution_enabled", False, f"kill switch ({by.username})")
    openpos = db.q("SELECT mode,strategy,symbol,qty,avg_price FROM positions WHERE qty<>0")
    res = {"active": True, "reason": reason, "activated_by": by.username, "activated_at": ts, "cancelled_orders": len(pend),
           "automated_execution": "blocked", "liquidation_supported": False, "positions_liquidated": False,
           "open_positions": openpos,
           "note": "The paper/simulated broker adapter cannot liquidate positions; open positions (if any) must be closed manually."}
    audit.log(by.username, "risk.kill_switch.activate", "kill_switch", 1, res)
    return res


def request_recovery(by: Principal, reason: str):
    if not kill_state()["active"]:
        raise AuthError(409, "not_active", "Kill switch is not active")
    return governance.request("kill_switch_recovery", "Re-enable order submission after kill switch", {"reason": reason}, by)


@governance.handler("kill_switch_recovery")
def _recover(p, appr, by):
    db.x("UPDATE kill_switch SET active=0, recovered_by=?, recovered_at=?, recovery_approval_id=? WHERE id=1",
         (by.username, core.now_iso(), appr["id"]))
    return {"active": False, "note": "orders may be submitted again; automated execution stays disabled until re-enabled"}


# ------------------------------------------------------------------ market data helpers (daily panel)
def _panel():
    from . import dataquality
    return dataquality.panel()


@lru_cache(maxsize=1)
def _returns():
    p = _panel()
    return np.log(p["close"] / p["close"].shift(1))


def stock_stats(sym: str, asof=None) -> dict:
    p = _panel()
    c = p["close"]
    if sym not in c.columns:
        return {}
    idx = c.index if asof is None else c.index[c.index < pd.Timestamp(str(asof))]
    if len(idx) < 30:
        return {}
    d = idx[-1]
    v20 = p["volume"][sym].reindex(idx[-20:]).mean()
    val20 = p["value"][sym].reindex(idx[-20:]).mean()
    r = _returns()[sym].reindex(idx[-250:]).dropna()
    return {"asof": d.strftime("%Y-%m-%d"), "close": float(c.at[d, sym]), "adv_shares": float(v20), "adv_value": float(val20),
            "vol_daily": float(r.iloc[-20:].std()), "var99_1d": float(-np.percentile(r, 1)) if len(r) > 50 else np.nan,
            "sector": MD.sector_map().get(sym, "Unknown")}


def regime_flag(trade_date) -> int:
    try:
        d = pd.read_csv(C.INTEG / "daily.csv", index_col=0, parse_dates=True)["regime"]
        d = d[d.index <= pd.Timestamp(str(trade_date))]
        return int(d.iloc[-1] > 0.5) if len(d) else 0
    except Exception:
        return 0


# ------------------------------------------------------------------ book state
def book(mode: str, trade_date=None) -> dict:
    pos = db.q("SELECT strategy,symbol,qty,avg_price,realized_pnl FROM positions WHERE mode=? AND qty<>0", (mode,))
    L = limits()
    cap = L["capital_rs"]
    led = db.q("SELECT trade_date, SUM(amount) pnl FROM ledger WHERE mode=? AND kind IN ('realized_pnl','charges') GROUP BY trade_date ORDER BY trade_date", (mode,))
    eq = cap + np.cumsum([r["pnl"] for r in led]) if led else np.array([cap])
    peak = np.maximum.accumulate(np.r_[cap, eq])
    dd = float(1 - (np.r_[cap, eq][-1] / peak[-1]))
    today = 0.0
    if trade_date is not None:
        today = sum(r["pnl"] for r in led if r["trade_date"] == int(trade_date))
    gross = sum(abs(p["qty"]) * p["avg_price"] for p in pos)
    return {"positions": pos, "capital": cap, "equity": float(np.r_[cap, eq][-1]), "drawdown": dd, "today_pnl": float(today),
            "gross": gross}


def _portfolio_var99(positions: list, asof=None) -> float:
    """1-day 99% historical-simulation VaR (Rs) of a list of {symbol, qty(signed), price}."""
    if not positions:
        return 0.0
    R = _returns()
    if asof is not None:
        R = R[R.index < pd.Timestamp(str(asof))]
    R = R.iloc[-250:]
    pnl = np.zeros(len(R))
    for p in positions:
        if p["symbol"] in R.columns:
            pnl += p["qty"] * p["price"] * np.nan_to_num(np.expm1(R[p["symbol"]].to_numpy()))
    return float(-np.percentile(pnl, 1))


# ------------------------------------------------------------------ authorization
def authorize(order: dict, trace_id: str = None, actor: str = "system", record: bool = True) -> dict:
    """order: symbol, side (BUY/SELL), qty, price, strategy, mode, trade_date, reduce_only(bool), client_order_id."""
    L = limits()
    cap = L["capital_rs"]
    sym, qty, px = order["symbol"], int(order["qty"]), float(order["price"])
    side = order["side"].upper()
    mode = order.get("mode", "paper")
    reduce_only = bool(order.get("reduce_only"))
    checks, decision, approved = [], "APPROVE", qty

    def rule(name, ok, detail, action=None):
        checks.append({"rule": name, "result": "PASS" if ok else (action or "REJECT"), "detail": detail})

    ks = kill_state()
    if ks["active"] and not (reduce_only and order.get("manual")):
        rule("kill_switch", False, f"kill switch active since {ks['activated_at']}: {ks['reason']}")
        return _record(record, order, trace_id, "REJECT", 0, checks, {}, actor)
    rule("kill_switch", True, "inactive" if not ks["active"] else "risk-reducing manual order allowed")
    if qty <= 0 or px <= 0:
        rule("order_sanity", False, "quantity and price must be positive")
        return _record(record, order, trace_id, "REJECT", 0, checks, {}, actor)
    bk = book(mode, order.get("trade_date"))
    st = stock_stats(sym, order.get("trade_date"))
    metrics = {"book_equity": bk["equity"], "book_drawdown": bk["drawdown"], "today_pnl": bk["today_pnl"], "stock": st}
    if not reduce_only:
        dl = -bk["today_pnl"] / cap
        rule("daily_loss_breaker", dl < L["max_daily_loss_pct"], f"today's loss {100*dl:.2f}% vs limit {100*L['max_daily_loss_pct']:.1f}%")
        rule("drawdown_breaker", bk["drawdown"] < L["max_drawdown_pct"],
             f"drawdown {100*bk['drawdown']:.2f}% vs limit {100*L['max_drawdown_pct']:.1f}%")
        if not st:
            rule("market_data", False, "no daily history for this symbol")
        else:
            rule("liquidity_min_adv", st["adv_value"] >= L["min_adv_value_rs"],
                 f"20d avg traded value Rs {st['adv_value']/1e7:.1f} cr vs min Rs {L['min_adv_value_rs']/1e7:.1f} cr")
        if any(c["result"] == "REJECT" for c in checks):
            return _record(record, order, trace_id, "REJECT", 0, checks, metrics, actor)
        # sizing rules: each can only shrink the order
        caps = {}
        caps["max_order_value_pct"] = int(L["max_order_value_pct"] * cap // px)
        cur = sum(abs(p["qty"]) for p in bk["positions"] if p["symbol"] == sym)
        caps["max_position_pct"] = max(0, int(L["max_position_pct"] * cap // px) - cur)
        caps["max_gross_exposure"] = max(0, int((L["max_gross_exposure"] * cap - bk["gross"]) // px))
        if st:
            caps["max_adv_participation"] = int(L["max_adv_participation"] * st["adv_shares"])
            sec = st["sector"]
            sec_gross = sum(abs(p["qty"]) * p["avg_price"] for p in bk["positions"] if MD.sector_map().get(p["symbol"]) == sec)
            caps["max_sector_pct"] = max(0, int((L["max_sector_pct"] * cap - sec_gross) // px))
        reg = regime_flag(order.get("trade_date") or 99991231)
        metrics["regime_stressed"] = bool(reg)
        for k, c in caps.items():
            ok = qty <= c
            rule(k, ok, f"allows up to {c} shares", None if c == 0 else "MODIFY")
            approved = min(approved, c)
        if reg and approved > 0:
            approved = int(approved * L["bad_regime_scale"])
            rule("regime_scaling", False, f"stressed regime: size x{L['bad_regime_scale']}", "MODIFY")
        if approved > 0:
            sgn = -1 if side == "SELL" else 1
            pos = [{"symbol": p["symbol"], "qty": p["qty"], "price": p["avg_price"]} for p in bk["positions"]]
            pos.append({"symbol": sym, "qty": sgn * approved, "price": px})
            var = _portfolio_var99(pos, order.get("trade_date"))
            metrics["var99_after_rs"] = var
            if var > L["var99_limit_pct"] * cap:
                scale = max(0.0, (L["var99_limit_pct"] * cap) / var)
                approved = int(approved * scale)
                rule("var99_limit", False, f"book VaR99 Rs {var:,.0f} > limit Rs {L['var99_limit_pct']*cap:,.0f}", "MODIFY" if approved else "REJECT")
            else:
                rule("var99_limit", True, f"book VaR99 Rs {var:,.0f} within Rs {L['var99_limit_pct']*cap:,.0f}")
    else:
        rule("reduce_only", True, "risk-reducing order")
    if approved <= 0:
        decision = "REJECT"
        ov = governance.active_override("manual_risk_override", f"order:{order.get('client_order_id')}")
        if ov and not ks["active"]:
            decision, approved = "APPROVE", qty
            rule("manual_override", True, f"approved override #{ov['id']} by {ov['approved_by']}")
    elif approved < qty:
        decision = "MODIFY"
    return _record(record, order, trace_id, decision, approved, checks, metrics, actor)


def _record(record, order, trace_id, decision, approved, checks, metrics, actor):
    reasons = [c for c in checks if c["result"] != "PASS"]
    rid = db.x("INSERT INTO risk_decisions(ts,trace_id,symbol,side,strategy,mode,requested_qty,approved_qty,decision,reasons,metrics) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (core.now_iso(), trace_id, order["symbol"], order["side"], order.get("strategy"),
                                                 order.get("mode"), int(order["qty"]), int(approved), decision, core.dumps(checks), core.dumps(metrics)))
    if decision == "REJECT":
        audit.log(actor, "risk.reject", "order", order.get("client_order_id"), {"symbol": order["symbol"], "reasons": reasons})
    return {"id": rid, "decision": decision, "approved_qty": int(approved), "requested_qty": int(order["qty"]),
            "checks": checks, "reasons": reasons, "metrics": core.clean(metrics)}


def decisions(limit=200):
    rows = db.q("SELECT * FROM risk_decisions ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["reasons"] = [c for c in json.loads(r["reasons"] or "[]") if c["result"] != "PASS"]
        r.pop("metrics")
    return rows


# ------------------------------------------------------------------ portfolio analytics on the platform history
def _daily():
    return pd.read_parquet(C.OUT / "daily.parquet")


SLEEVES = {"Platform": "PLATFORM (combined)", "AI sleeve": "AI intraday: LightGBM+DL+RL", "Momentum": "Momentum + 200-day MA",
           "Benchmark": "Benchmark: NIFTY 500 EW buy & hold"}


def var_report(n_sims=10000, seed=7) -> dict:
    d = _daily()
    r = d[SLEEVES["Platform"]].to_numpy()
    rng = np.random.default_rng(seed)
    out = {"basis": "BACKTEST daily returns 2023-01-02 to 2026-10-29 (walk-forward, net of costs)", "n_days": len(r)}
    for a in (0.95, 0.99):
        q = np.percentile(r, 100 * (1 - a))
        mu, sd = r.mean(), r.std(ddof=1)
        from scipy.stats import norm, skew, kurtosis
        z = norm.ppf(1 - a)
        s, k = skew(r), kurtosis(r)
        zcf = z + (z * z - 1) * s / 6 + (z ** 3 - 3 * z) * k / 24 - (2 * z ** 3 - 5 * z) * s * s / 36
        out[f"hist_var_{int(a*100)}"] = -100 * q
        out[f"hist_cvar_{int(a*100)}"] = -100 * r[r <= q].mean()
        out[f"param_var_{int(a*100)}"] = -100 * (mu + z * sd)
        out[f"cornish_fisher_var_{int(a*100)}"] = -100 * (mu + zcf * sd)
    # Monte Carlo: stationary block bootstrap (block 5 days) for 1-day and 10-day horizons
    def paths(h):
        idx = rng.integers(0, len(r) - 5, size=(n_sims, (h + 4) // 5 + 1))
        blocks = np.stack([r[i:i + 5] for i in idx.ravel()]).reshape(n_sims, -1)[:, :h]
        return np.prod(1 + blocks, axis=1) - 1
    for h in (1, 10):
        x = paths(h)
        q = np.percentile(x, 1)
        out[f"mc_var99_{h}d"] = -100 * q
        out[f"mc_cvar99_{h}d"] = -100 * x[x <= q].mean()
        out[f"mc_hist_{h}d"] = np.histogram(100 * x, bins=60)
        out[f"mc_hist_{h}d"] = {"counts": out[f"mc_hist_{h}d"][0].tolist(), "edges": out[f"mc_hist_{h}d"][1].tolist()}
    out["n_sims"] = n_sims
    return core.clean(out)


def stress_report() -> dict:
    d = _daily()
    cols = {k: d[v] for k, v in SLEEVES.items()}
    df = pd.DataFrame(cols)
    hist = []
    for w in (1, 5, 20):
        roll = (1 + df).rolling(w).apply(np.prod, raw=True) - 1
        i = roll["Benchmark"].idxmin()
        hist.append({"scenario": f"Worst {w}-day market window in sample", "end": i.strftime("%Y-%m-%d"),
                     **{k: 100 * roll.at[i, k] for k in df.columns}})
    for k in ("Platform",):
        for w in (1, 5, 20):
            roll = (1 + df[k]).rolling(w).apply(np.prod, raw=True) - 1
            i = roll.idxmin()
            hist.append({"scenario": f"Worst {w}-day platform window", "end": i.strftime("%Y-%m-%d"), "Platform": 100 * roll[i],
                         "Benchmark": 100 * ((1 + df["Benchmark"]).rolling(w).apply(np.prod, raw=True) - 1)[i]})
    # hypothetical shocks through each sleeve's beta to the market (OLS on daily returns) + 99% residual tail
    hyp = []
    X = df["Benchmark"].to_numpy()
    betas = {}
    for k in ("Platform", "AI sleeve", "Momentum"):
        y = df[k].to_numpy()
        b = np.cov(y, X)[0, 1] / X.var(ddof=1)
        res = y - b * X
        betas[k] = {"beta": b, "resid_q01": float(np.percentile(res, 1))}
    for shock in (-0.05, -0.10, -0.20):
        row = {"scenario": f"Market gaps {int(shock*100)}% in one day (beta + 1% residual tail)"}
        for k, v in betas.items():
            row[k] = 100 * (v["beta"] * shock + v["resid_q01"])
        row["Benchmark"] = 100 * shock
        hyp.append(row)
    vs = df.std() * 2 * 2.33
    hyp.append({"scenario": "Volatility doubles (99% one-day loss at 2x vol)", **{k: -100 * vs[k] for k in df.columns}})
    try:
        s = pd.read_csv(C.INTEG / "stress.csv")
        for _, rr in s.iterrows():
            hyp.append({"scenario": f"Extra execution cost +{rr.extra_bps_per_side:g} bps/side (AI sleeve CAGR)", "AI sleeve": rr.cagr_pct, "metric": "CAGR %"})
    except Exception:
        pass
    out = {"basis": "BACKTEST history; hypothetical rows are model-based estimates", "historical": hist, "hypothetical": hyp,
           "betas": betas}
    db.x("INSERT INTO stress_results(ts,kind,scenario,result) VALUES(?,?,?,?)", (core.now_iso(), "full", "standard set", core.dumps(out)))
    return core.clean(out)


def holdings_now():
    """Latest momentum holdings + latest AI-sleeve picks from the platform blotter (BACKTEST/paper replay)."""
    h = pd.read_parquet(C.OUT / "mom_holdings.parquet")
    last = h.date.max()
    hh = h[h.date == last]
    eq = pd.read_parquet(C.OUT / "equity.parquet")
    mom_eq = float(eq.mom_equity.iloc[-1])
    return last, [(s, w * mom_eq) for s, w in zip(hh.sym, hh.w)]


def exposure_report() -> dict:
    last, hold = holdings_now()
    p = _panel()
    R = _returns()
    syms = [s for s, _ in hold if s in R.columns]
    corr = R[syms].iloc[-60:].corr().round(3)
    sm = MD.sector_map()
    sect = {}
    for s, v in hold:
        sect[sm.get(s, "Unknown")] = sect.get(sm.get(s, "Unknown"), 0) + v
    cap = limits()["capital_rs"]
    liq = []
    for s, v in hold:
        st = stock_stats(s)
        if st:
            liq.append({"sym": s, "value_rs": v, "adv_value_rs": st["adv_value"], "pct_of_adv": 100 * v / st["adv_value"],
                        "days_to_exit_10pct": v / (0.1 * st["adv_value"]), "sector": st["sector"], "var99_1d_pct": 100 * st["var99_1d"]})
    d = _daily()
    sl = pd.DataFrame({k: d[v] for k, v in SLEEVES.items()}).corr().round(3)
    plat = d[SLEEVES["Platform"]]
    eqc = (1 + plat).cumprod()
    dd = eqc / eqc.cummax() - 1
    pos = [{"symbol": s, "qty": v / p["close"][s].dropna().iloc[-1], "price": float(p["close"][s].dropna().iloc[-1])} for s, v in hold if s in p["close"]]
    var = _portfolio_var99(pos)
    L = limits()
    sec_max = max(sect.values()) / cap if sect else 0
    util = [
        {"limit": "max_sector_pct", "value": sec_max, "limit_value": L["max_sector_pct"]},
        {"limit": "max_drawdown_pct", "value": float(-dd.iloc[-1]), "limit_value": L["max_drawdown_pct"]},
        {"limit": "var99_limit_pct", "value": var / cap, "limit_value": L["var99_limit_pct"]},
        {"limit": "max_gross_exposure", "value": sum(v for _, v in hold) / cap, "limit_value": L["max_gross_exposure"]},
        {"limit": "max_position_pct", "value": max((v for _, v in hold), default=0) / cap, "limit_value": L["max_position_pct"]},
    ]
    for u in util:
        u["utilization_pct"] = 100 * u["value"] / u["limit_value"] if u["limit_value"] else None
    return core.clean({"asof": last.strftime("%Y-%m-%d"), "basis": "Momentum sleeve holdings at the end of the BACKTEST/paper replay",
                       "corr": {"symbols": list(corr.columns), "z": corr.to_numpy()}, "sleeve_corr": {"names": list(sl.columns), "z": sl.to_numpy()},
                       "sectors": {k: 100 * v / cap for k, v in sorted(sect.items(), key=lambda x: -x[1])},
                       "liquidity": sorted(liq, key=lambda x: -x["pct_of_adv"]), "utilization": util,
                       "drawdown_now_pct": float(-100 * dd.iloc[-1]), "max_drawdown_pct": float(-100 * dd.min()),
                       "book_var99_rs": var})
