"""Trade-cycle orchestrator with a complete, hash-chained decision record (Module 9).

Market data -> features -> AI prediction -> strategy decision -> risk authorization -> execution decision ->
order submission -> execution result -> portfolio update. Each stage is written to decision_chain before the next
stage runs; a failure at any stage stops the cycle (fail closed) and is recorded. Cycles only run when an
authorised user starts them - no scheduler submits orders (auto_execution_enabled is off and needs approval).
"""
import hashlib, json, threading, time, uuid

import numpy as np
import pandas as pd

from .. import config as C
from . import ai_ops, audit, core, dataquality, db, execution, marketdata as MD, riskctl
from .security import AuthError, Principal

_cycle_lock = threading.Lock()
PUBLIC_SIDE = {"SELL": "ENTRY", "BUY": "EXIT"}


class Chain:
    def __init__(self, trace_id):
        self.trace_id, self.seq, self.prev = trace_id, 0, "0" * 64

    def __call__(self, stage, status, detail=None):
        self.seq += 1
        ts = core.now_iso()
        body = core.dumps({"trace": self.trace_id, "seq": self.seq, "stage": stage, "ts": ts, "status": status, "detail": detail or {}})
        h = hashlib.sha256((self.prev + body).encode()).hexdigest()
        db.x("INSERT INTO decision_chain(trace_id,seq,stage,ts,status,detail,prev_hash,hash) VALUES(?,?,?,?,?,?,?,?)",
             (self.trace_id, self.seq, stage, ts, status, core.dumps(detail or {}), self.prev, h))
        self.prev = h


def verify_chain(trace_id) -> dict:
    prev = "0" * 64
    rows = db.q("SELECT * FROM decision_chain WHERE trace_id=? ORDER BY seq", (trace_id,))
    for r in rows:
        body = core.dumps({"trace": trace_id, "seq": r["seq"], "stage": r["stage"], "ts": r["ts"], "status": r["status"],
                           "detail": json.loads(r["detail"] or "{}")})
        if r["prev_hash"] != prev or hashlib.sha256((prev + body).encode()).hexdigest() != r["hash"]:
            return {"ok": False, "broken_at_seq": r["seq"], "stages": len(rows)}
        prev = r["hash"]
    return {"ok": True, "stages": len(rows)}


def trace(trace_id, public=False) -> dict:
    c = db.q1("SELECT * FROM trade_cycles WHERE trace_id=?", (trace_id,))
    if not c:
        raise AuthError(404, "not_found", "No such trace")
    c["summary"] = json.loads(c["summary"] or "{}")
    rows = db.q("SELECT seq,stage,ts,status,detail,hash FROM decision_chain WHERE trace_id=? ORDER BY seq", (trace_id,))
    for r in rows:
        r["detail"] = json.loads(r["detail"] or "{}")
    orders = db.q("SELECT id,client_order_id,symbol,side,qty,filled_qty,avg_price,status,algo,reject_reason FROM orders WHERE trace_id=? ORDER BY id", (trace_id,))
    out = {"cycle": c, "stages": rows, "orders": orders, "verify": verify_chain(trace_id),
           "predictions": db.q("SELECT symbol,model,model_version,score,confidence,regime,signal,explanation FROM model_predictions WHERE trace_id=?", (trace_id,))}
    return _public(out) if public and c["strategy"] == "ai_intraday" else out


def _public(o):
    s = json.dumps(o, default=str)
    for k, v in PUBLIC_SIDE.items():
        s = s.replace(f'"side": "{k}"', f'"side": "{v}"').replace(f'"side":"{k}"', f'"side":"{v}"')
    return json.loads(s)


def cycles(limit=100):
    rows = db.q("SELECT * FROM trade_cycles ORDER BY ts DESC LIMIT ?", (limit,))
    for r in rows:
        r["summary"] = json.loads(r["summary"] or "{}")
    return rows


# ------------------------------------------------------------------ signal records (AI Intelligence)
def signals(le, day: int, public=True, top_hold: int = 4) -> list:
    """Signal records for one day: the selected trades plus the next-best names that were not traded (HOLD)."""
    o = le.run_day(day)
    m = (le.rows.date == day).to_numpy()
    R = le.rows[m].reset_index(drop=True)
    X = le.X[m]
    # model scores for the whole day (same models the live engine used)
    Xd = np.nan_to_num(np.clip(le.sc.transform(le.imp.transform(pd.DataFrame(X, columns=le.feats))), -6, 6)).astype(np.float32)
    import torch
    with torch.no_grad():
        R["MLP"] = le.mlp(torch.tensor(Xd)).numpy()
        Sq = np.nan_to_num(np.clip((le.SEQ[m] - le.seq_mu) / le.seq_sd, -6, 6)).astype(np.float32)
        R["LSTM"] = le.lstm(torch.tensor(Sq), torch.tensor(Xd[:, len(le.pf):])).numpy()
    R["LightGBM"] = le.lgb.predict(X.astype(np.float64))
    rk = R[list(C.HYBRID_WEIGHTS)].rank(pct=True)
    R["score"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())
    R["score_pct"] = R.score.rank(pct=True)
    ood = ai_ops.ood_scores(le, X)
    picks = set(o["picks"].sym)
    hold = R[~R.sym.isin(picks)].nlargest(top_hold, "score").sym.tolist()
    want = list(o["picks"].sym) + hold
    ex = ai_ops.explain(le, day, want)
    reg = riskctl.regime_flag(day)
    integ = ai_ops.integrity()
    out = []
    for s in want:
        i = R.index[R.sym == s][0]
        conf = ai_ops.confidence({k: rk.at[i, k] for k in C.HYBRID_WEIGHTS}, R.score_pct[i], ood[i])
        traded = s in picks
        sig = ("INTRADAY" if public else "SELL") if traded else "HOLD"
        px = float(R.open[i])
        qty = int(o["picks"].set_index("sym").qty.get(s, 0)) if traded else 0
        risk = riskctl.authorize({"symbol": s, "side": "SELL", "qty": max(qty, 1), "price": px, "strategy": "ai_intraday",
                                  "mode": "paper", "trade_date": day}, record=False) if traded else None
        out.append(core.clean({
            "symbol": s, "signal": sig, "selected": traded,
            "model": "Hybrid: LightGBM 50% + MLP 25% + LSTM 25%" + (" -> DQN exposure" if traded else ""),
            "model_versions": integ["versions"], "confidence": conf,
            "regime": {"stressed": bool(reg), "label": "Stressed (risk-off)" if reg else "Normal", "rl_exposure": o["exposure"]},
            "scores": {k: float(R.at[i, k]) for k in ("LightGBM", "MLP", "LSTM", "score")},
            "top_features": ex[s]["top"], "explanation": ai_ops.explanation_text(ex[s]),
            "risk": None if risk is None else {"decision": risk["decision"], "approved_qty": risk["approved_qty"],
                                                "reasons": risk["reasons"], "requested_qty": risk["requested_qty"]},
            "timestamp": core.now_iso(), "trade_date": int(day), "basis": "unseen 2026 day; models trained to Dec 2025"}))
    return out


# ------------------------------------------------------------------ trade cycle
def run_cycle(le, day: int, mode: str, by: Principal, public=True) -> dict:
    if mode not in ("paper", "shadow"):
        raise AuthError(400, "bad_mode", "mode must be 'paper' or 'shadow' (no live broker adapter)")
    need = "trade" if mode == "paper" else "research"
    if not by.can(need):
        raise AuthError(403, "forbidden", f"{mode} cycles need the '{need}' permission")
    if not _cycle_lock.acquire(blocking=False):
        raise AuthError(409, "busy", "Another trade cycle is running")
    tid = f"TC-{day}-{mode}-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()
    ch = Chain(tid)
    db.x("INSERT INTO trade_cycles(trace_id,ts,trade_date,mode,strategy,status,requested_by) VALUES(?,?,?,?,?,?,?)",
         (tid, core.now_iso(), day, mode, "ai_intraday", "RUNNING", by.username))
    audit.log(by.username, "cycle.start", "trade_cycle", tid, {"day": day, "mode": mode})
    try:
        return _run(le, day, mode, by, ch, tid, t0, public)
    except Exception as e:
        ch("cycle_error", "FAILED", {"error": str(e)[:300]})
        _close(tid, "FAILED", {"error": str(e)[:300]})
        audit.log(by.username, "cycle.failed", "trade_cycle", tid, {"error": str(e)[:300]})
        raise
    finally:
        _cycle_lock.release()


def _close(tid, status, summary):
    db.x("UPDATE trade_cycles SET status=?, summary=? WHERE trace_id=?", (status, core.dumps(summary), tid))


def _halt(ch, tid, stage, why, detail, by):
    ch(stage, "BLOCKED", dict(detail, reason=why))
    _close(tid, "HALTED", {"halted_at": stage, "reason": why})
    audit.log(by.username, "cycle.halted", "trade_cycle", tid, {"stage": stage, "reason": why})
    return {"trace_id": tid, "status": "HALTED", "halted_at": stage, "reason": why, "orders": []}


def _run(le, day, mode, by, ch, tid, t0, public):
    # 0. pre-trade controls that do not depend on the model
    ks = riskctl.kill_state()
    if ks["active"]:
        return _halt(ch, tid, "pre_trade_controls", "kill switch active", {"since": ks["activated_at"]}, by)
    # 1. market data
    feed = MD.health()
    g = dataquality.gate([], day, "ai_intraday")
    if feed["status"] != "UP" or not g["ok"]:
        return _halt(ch, tid, "market_data", "; ".join(g.get("reasons") or ["feed down"]), {"feed": feed["status"], "gate": g}, by)
    ch("market_data", "PASS", {"feed": feed["status"], "dq_score": g.get("score"), "dq_report": g.get("report_id"),
                               "overridden": g.get("overridden"), "source": "Fyers NSE 1-minute + daily (read-only)"})
    # 2. features
    m = (le.rows.date == day).to_numpy()
    if not m.any():
        return _halt(ch, tid, "feature_generation", f"no pre-open feature rows for {day}", {}, by)
    ood = ai_ops.ood_scores(le, le.X[m])
    ch("feature_generation", "PASS", {"rows": int(m.sum()), "features": len(le.feats), "ood_share": float((ood > 4).mean()),
                                      "store": "data_cache/live_features.npz"})
    # 3. AI prediction
    integ = ai_ops.integrity()
    if not integ["ok"]:
        return _halt(ch, tid, "ai_prediction", "model files differ from approved versions", integ, by)
    o = le.run_day(day)
    picks = o["picks"].copy()
    ex = ai_ops.explain(le, day, list(picks.sym))
    for r in picks.itertuples():
        db.x("INSERT INTO model_predictions(ts,trace_id,day,symbol,model,model_version,score,confidence,regime,signal,ood,top_features,explanation,risk) "
             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (core.now_iso(), tid, day, r.sym, "Hybrid", core.dumps(integ["versions"]), float(r.score), None,
              "stressed" if riskctl.regime_flag(day) else "normal", "SELL", None, core.dumps(ex[r.sym]["top"]),
              ai_ops.explanation_text(ex[r.sym]), None))
    ch("ai_prediction", "PASS", {"model_versions": integ["versions"], "universe": int(m.sum()), "picked": list(picks.sym),
                                 "timings_ms": o["timings_ms"]})
    # 4. strategy decision
    expo = o["exposure"]
    cap = riskctl.limits()["capital_rs"] * C.ALLOC_AI
    ch("strategy_decision", "PASS", {"exposure": expo, "sleeve_capital": cap, "orders": [
        {"symbol": r.sym, "qty": int(r.qty), "price": float(r.open)} for r in picks.itertuples()]})
    # 5-8 orders: entry at the open, exit 14:48 (the research stop rule is not simulated here)
    results = []
    for r in picks.itertuples():
        if int(r.qty) <= 0:
            continue
        base = dict(symbol=r.sym, trade_date=day, mode=mode, strategy="ai_intraday", algo="MARKET", product="intraday")
        ent = execution.submit(dict(base, client_order_id=f"{tid}-{r.sym}-E", side="SELL", qty=int(r.qty), start="09:15", end="09:30",
                                    arrival_price=float(r.open)), by, trace_id=tid, skip_gate=False, chain=ch)
        xo = None
        if ent.get("filled_qty"):
            xo = execution.submit(dict(base, client_order_id=f"{tid}-{r.sym}-X", side="BUY", qty=int(ent["filled_qty"]), start="14:48",
                                       end="15:15", reduce_only=True), by, trace_id=tid, skip_gate=True, chain=ch)
        results.append({"symbol": r.sym, "entry": ent["status"], "entry_qty": ent.get("filled_qty"), "exit": None if xo is None else xo["status"],
                        "entry_avg": ent.get("avg_price"), "exit_avg": None if xo is None else xo.get("avg_price")})
    # 9. portfolio update
    led = db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode=? AND trade_date=? AND ref IN (" + ",".join("?" * len(picks)) +
               ") GROUP BY kind", [mode, day] + list(picks.sym)) if len(picks) else []
    chg = db.q1("SELECT SUM(f.charges) c FROM fills f JOIN orders o ON o.id=f.order_id WHERE o.trace_id=?", (tid,))["c"] or 0.0
    realized = sum(x["a"] for x in led if x["kind"] == "realized_pnl")
    open_pos = db.q("SELECT symbol, qty FROM positions WHERE mode=? AND strategy='ai_intraday' AND qty<>0", (mode,))
    net = realized - chg
    from .strategy_lab import _trades
    _, P, _ = _trades()
    bt = P[P.dt == pd.Timestamp(str(day))]
    summary = {"orders": len(results), "filled_entries": sum(1 for x in results if x["entry_qty"]), "realized_pnl_rs": realized,
               "charges_rs": chg, "net_pnl_rs": net, "sleeve_return_pct": 100 * net / cap, "exposure": expo,
               "open_positions": open_pos, "picks_match_backtest": sorted(bt.sym) == sorted(picks.sym) if len(bt) else None,
               "backtest_return_pct": 100 * float((bt.net * bt.weight).sum()) if len(bt) else None,
               "duration_ms": 1000 * (time.perf_counter() - t0), "results": results}
    ch("portfolio_update", "PASS", {k: summary[k] for k in ("realized_pnl_rs", "charges_rs", "net_pnl_rs", "sleeve_return_pct", "open_positions")})
    _close(tid, "COMPLETED", summary)
    audit.log(by.username, "cycle.completed", "trade_cycle", tid, {"net_pnl_rs": net, "orders": len(results)})
    out = {"trace_id": tid, "status": "COMPLETED", "summary": summary}
    return _public(out) if public else out


# ------------------------------------------------------------------ per-symbol AI view (chart / watchlist "AI" button)
def _all_scores(le):
    """LightGBM / MLP / LSTM scores for every row of the live feature window (computed once per engine)."""
    if getattr(le, "_aq_scores", None) is not None:
        return le._aq_scores
    import torch
    R = le.rows[["date", "sym", "r_v2"]].copy().reset_index(drop=True)
    X = le.X
    Xd = np.nan_to_num(np.clip(le.sc.transform(le.imp.transform(pd.DataFrame(X, columns=le.feats))), -6, 6)).astype(np.float32)
    with torch.no_grad():
        R["MLP"] = le.mlp(torch.tensor(Xd)).numpy()
        Sq = np.nan_to_num(np.clip((le.SEQ - le.seq_mu) / le.seq_sd, -6, 6)).astype(np.float32)
        R["LSTM"] = le.lstm(torch.tensor(Sq), torch.tensor(Xd[:, len(le.pf):])).numpy()
    R["LightGBM"] = le.lgb.predict(X.astype(np.float64))
    rk = R.groupby("date")[list(C.HYBRID_WEIGHTS)].rank(pct=True)
    for k in C.HYBRID_WEIGHTS:
        R[f"{k}_pct"] = rk[k]
    R["score"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())
    R["score_pct"] = R.groupby("date").score.rank(pct=True)
    R["rank"] = R.groupby("date").score.rank(ascending=False, method="first").astype(int)
    R["n"] = R.groupby("date").sym.transform("size")
    le._aq_scores = R
    return R


def symbol_signal(le, sym: str, day: int = None, public: bool = True) -> dict:
    sym = sym.upper()
    days = [int(d) for d in le.days()]
    day = int(day or days[-1])
    if day not in days:
        raise AuthError(404, "day_not_available", "Day not in the live AI window")
    A = _all_scores(le)
    hist = A[A.sym == sym].sort_values("date")
    o = le.run_day(day)
    picks = set(o["picks"].sym)
    reg = riskctl.regime_flag(day)
    base = {"symbol": sym, "trade_date": day, "window": [days[0], days[-1]], "regime": {"stressed": bool(reg), "label": "Stressed (risk-off)" if reg else "Normal",
            "rl_exposure": o["exposure"]}, "model": "Hybrid: LightGBM 50% + MLP 25% + LSTM 25% -> DQN exposure",
            "model_versions": ai_ops.integrity()["versions"], "timestamp": core.now_iso(), "basis": "unseen 2026 session; models trained to Dec 2025"}
    row = A[(A.date == day) & (A.sym == sym)]
    if row.empty:
        last = hist.date.max() if len(hist) else None
        return core.clean({**base, "covered": False, "signal": "NO SIGNAL",
                           "reason": "This stock is outside the AI model's coverage for this session (the model only scores its pre-defined "
                                     "liquid universe each morning).", "last_covered_day": last,
                           "history": _hist_rows(hist, le, picks_by_day=None, public=public)})
    r = row.iloc[0]
    m = (le.rows.date == day).to_numpy()
    X = le.X[m]
    ood = ai_ops.ood_scores(le, X)[list(le.rows[m].sym).index(sym)]
    conf = ai_ops.confidence({k: r[f"{k}_pct"] for k in C.HYBRID_WEIGHTS}, r.score_pct, ood)
    ex = ai_ops.explain(le, day, [sym])[sym]
    selected = sym in picks
    signal = ("INTRADAY" if public else "SELL") if selected else ("WATCH" if r.score_pct >= 0.9 else "HOLD")
    risk = None
    if selected:
        q = int(o["picks"].set_index("sym").qty.get(sym, 1))
        rr = riskctl.authorize({"symbol": sym, "side": "SELL", "qty": max(q, 1), "price": float(le.rows[m].set_index("sym").open.get(sym)),
                                "strategy": "ai_intraday", "mode": "paper", "trade_date": day}, record=False)
        risk = {"decision": rr["decision"], "approved_qty": rr["approved_qty"], "requested_qty": rr["requested_qty"], "reasons": rr["reasons"]}
    pos = {} if public else {"rank": int(r["rank"]), "of": int(r["n"])}       # public mode does not reveal the universe size
    return core.clean({**base, "covered": True, "signal": signal, "selected": selected, **pos,
                       "score": float(r.score), "score_pct": float(r.score_pct),
                       "models": {k: {"score": float(r[k]), "percentile": float(r[f"{k}_pct"])} for k in C.HYBRID_WEIGHTS},
                       "confidence": conf, "top_features": ex["top"], "explanation": ai_ops.explanation_text(ex), "risk": risk,
                       "outcome_pct": None, "history": _hist_rows(hist, le, None, public)})


def _hist_rows(hist, le, picks_by_day, public):
    out = []
    from .strategy_lab import _trades
    _, P, _ = _trades()
    for r in hist.itertuples():
        d = pd.Timestamp(str(r.date))
        picked = bool(((P.dt == d) & (P.sym == r.sym)).any())
        row = {"date": int(r.date), "score_pct": float(r.score_pct), "selected": picked, "ai_trade_net_pct": float(100 * r.r_v2) if picked else None}
        if not public:
            row.update(rank=int(r.rank), of=int(r.n))
        out.append(row)
    return out
