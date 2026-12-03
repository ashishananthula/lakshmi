"""Module 4 - execution intelligence on a simulated (paper / shadow) broker.

Pre-trade: arrival price, Indian charges (entry + expected exit), half-spread (Corwin-Schultz estimate from 1-minute
bars), square-root market impact, liquidity, expected net profitability -> guardrails.
Algorithms: MARKET, TWAP, VWAP (historical 1-minute volume profile). Child orders fill against the real 1-minute bars
of the trade date, capped at a share of each bar's volume (partial fills are real outcomes of that cap).
Orders are idempotent on client_order_id. There is no live broker adapter in this build: mode='live' is rejected.
"""
import hashlib, json, time

import numpy as np
import pandas as pd

from . import audit, core, db, governance, marketdata as MD, riskctl
from .security import AuthError, Principal

VENUES = {"NSE": {"data": True}, "BSE": {"data": False}}
BROKER_CAPABILITIES = {"adapter": "SimulatedBroker (paper/shadow)", "cancel": True, "modify": False, "liquidate": False,
                       "live": False, "venues": ["NSE"],
                       "note": "Live order routing needs a broker API adapter and credentials; not configured."}


# ------------------------------------------------------------------ charges
def charges(side: str, qty: int, price: float, product: str = "intraday") -> dict:
    cm = db.get_setting("cost_model")
    v = abs(qty) * price
    brk = min(cm["brokerage_cap_rs"], v * cm["brokerage_pct"] / 100) if product == "intraday" else 0.0
    if product == "intraday":
        stt = v * cm["stt_intraday_sell_pct"] / 100 if side == "SELL" else 0.0
        stamp = v * cm["stamp_intraday_buy_pct"] / 100 if side == "BUY" else 0.0
    else:
        stt = v * cm["stt_delivery_pct"] / 100
        stamp = v * cm["stamp_delivery_buy_pct"] / 100 if side == "BUY" else 0.0
    exch = v * cm["exchange_pct"] / 100
    sebi = v * cm["sebi_per_crore"] / 1e7
    gst = (brk + exch + sebi) * cm["gst_pct"] / 100
    tot = brk + stt + stamp + exch + sebi + gst
    return {"brokerage": brk, "stt": stt, "exchange": exch, "sebi": sebi, "stamp": stamp, "gst": gst, "total": tot,
            "bps": 1e4 * tot / v if v else 0.0}


# ------------------------------------------------------------------ pre-trade estimate
def _arrival(sym, day, start="09:15"):
    bars = MD.minute_day(sym, day)
    if len(bars):
        b = bars[bars.index.strftime("%H:%M") >= start]
        if len(b):
            return float(b.open.iloc[0]), "first 1-minute bar open of the execution window"
    st = riskctl.stock_stats(sym, day)
    if st:
        return st["close"], "previous close (no intraday bars)"
    raise ValueError(f"no price for {sym} on {day}")


def estimate(order: dict) -> dict:
    sym, side, qty = order["symbol"], order["side"].upper(), int(order["qty"])
    day = order["trade_date"]
    product = order.get("product", "intraday")
    arr, src = (float(order["arrival_price"]), "given") if order.get("arrival_price") else _arrival(sym, day, order.get("start", "09:15"))
    st = riskctl.stock_stats(sym, day) or {}
    sp = MD.spread_estimate_bps(sym, before=day)
    sp = 5.0 if not np.isfinite(sp) else sp
    adv = st.get("adv_shares") or np.nan
    sig = st.get("vol_daily") or 0.02
    k = float(db.get_setting("impact_coef"))
    part = qty / adv if adv and np.isfinite(adv) else np.nan
    impact = 1e4 * k * sig * np.sqrt(part) if np.isfinite(part) else 25.0
    slip = sp / 2
    sgn = 1 if side == "BUY" else -1
    exp_px = arr * (1 + sgn * (slip + impact) / 1e4)
    entry = charges(side, qty, exp_px, product)
    exit_side = "SELL" if side == "BUY" else "BUY"
    exit_px = arr * (1 - sgn * (slip + impact) / 1e4)
    exitc = charges(exit_side, qty, exit_px, product)
    rt_bps = 2 * (slip + impact) + entry["bps"] + exitc["bps"]
    edge = order.get("expected_edge_bps")
    prof = (st.get("adv_value") or 0)
    window_vol = None
    try:
        prof_v = MD.volume_profile(sym, before=day)
        s0 = MD.BARS_PER_SESSION and (int(order.get("start", "09:15")[:2]) * 60 + int(order.get("start", "09:15")[3:]) - 555)
        e0 = int(order.get("end", "15:29")[:2]) * 60 + int(order.get("end", "15:29")[3:]) - 555
        window_vol = float(prof_v.iloc[max(0, s0):e0 + 1].sum() * adv) if np.isfinite(adv) else None
    except Exception:
        pass
    out = {"symbol": sym, "side": side, "qty": qty, "arrival_price": arr, "arrival_source": src, "expected_price": exp_px,
           "half_spread_bps": slip, "spread_source": "Corwin-Schultz estimate from 1-minute high/low", "impact_bps": impact,
           "adv_shares": adv, "adv_value_rs": prof, "participation_of_adv": part, "window_volume_est": window_vol,
           "entry_charges": entry, "exit_charges_est": exitc, "expected_exit_cost_bps": slip + impact + exitc["bps"],
           "roundtrip_cost_bps": rt_bps, "roundtrip_cost_rs": rt_bps / 1e4 * qty * arr, "order_value_rs": qty * arr,
           "expected_edge_bps": edge, "expected_net_bps": None if edge is None else edge - rt_bps,
           "expected_net_rs": None if edge is None else (edge - rt_bps) / 1e4 * qty * arr,
           "venue": route(sym)}
    return core.clean(out)


def route(sym) -> dict:
    """Smart order routing across venues with market data. Only NSE data is connected, so NSE is chosen."""
    avail = [v for v, c in VENUES.items() if c["data"]]
    return {"venue": avail[0] if avail else None, "considered": list(VENUES), "reason": "only venue with connected market data"
            if len(avail) == 1 else "lowest estimated cost"}


def guardrails(est: dict, order: dict) -> list:
    fails = []
    if est["roundtrip_cost_bps"] > float(db.get_setting("max_cost_bps")):
        fails.append(f"round-trip cost {est['roundtrip_cost_bps']:.1f} bps > max {db.get_setting('max_cost_bps')} bps")
    if est.get("expected_net_bps") is not None and est["expected_net_bps"] < 0:
        fails.append(f"expected edge {est['expected_edge_bps']:.1f} bps does not cover costs ({est['roundtrip_cost_bps']:.1f} bps)")
    if est.get("window_volume_est") and order["qty"] > float(db.get_setting("max_participation")) * est["window_volume_est"]:
        fails.append("order exceeds the participation cap of expected volume in the execution window")
    lp = order.get("limit_price")
    if lp and abs(lp / est["arrival_price"] - 1) > 0.20:
        fails.append("limit price outside a 20% band around the arrival price")
    return fails


# ------------------------------------------------------------------ schedules and simulated fills
def schedule(algo: str, qty: int, sym: str, day, start="09:15", end="15:29", slices: int = 10) -> list:
    idx = MD.expected_session_index(day)
    win = idx[(idx.strftime("%H:%M") >= start) & (idx.strftime("%H:%M") <= end)]
    if algo == "MARKET" or len(win) == 1:
        return [(win[0], qty)]
    n = max(1, min(slices, len(win)))
    pos = np.linspace(0, len(win) - 1, n).round().astype(int)
    times = win[pos]
    if algo == "TWAP":
        w = np.ones(n) / n
    elif algo == "VWAP":
        prof = MD.volume_profile(sym, before=day).to_numpy()
        mins = (times.hour * 60 + times.minute) - 555
        edges = np.r_[mins, (win[-1].hour * 60 + win[-1].minute - 555) + 1]
        w = np.array([prof[a:b].sum() for a, b in zip(edges[:-1], edges[1:])])
        w = w / w.sum() if w.sum() > 0 else np.ones(n) / n
    else:
        raise ValueError("algo must be MARKET, TWAP or VWAP")
    q = np.floor(w * qty).astype(int)
    q[-1] += qty - q.sum()
    return [(t, int(x)) for t, x in zip(times, q) if x > 0]


def simulate(order: dict, sched: list, est: dict) -> dict:
    """Each child order works the bars from its start until the next child starts (the last one until the window end),
    taking at most `max_participation` of every bar's volume. Unfilled quantity rolls into the next child."""
    bars = MD.minute_day(order["symbol"], order["trade_date"])
    if bars.empty:
        return {"fills": [], "filled": 0, "unfilled": int(order["qty"]), "reason": "no 1-minute bars for the trade date"}
    bars = bars[~bars.index.duplicated()]
    end = pd.Timestamp(str(pd.Timestamp(str(order["trade_date"])).date()) + " " + order.get("end", "15:29"))
    bars = bars[bars.index <= end]
    cap = float(db.get_setting("max_participation"))
    sgn = 1 if order["side"] == "BUY" else -1
    half = est["half_spread_bps"] / 1e4
    sig_min = max(1e-4, (riskctl.stock_stats(order["symbol"], order["trade_date"]) or {}).get("vol_daily", 0.02) / np.sqrt(375))
    k = float(db.get_setting("impact_coef"))
    lp = order.get("limit_price")
    trig = order.get("trigger_price")
    if trig:                                   # SL / SL-M: nothing works until a bar trades through the trigger
        hit = bars[(bars.high >= trig)] if sgn > 0 else bars[(bars.low <= trig)]
        if hit.empty:
            return {"fills": [], "filled": 0, "unfilled": int(order["qty"]), "reason": f"trigger {trig} not reached"}
        bars = bars[bars.index >= hit.index[0]]
        sched = [(max(t, hit.index[0]), q) for t, q in sched]
    if order.get("validity") == "IOC":         # immediate-or-cancel: only the first eligible bar
        bars = bars.iloc[:1]
    fills, carry = [], 0
    for n, (t, q) in enumerate(sched):
        want = q + carry
        t_next = sched[n + 1][0] if n + 1 < len(sched) else end + pd.Timedelta(minutes=1)
        win = bars[(bars.index >= t) & (bars.index < t_next)]
        for ts_, b in win.iterrows():
            if want <= 0:
                break
            x = min(want, int(cap * b.volume))
            if x <= 0:
                continue
            price = (b.high + b.low + b.close) / 3 * (1 + sgn * (half + k * sig_min * np.sqrt(x / max(b.volume, 1))))
            if lp and ((sgn > 0 and price > lp) or (sgn < 0 and price < lp)):
                continue
            fills.append({"bar_time": ts_.isoformat(), "qty": int(x), "price": float(price), "slice_no": n + 1})
            want -= x
        carry = want
    filled = sum(f["qty"] for f in fills)
    return {"fills": fills, "filled": filled, "unfilled": int(order["qty"]) - filled}


# ------------------------------------------------------------------ positions / ledger
def apply_fill(c, mode, strategy, sym, signed_qty, price, trade_date, ts):
    r = c.execute("SELECT qty, avg_price, realized_pnl FROM positions WHERE mode=? AND strategy=? AND symbol=?", (mode, strategy, sym)).fetchone()
    q0, a0, rp = (r["qty"], r["avg_price"], r["realized_pnl"]) if r else (0, 0.0, 0.0)
    realized = 0.0
    q1 = q0 + signed_qty
    if q0 == 0 or np.sign(q0) == np.sign(signed_qty):
        a1 = (abs(q0) * a0 + abs(signed_qty) * price) / abs(q1) if q1 else 0.0
    else:
        closed = min(abs(q0), abs(signed_qty))
        realized = closed * (price - a0) * np.sign(q0)
        a1 = a0 if np.sign(q1) == np.sign(q0) else (price if q1 else 0.0)
    c.execute("INSERT INTO positions(mode,strategy,symbol,qty,avg_price,realized_pnl,updated_at) VALUES(?,?,?,?,?,?,?) "
              "ON CONFLICT(mode,strategy,symbol) DO UPDATE SET qty=excluded.qty, avg_price=excluded.avg_price, "
              "realized_pnl=excluded.realized_pnl, updated_at=excluded.updated_at", (mode, strategy, sym, q1, a1, rp + realized, ts))
    if realized:
        c.execute("INSERT INTO ledger(ts,trade_date,mode,strategy,kind,amount,ref) VALUES(?,?,?,?,?,?,?)",
                  (ts, trade_date, mode, strategy, "realized_pnl", realized, sym))
    return realized


# ------------------------------------------------------------------ order entry
def _hash(o):
    keys = ("symbol", "side", "qty", "order_type", "algo", "limit_price", "trigger_price", "validity", "product", "mode",
            "strategy", "trade_date", "start", "end")
    return hashlib.sha256(core.dumps({k: o.get(k) for k in keys}).encode()).hexdigest()


def _event(c, oid, status, detail=None):
    c.execute("INSERT INTO order_events(order_id,ts,status,detail) VALUES(?,?,?,?)", (oid, core.now_iso(), status, core.dumps(detail or {})))


def get_order(oid=None, coid=None):
    r = db.q1("SELECT * FROM orders WHERE id=?", (oid,)) if oid else db.q1("SELECT * FROM orders WHERE client_order_id=?", (coid,))
    if not r:
        return None
    r["estimate"] = json.loads(r["estimate"]) if r["estimate"] else None
    r["fills"] = db.q("SELECT * FROM fills WHERE order_id=? ORDER BY id", (r["id"],))
    r["events"] = db.q("SELECT ts,status,detail FROM order_events WHERE order_id=? ORDER BY id", (r["id"],))
    return r


def submit(order: dict, by: Principal, trace_id: str = None, skip_gate: bool = False, chain=None) -> dict:
    """order: client_order_id, symbol, side, qty, trade_date, algo (MARKET/TWAP/VWAP), mode (paper/shadow/live), strategy,
    optional limit_price, start, end, expected_edge_bps, product, reduce_only."""
    t0 = time.perf_counter()
    o = dict(order)
    o["side"] = o["side"].upper(); o["algo"] = o.get("algo", "MARKET").upper(); o["mode"] = o.get("mode", "paper")
    ot = (o.get("order_type") or ("LIMIT" if o.get("limit_price") else "MARKET")).upper()
    o["order_type"] = ot
    o["validity"] = (o.get("validity") or "DAY").upper()
    if ot not in ("MARKET", "LIMIT", "SL", "SL-M") or o["validity"] not in ("DAY", "IOC"):
        raise AuthError(400, "bad_order", "order_type must be MARKET/LIMIT/SL/SL-M and validity DAY/IOC")
    if ot in ("LIMIT", "SL") and not o.get("limit_price"):
        raise AuthError(400, "bad_order", f"{ot} orders need a limit price")
    if ot in ("SL", "SL-M") and not o.get("trigger_price"):
        raise AuthError(400, "bad_order", f"{ot} orders need a trigger price")
    if ot in ("MARKET", "SL-M"):
        o["limit_price"] = None
    if ot in ("MARKET", "LIMIT"):
        o["trigger_price"] = None
    o.setdefault("strategy", "manual"); o["qty"] = int(o["qty"])
    if o["side"] not in ("BUY", "SELL") or o["qty"] <= 0:
        raise AuthError(400, "bad_order", "side must be BUY/SELL and qty positive")
    coid = o.get("client_order_id")
    if not coid or len(coid) > 64:
        raise AuthError(400, "idempotency_key_required", "client_order_id (idempotency key, max 64 chars) is required")
    h = _hash(o)
    ex = db.q1("SELECT id, request_hash FROM orders WHERE client_order_id=?", (coid,))
    if ex:
        if ex["request_hash"] != h:
            raise AuthError(409, "idempotency_conflict", "client_order_id already used for a different order")
        out = get_order(ex["id"]); out["duplicate"] = True
        audit.log(by.username, "order.duplicate_blocked", "order", ex["id"], {"client_order_id": coid})
        return out
    ts = core.now_iso()
    try:
        with db.tx() as c:
            oid = c.execute("INSERT INTO orders(client_order_id,request_hash,trace_id,ts,trade_date,symbol,side,qty,order_type,algo,limit_price,mode,"
                            "strategy,status,created_by,updated_at,trigger_price,validity,product) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (coid, h, trace_id, ts, o["trade_date"], o["symbol"], o["side"], o["qty"], o["order_type"], o["algo"], o.get("limit_price"),
                             o["mode"], o["strategy"], "NEW", by.username, ts, o.get("trigger_price"), o["validity"],
                             o.get("product", "intraday"))).lastrowid
            _event(c, oid, "NEW", {"by": by.username})
    except Exception as e:
        if "UNIQUE" in str(e):          # concurrent duplicate
            out = get_order(coid=coid); out["duplicate"] = True
            return out
        raise
    audit.log(by.username, "order.new", "order", oid, {k: o.get(k) for k in ("client_order_id", "symbol", "side", "qty", "algo", "mode", "strategy")})

    def finish(status, reason=None, extra=None):
        with db.tx() as c:
            c.execute("UPDATE orders SET status=?, reject_reason=?, updated_at=?, latency_ms=? WHERE id=?",
                      (status, reason, core.now_iso(), 1000 * (time.perf_counter() - t0), oid))
            _event(c, oid, status, dict(extra or {}, reason=reason))
        audit.log(by.username, f"order.{status.lower()}", "order", oid, {"reason": reason})
        r = get_order(oid)
        if extra:
            r.update(extra)
        return r

    if o["mode"] == "live":
        return finish("REJECTED", "live trading is not available: no broker adapter configured")
    if not skip_gate:
        from . import dataquality
        g = dataquality.gate([o["symbol"]], o["trade_date"], o["strategy"])
        if chain: chain("market_data", "PASS" if g["ok"] else "BLOCKED", g)
        if not g["ok"]:
            return finish("REJECTED", "data-quality gate: " + "; ".join(g["reasons"]), {"gate": g})
    try:
        arr, _ = (float(o["arrival_price"]), None) if o.get("arrival_price") else _arrival(o["symbol"], o["trade_date"], o.get("start", "09:15"))
    except Exception as e:
        return finish("REJECTED", f"no market price: {e}")
    risk = riskctl.authorize({**o, "price": arr, "client_order_id": coid}, trace_id, by.username)
    if chain: chain("risk_authorization", risk["decision"], {k: risk[k] for k in ("decision", "approved_qty", "requested_qty", "reasons")})
    if risk["decision"] == "REJECT":
        return finish("RISK_REJECTED", "; ".join(f"{c['rule']}: {c['detail']}" for c in risk["reasons"]), {"risk": risk})
    q = risk["approved_qty"]
    if risk["decision"] == "MODIFY":
        db.x("UPDATE orders SET qty=? WHERE id=?", (q, oid))
    o["qty"] = q
    est = estimate({**o, "arrival_price": arr})
    db.x("UPDATE orders SET arrival_price=?, expected_price=?, estimate=?, venue=? WHERE id=?",
         (est["arrival_price"], est["expected_price"], core.dumps(est), est["venue"]["venue"], oid))
    gr = guardrails(est, o)
    if chain: chain("execution_decision", "PASS" if not gr else "REJECT", {"estimate": {k: est[k] for k in (
        "arrival_price", "expected_price", "half_spread_bps", "impact_bps", "roundtrip_cost_bps", "expected_net_bps")}, "guardrails": gr})
    if gr:
        return finish("GUARDRAIL_REJECTED", "; ".join(gr), {"estimate": est, "risk": risk})
    hv = float(db.get_setting("high_value_order_rs"))
    if q * arr > hv and o["mode"] == "paper" and not governance.active_override("high_value_order", f"order:{coid}"):
        ap = governance.request("high_value_order", f"Release {o['side']} {q} {o['symbol']} (Rs {q*arr:,.0f})",
                                {"key": f"order:{coid}", "order_id": oid, "valid_until": core.now_iso()[:10] + "T23:59:59"}, by)
        return finish("PENDING_APPROVAL", f"order value above Rs {hv:,.0f} needs approval #{ap['id']}", {"approval": ap["id"], "risk": risk})
    return _execute(oid, o, est, by, risk, finish, chain)


def _execute(oid, o, est, by, risk, finish, chain=None):
    with db.tx() as c:
        c.execute("UPDATE orders SET status='SUBMITTED', updated_at=? WHERE id=?", (core.now_iso(), oid))
        _event(c, oid, "SUBMITTED", {"venue": est["venue"]["venue"], "adapter": BROKER_CAPABILITIES["adapter"]})
    if riskctl.kill_state()["active"]:
        return finish("CANCELLED", "kill switch activated before execution")
    sched = schedule(o["algo"], o["qty"], o["symbol"], o["trade_date"], o.get("start", "09:15"), o.get("end", "15:29"))
    sim = simulate(o, sched, est)
    ts = core.now_iso()
    sgn = 1 if o["side"] == "BUY" else -1
    prod = o.get("product", "intraday")
    with db.tx() as c:
        tot_ch = 0.0
        for f in sim["fills"]:
            ch = charges(o["side"], f["qty"], f["price"], prod)["total"]
            tot_ch += ch
            c.execute("INSERT INTO fills(order_id,ts,bar_time,qty,price,slice_no,venue,charges) VALUES(?,?,?,?,?,?,?,?)",
                      (oid, ts, f["bar_time"], f["qty"], f["price"], f["slice_no"], est["venue"]["venue"], ch))
            apply_fill(c, o["mode"], o["strategy"], o["symbol"], sgn * f["qty"], f["price"], o["trade_date"], ts)
        if tot_ch:
            c.execute("INSERT INTO ledger(ts,trade_date,mode,strategy,kind,amount,ref) VALUES(?,?,?,?,?,?,?)",
                      (ts, o["trade_date"], o["mode"], o["strategy"], "charges", -tot_ch, f"order {oid}"))
        filled = sim["filled"]
        avg = float(np.average([f["price"] for f in sim["fills"]], weights=[f["qty"] for f in sim["fills"]])) if filled else None
        c.execute("UPDATE orders SET filled_qty=?, avg_price=? WHERE id=?", (filled, avg, oid))
    if chain: chain("order_submission", "SUBMITTED", {"order_id": oid, "algo": o["algo"], "slices": len(sched), "venue": est["venue"]["venue"]})
    q = quality(get_order(oid))
    status = "FILLED" if sim["filled"] == o["qty"] else ("PARTIALLY_FILLED" if sim["filled"] else "CANCELLED")
    reason = None if status == "FILLED" else (f"{sim.get('unfilled', o['qty'])} shares unfilled at window end (participation cap)"
                                               if sim["filled"] else sim.get("reason", "no fill"))
    out = finish(status, reason, {"quality": q, "risk": risk})
    if chain: chain("execution_result", status, {"filled": sim["filled"], "avg_price": out["avg_price"], "quality": q})
    return out


@governance.handler("high_value_order")
def _release(p, appr, by):
    r = get_order(p["order_id"])
    if r["status"] != "PENDING_APPROVAL":
        raise RuntimeError(f"order is {r['status']}")
    o = {k: r[k] for k in ("symbol", "side", "qty", "algo", "mode", "strategy", "trade_date", "limit_price", "trigger_price",
                            "validity", "product", "order_type")}
    o.update({"client_order_id": r["client_order_id"]})
    est = r["estimate"]
    t0 = time.perf_counter()
    from .security import SYSTEM

    def finish(status, reason=None, extra=None):
        with db.tx() as c:
            c.execute("UPDATE orders SET status=?, reject_reason=?, updated_at=? WHERE id=?", (status, reason, core.now_iso(), r["id"]))
            _event(c, r["id"], status, {"reason": reason, "released_by": by.username})
        return get_order(r["id"])
    risk = riskctl.authorize({**o, "price": est["arrival_price"]}, r["trace_id"], by.username)
    if risk["decision"] == "REJECT":
        return {"status": finish("RISK_REJECTED", "risk re-check failed at release")["status"]}
    out = _execute(r["id"], o, est, by, risk, finish)
    return {"status": out["status"], "filled": out["filled_qty"]}


def cancel(oid: int, by: Principal):
    r = get_order(oid)
    if not r:
        raise AuthError(404, "not_found", "No such order")
    if r["status"] not in ("NEW", "SUBMITTED", "PENDING_APPROVAL", "PARTIALLY_FILLED"):
        raise AuthError(409, "not_cancellable", f"Order is {r['status']}")
    with db.tx() as c:
        c.execute("UPDATE orders SET status='CANCELLED', reject_reason=?, updated_at=? WHERE id=?", (f"cancelled by {by.username}", core.now_iso(), oid))
        _event(c, oid, "CANCELLED", {"by": by.username})
    audit.log(by.username, "order.cancel", "order", oid)
    return get_order(oid)


# ------------------------------------------------------------------ execution quality
def quality(r: dict) -> dict:
    if not r or not r.get("filled_qty"):
        return {"fill_rate": 0.0}
    sgn = 1 if r["side"] == "BUY" else -1
    arr = r["arrival_price"]
    short = sgn * (r["avg_price"] / arr - 1) * 1e4
    ch = sum(f["charges"] or 0 for f in r["fills"])
    ch_bps = 1e4 * ch / (r["filled_qty"] * r["avg_price"])
    fr = r["filled_qty"] / r["qty"]
    exp = r["expected_price"]
    vs_exp = sgn * (r["avg_price"] / exp - 1) * 1e4 if exp else None
    score = float(np.clip(100 - max(short, 0) - 0.5 * ch_bps - 50 * (1 - fr), 0, 100))
    return {"implementation_shortfall_bps": short, "vs_expected_bps": vs_exp, "charges_rs": ch, "charges_bps": ch_bps,
            "fill_rate": fr, "quality_score": score}


def analytics(mode=None, limit=500) -> dict:
    w, a = ("WHERE mode=?", [mode]) if mode else ("", [])
    rows = db.q(f"SELECT * FROM orders {w} ORDER BY id DESC LIMIT ?", a + [limit])
    fl = {}
    for f in db.q("SELECT order_id, SUM(charges) ch, COUNT(*) n FROM fills GROUP BY order_id"):
        fl[f["order_id"]] = f
    out_rows, sh, fr, ch, lat, qs = [], [], [], [], [], []
    for r in rows:
        q = {}
        if r["filled_qty"] and r["arrival_price"]:
            sgn = 1 if r["side"] == "BUY" else -1
            s = sgn * (r["avg_price"] / r["arrival_price"] - 1) * 1e4
            c = (fl.get(r["id"], {}).get("ch") or 0)
            cb = 1e4 * c / (r["filled_qty"] * r["avg_price"])
            f = r["filled_qty"] / r["qty"]
            q = {"shortfall_bps": s, "charges_rs": c, "charges_bps": cb, "fill_rate": f,
                 "vs_expected_bps": sgn * (r["avg_price"] / r["expected_price"] - 1) * 1e4 if r["expected_price"] else None,
                 "quality_score": float(np.clip(100 - max(s, 0) - 0.5 * cb - 50 * (1 - f), 0, 100))}
            sh.append(s); fr.append(f); ch.append(c); qs.append(q["quality_score"])
        if r["latency_ms"] is not None:
            lat.append(r["latency_ms"])
        out_rows.append({k: r[k] for k in ("id", "client_order_id", "ts", "trade_date", "symbol", "side", "qty", "filled_qty", "algo", "mode",
                                           "strategy", "status", "avg_price", "arrival_price", "expected_price", "reject_reason", "latency_ms")} | q)
    st = {}
    for r in rows:
        st[r["status"]] = st.get(r["status"], 0) + 1
    rej = sum(v for k, v in st.items() if "REJECT" in k)
    return core.clean({"orders": out_rows, "status_counts": st, "n": len(rows), "rejected": rej,
                       "avg_shortfall_bps": float(np.mean(sh)) if sh else None, "avg_fill_rate": float(np.mean(fr)) if fr else None,
                       "total_charges_rs": float(np.sum(ch)) if ch else 0.0, "avg_quality": float(np.mean(qs)) if qs else None,
                       "latency_ms_p50": float(np.percentile(lat, 50)) if lat else None,
                       "latency_ms_p95": float(np.percentile(lat, 95)) if lat else None,
                       "broker": BROKER_CAPABILITIES, "basis": "SIMULATED fills on historical NSE 1-minute bars (paper / shadow)"})
