"""Unit, API-integration, failure and regression tests for the institutional layer (pytest)."""
import json, sqlite3, time

import numpy as np
import pandas as pd
import pytest

from conftest import DAY, PW, login


# ================================================================== unit: security primitives
def test_password_hash_and_policy():
    from astraquant.inst import security as S
    h = S.hash_password("Abcdefgh!234")
    assert S.verify_password("Abcdefgh!234", h) and not S.verify_password("wrong", h)
    with pytest.raises(S.AuthError):
        S.check_policy("short")


def test_jwt_tamper_and_expiry():
    from astraquant.inst import security as S
    t = S.jwt_encode({"sub": 1, "exp": time.time() + 60, "typ": "access"})
    h, p, s = t.split(".")
    bad = S._b64(json.dumps({"sub": 2, "exp": time.time() + 60, "typ": "access"}).encode())
    with pytest.raises(S.AuthError):
        S.jwt_decode(f"{h}.{bad}.{s}")
    with pytest.raises(S.AuthError):
        S.jwt_decode(S.jwt_encode({"sub": 1, "exp": time.time() - 1}))


def test_totp_rfc6238_vector():
    from astraquant.inst import security as S
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert S.totp(secret, 59, digits=8)[-6:] == "287082"          # RFC 6238 SHA-1 test vector (94287082)


# ================================================================== migrations + audit chain
def test_migrations_idempotent_and_guarded(client):
    from astraquant.inst import db
    assert db.migrate() == [] and db.schema_version() == 5
    with db.tx() as c:
        c.execute("UPDATE schema_migrations SET checksum='x' WHERE version=1")
    with pytest.raises(RuntimeError):
        db.migrate()
    import hashlib
    ck = hashlib.sha256((db.MIGRATIONS / "0001_security_audit_governance.sql").read_text(encoding="utf-8").encode()).hexdigest()
    with db.tx() as c:
        c.execute("UPDATE schema_migrations SET checksum=? WHERE version=1", (ck,))
    assert db.migrate() == []


def test_fresh_database_migrates(tmp_path, monkeypatch):
    from astraquant.inst import db
    monkeypatch.setenv("ASTRA_DATA_DIR", str(tmp_path))
    applied = db.migrate()
    assert len(applied) == 5 and db.schema_version() == 5
    names = {r["name"] for r in db.q("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "audit_events", "orders", "decision_chain", "dq_reports", "model_versions"} <= names


def test_audit_append_only_and_tamper_detection(client, monkeypatch):
    from astraquant.inst import audit, db
    audit.log("tester", "test.event", "x", 1, {"a": 1, "password": "secret"})
    assert audit.verify()["ok"]
    last = db.q1("SELECT * FROM audit_events ORDER BY id DESC LIMIT 1")
    assert "secret" not in last["detail"]                       # sensitive fields are redacted
    with pytest.raises(sqlite3.Error):
        with db.tx() as c:
            c.execute("UPDATE audit_events SET actor='mallory' WHERE id=?", (last["id"],))
    rows = db.q("SELECT * FROM audit_events ORDER BY id")
    rows[-1] = dict(rows[-1], detail='{"a":2}')                  # simulate an out-of-band edit
    monkeypatch.setattr(audit.db, "q", lambda *a, **k: rows)
    v = audit.verify()
    assert not v["ok"] and v["broken_at"] == last["id"]


# ================================================================== API: authentication & sessions
def test_existing_endpoints_require_auth(client):
    for u in ("/api/overview", "/api/models", "/api/risk", "/api/meta"):
        assert client.get(u).status_code == 401
    assert client.get("/api/health/live").status_code == 200


def test_login_refresh_rotation_and_reuse_detection(client, admin_pw):
    from astraquant.inst import security
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": "admin", "password": admin_pw})
    assert r.status_code == 200 and "refresh_token" not in r.json()
    old = client.cookies.get("aq_refresh")
    r2 = client.post("/api/auth/refresh")
    assert r2.status_code == 200 and client.cookies.get("aq_refresh") != old
    r3 = client.post("/api/auth/refresh", cookies={"aq_refresh": old})       # replay of a rotated token
    assert r3.status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + r2.json()["access_token"]}).status_code == 401
    client.cookies.clear()


def test_lockout_after_repeated_failures(client, H):
    from astraquant.inst import db, security
    for _ in range(5):
        security.limiter.reset()
        client.post("/api/auth/login", json={"username": "u_analyst", "password": "wrong"})
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": "u_analyst", "password": PW})
    assert r.status_code == 423
    assert db.q1("SELECT COUNT(*) n FROM security_events WHERE kind='account_locked' AND username='u_analyst'")["n"] >= 1
    uid = db.q1("SELECT id FROM users WHERE username='u_analyst'")["id"]
    assert client.patch(f"/api/security/users/{uid}", json={"unlock": True}, headers=H["super_admin"]).status_code == 200
    H["analyst"] = login(client, "u_analyst", PW)


def test_login_rate_limit(client):
    from astraquant.inst import security
    security.limiter.reset()
    codes = [client.post("/api/auth/login", json={"username": "nobody", "password": "x"}).status_code for _ in range(12)]
    security.limiter.reset()
    assert 429 in codes


def test_mfa_enrolment_and_login(client, H):
    from astraquant.inst import security, secrets_mgr
    hdr = login(client, "u_viewer", PW)
    s = client.post("/api/auth/mfa/begin", headers=hdr).json()["secret"]
    assert client.post("/api/auth/mfa/confirm", json={"code": security.totp(s)}, headers=hdr).status_code == 200
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": "u_viewer", "password": PW})
    assert r.status_code == 401 and r.json()["error"] == "mfa_required"
    security._used_otp.clear()
    r = client.post("/api/auth/login", json={"username": "u_viewer", "password": PW, "otp": security.totp(s)})
    assert r.status_code == 200
    H["viewer"] = {"Authorization": "Bearer " + r.json()["access_token"]}


# ================================================================== scenario 3: unauthorised access is denied and recorded
def test_unauthorised_portfolio_controls_denied(client, H):
    from astraquant.inst import db
    before = db.q1("SELECT COUNT(*) n FROM security_events WHERE kind='forbidden'")["n"]
    assert client.post("/api/riskctl/kill", json={"reason": "test"}, headers=H["viewer"]).status_code == 403
    assert client.post("/api/riskctl/limits", json={"key": "max_order_value_pct", "value": 0.5}, headers=H["analyst"]).status_code == 403
    o = {"client_order_id": "deny-1", "symbol": "SAIL", "side": "BUY", "qty": 10, "trade_date": DAY}
    assert client.post("/api/exec/orders", json=o, headers=H["viewer"]).status_code == 403
    assert client.post("/api/security/users", json={"username": "x1", "password": PW, "role": "viewer"}, headers=H["portfolio_manager"]).status_code == 403
    after = db.q1("SELECT COUNT(*) n FROM security_events WHERE kind='forbidden'")["n"]
    assert after >= before + 4


def test_role_matrix(client, H):
    assert client.get("/api/audit/events", headers=H["analyst"]).status_code == 200
    assert client.get("/api/audit/events", headers=H["trader"]).status_code == 403
    assert client.get("/api/security/credentials", headers=H["portfolio_manager"]).status_code == 403
    assert client.get("/api/overview", headers=H["viewer"]).status_code == 200


# ================================================================== scenario 4: credentials never exposed
def test_credentials_never_exposed(client, H):
    from astraquant.inst import db
    secret = "SUPERSECRET-API-KEY-123456"
    r = client.post("/api/security/credentials", json={"provider": "kotak", "name": "api_key", "secret": secret}, headers=H["super_admin"])
    assert r.status_code == 200 and secret not in r.text and r.json()["masked"].endswith("3456")
    for u in ("/api/security/credentials", "/api/security/overview", "/api/audit/events?limit=1000", "/api/governance/settings"):
        assert secret not in client.get(u, headers=H["super_admin"]).text
    raw = db.q1("SELECT secret_enc FROM credentials WHERE provider='kotak'")["secret_enc"]
    assert secret not in raw
    db_bytes = open(db.path(), "rb").read()
    assert secret.encode() not in db_bytes


# ================================================================== data quality
def test_dq_scan_and_gate(client, H, dq_ready):
    assert 0 <= dq_ready["score"] <= 100 and set(dq_ready["components"]) >= {"completeness", "consistency", "validity", "freshness", "reliability"}
    g = client.get(f"/api/dq/gate?day={DAY}&symbols=SAIL", headers=H["viewer"]).json()
    assert g["ok"], g
    g2 = client.get("/api/dq/gate?day=20261020&symbols=SAIL", headers=H["viewer"]).json()   # not a trading session
    assert not g2["ok"]


def test_dq_detects_corrupted_panel():
    from astraquant.inst import dataquality as Q
    p = {k: v.copy() for k, v in Q.panel().items()}
    d = p["close"].index[-5]
    p["high"].loc[d, "SAIL"] = p["low"].loc[d, "SAIL"] * 0.5            # high < low
    p["close"].loc[d, "TCS"] = -1.0                                        # non-positive price
    rep = Q.check_daily(p)
    checks = {i["check"] for i in rep["issues"]}
    assert {"ohlc_inconsistent", "non_positive_price"} <= checks
    assert rep["symbol_scores"]["SAIL"] < 100


def test_dq_minute_duplicates_and_gaps(monkeypatch):
    from astraquant.inst import dataquality as Q, marketdata as MD
    m = MD.load_minute("SAIL", "recent")
    bad = pd.concat([m.iloc[:100], m.iloc[50:60], m.iloc[120:]])           # 10 duplicates, 20 missing candles
    monkeypatch.setattr(MD, "load_minute", lambda s, k="minute": bad)
    r = Q.check_minute_symbol("SAIL", kind="recent")
    c = {i["check"]: i for i in r["issues"]}
    assert c["duplicate_timestamps"]["count"] == 10 and c["missing_candles"]["count"] >= 20


# ================================================================== scenario 1: AI trade above the risk limit is rejected
def test_risk_rejects_and_resizes(client, H, dq_ready):
    from astraquant.inst import riskctl
    big = riskctl.authorize({"symbol": "SAIL", "side": "SELL", "qty": 10_000_000, "price": 170, "strategy": "ai_intraday", "mode": "paper", "trade_date": DAY}, record=False)
    assert big["decision"] == "MODIFY" and big["approved_qty"] < 10_000_000
    huge_px = riskctl.authorize({"symbol": "SAIL", "side": "SELL", "qty": 5, "price": 1e9, "strategy": "ai_intraday", "mode": "paper", "trade_date": DAY}, record=False)
    assert huge_px["decision"] == "REJECT"
    r = client.post("/api/exec/orders", json={"client_order_id": "risk-rej-1", "symbol": "SAIL", "side": "SELL", "qty": 3, "trade_date": DAY,
                                              "strategy": "ai_intraday", "limit_price": None}, headers=H["trader"])
    assert r.status_code == 200


def test_drawdown_circuit_breaker(client):
    from astraquant.inst import db, riskctl
    db.x("INSERT INTO ledger(ts,trade_date,mode,strategy,kind,amount,ref) VALUES(?,?,?,?,?,?,?)",
         ("2026-01-01", 20200101, "breaker_test", "x", "realized_pnl", -200000.0, "test"))
    a = riskctl.authorize({"symbol": "SAIL", "side": "BUY", "qty": 10, "price": 170, "strategy": "x", "mode": "breaker_test", "trade_date": DAY}, record=False)
    assert a["decision"] == "REJECT" and any(c["rule"] == "drawdown_breaker" for c in a["reasons"])


# ================================================================== execution: estimates, guardrails, idempotency (scenario 9)
def test_charges_breakdown():
    from astraquant.inst import execution
    c = execution.charges("SELL", 100, 1000.0, "intraday")
    assert c["brokerage"] == pytest.approx(20.0) and c["stt"] == pytest.approx(25.0) and c["stamp"] == 0
    assert c["gst"] == pytest.approx(0.18 * (c["brokerage"] + c["exchange"] + c["sebi"]))


def test_estimate_and_guardrail(client, H, dq_ready):
    o = {"client_order_id": "est-1", "symbol": "SAIL", "side": "BUY", "qty": 200, "trade_date": DAY, "algo": "VWAP", "expected_edge_bps": 1}
    e = client.post("/api/exec/estimate", json=o, headers=H["trader"]).json()
    assert e["estimate"]["roundtrip_cost_bps"] > 1 and e["guardrails"]
    r = client.post("/api/exec/orders", json=dict(o, client_order_id="guard-1"), headers=H["trader"]).json()
    assert r["status"] == "GUARDRAIL_REJECTED"


def test_vwap_order_fills_and_idempotency(client, H, dq_ready):
    from astraquant.inst import db
    o = {"client_order_id": "idem-1", "symbol": "SAIL", "side": "BUY", "qty": 250, "trade_date": DAY, "algo": "VWAP"}
    r1 = client.post("/api/exec/orders", json=o, headers=H["trader"]).json()
    assert r1["status"] in ("FILLED", "PARTIALLY_FILLED") and len(r1["fills"]) > 1
    r2 = client.post("/api/exec/orders", json=o, headers=H["trader"]).json()
    assert r2["duplicate"] and r2["id"] == r1["id"]
    assert db.q1("SELECT COUNT(*) n FROM orders WHERE client_order_id='idem-1'")["n"] == 1
    assert db.q1("SELECT COUNT(*) n FROM fills WHERE order_id=?", (r1["id"],))["n"] == len(r1["fills"])
    r3 = client.post("/api/exec/orders", json=dict(o, qty=999), headers=H["trader"])
    assert r3.status_code == 409


def test_live_mode_is_refused(client, H, dq_ready):
    r = client.post("/api/exec/orders", json={"client_order_id": "live-1", "symbol": "SAIL", "side": "BUY", "qty": 1, "trade_date": DAY, "mode": "live"},
                    headers=H["trader"]).json()
    assert r["status"] == "REJECTED" and "broker" in r["reject_reason"]


# ================================================================== full decision chain + scenario 6 (shadow)
def test_paper_cycle_decision_chain(client, H, dq_ready):
    r = client.post("/api/exec/cycle", json={"day": DAY, "mode": "paper"}, headers=H["trader"]).json()
    assert r["status"] == "COMPLETED", r
    t = client.get(f"/api/audit/trace/{r['trace_id']}", headers=H["analyst"]).json()
    stages = [s["stage"] for s in t["stages"]]
    for st in ("market_data", "feature_generation", "ai_prediction", "strategy_decision", "risk_authorization",
               "execution_decision", "order_submission", "execution_result", "portfolio_update"):
        assert st in stages
    assert t["verify"]["ok"] and len(t["orders"]) >= 2 and len(t["predictions"]) >= 1
    assert all(o["side"] in ("ENTRY", "EXIT") for o in t["orders"])          # public mode hides direction
    assert r["summary"]["picks_match_backtest"] is True


def test_shadow_cycle_does_not_touch_paper_capital(client, H, dq_ready):
    from astraquant.inst import db
    before = db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode='paper' GROUP BY kind")
    r = client.post("/api/lab/shadow", json={"day": 20261022}, headers=H["quant_researcher"]).json()
    assert r["status"] == "COMPLETED"
    assert db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode='paper' GROUP BY kind") == before
    assert db.q1("SELECT COUNT(*) n FROM orders WHERE mode='shadow' AND trace_id=?", (r["trace_id"],))["n"] >= 2
    lb = client.get("/api/lab/leaderboard", headers=H["viewer"]).json()
    assert any(x["key"] == "ai_intraday" and x["shadow_orders"] >= 2 for x in lb)


# ================================================================== scenario 2: feed unavailable -> execution suspended
def test_feed_outage_halts_cycle(client, H, dq_ready, tmp_path):
    from astraquant.inst import db, marketdata
    marketdata.set_source("minute", tmp_path / "missing")
    try:
        r = client.post("/api/exec/cycle", json={"day": 20261023, "mode": "paper"}, headers=H["trader"]).json()
        assert r["status"] == "HALTED" and r["halted_at"] == "market_data"
        assert db.q1("SELECT COUNT(*) n FROM orders WHERE trace_id=?", (r["trace_id"],))["n"] == 0
        assert client.get("/api/health/ready").json()["trading"] == "blocked"
    finally:
        marketdata.clear_source_overrides()


# ================================================================== scenario 5: deteriorating predictions -> drift alert
def test_drift_alert_generated(monkeypatch):
    from astraquant.inst import ai_ops, db
    idx = pd.bdate_range("2023-01-02", "2026-10-29")
    ic = pd.Series(np.r_[np.full(len(idx) - 60, 0.08), np.full(60, -0.05)] + np.random.default_rng(0).normal(0, 0.02, len(idx)), index=idx)
    monkeypatch.setattr(ai_ops, "daily_ic", lambda m: ic)
    out = ai_ops.concept_drift()
    assert all(o["status"] == "ALERT" for o in out)
    assert db.q1("SELECT COUNT(*) n FROM drift_events WHERE kind='concept_drift'")["n"] >= 1


def test_model_integrity_and_promotion_flow(client, H):
    v = client.get("/api/ai/overview", headers=H["viewer"]).json()
    assert v["integrity"]["ok"]
    r = client.post("/api/ai/models/1/promote", json={"note": "x"}, headers=H["quant_researcher"])
    assert r.status_code == 409                                              # already active


def test_explanations_are_real_treeshap(client):
    from astraquant.inst import ai_ops
    from server.app import fast_engine
    _, le = fast_engine()
    day = le.days()[3]
    e = ai_ops.explain(le, day)
    m = (le.rows.date == day).to_numpy()
    pred = le.lgb.predict(le.X[m].astype(np.float64))
    raw = np.array([e[s]["raw_score"] for s in le.rows[m].sym])
    assert np.allclose(raw, pred, atol=1e-9)                                 # contributions add up to the prediction


# ================================================================== scenario 7: kill switch blocks submissions
def test_kill_switch_blocks_and_needs_approval(client, H, dq_ready):
    from astraquant.inst import db
    r = client.post("/api/riskctl/kill", json={"reason": "test drill"}, headers=H["trader"]).json()
    assert r["active"] and r["liquidation_supported"] is False and r["positions_liquidated"] is False
    o = client.post("/api/exec/orders", json={"client_order_id": "ks-1", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY},
                    headers=H["trader"]).json()
    assert o["status"] == "RISK_REJECTED" and "kill switch" in o["reject_reason"]
    c = client.post("/api/exec/cycle", json={"day": 20261023, "mode": "paper"}, headers=H["trader"]).json()
    assert c["status"] == "HALTED"
    ap = client.post("/api/riskctl/kill/recover", json={"reason": "drill over"}, headers=H["trader"]).json()
    assert client.post(f"/api/governance/approvals/{ap['id']}/decide", json={"approve": True}, headers=H["trader"]).status_code == 403
    d = client.post(f"/api/governance/approvals/{ap['id']}/decide", json={"approve": True}, headers=H["portfolio_manager"]).json()
    assert d["status"] == "EXECUTED" and not db.q1("SELECT active FROM kill_switch")["active"]


# ================================================================== scenario 8: database unavailable -> safe degradation
def test_database_unavailable_fails_closed(client, H):
    from astraquant.inst import db
    db.set_forced_down(True)
    try:
        o = client.post("/api/exec/orders", json={"client_order_id": "db-1", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY}, headers=H["trader"])
        assert o.status_code == 503
        assert client.get("/api/health/ready").status_code == 503
        assert client.get("/api/health/live").status_code == 200
    finally:
        db.set_forced_down(False)
    assert client.get("/api/overview", headers=H["viewer"]).status_code == 200


def test_backup_and_restore_test(client, H):
    b = client.post("/api/system/backup", headers=H["super_admin"]).json()
    assert b["integrity"] == "ok"
    r = client.post("/api/system/restore_test", headers=H["super_admin"]).json()
    assert r["ok"] and r["rto_ms"] > 0
    s = client.get("/api/system/status", headers=H["viewer"]).json()
    assert {x["service"] for x in s["services"]} >= {"backend_api", "database", "market_data_feed", "ai_inference", "risk_engine", "execution_service", "background_workers"}
    assert s["recovery"]["rpo_seconds"] is not None


def test_metrics_endpoint(client):
    m = client.get("/metrics").text
    assert "astra_http_request_seconds_bucket" in m and "astra_service_up" in m


# ================================================================== scenario 10: critical configuration change is authorised + audited
def test_critical_setting_change_needs_approval(client, H):
    from astraquant.inst import db
    r = client.put("/api/governance/settings/dq_min_score", json={"value": 75}, headers=H["super_admin"]).json()
    aid = r["pending"]["id"]
    assert db.get_setting("dq_min_score") == 80.0
    assert client.post(f"/api/governance/approvals/{aid}/decide", json={"approve": True}, headers=H["super_admin"]).status_code == 403
    d = client.post(f"/api/governance/approvals/{aid}/decide", json={"approve": True, "reason": "ok"}, headers=H["portfolio_manager"]).json()
    assert d["status"] == "EXECUTED"
    db._cache["v"] = None
    assert db.get_setting("dq_min_score") == 75
    acts = [e["action"] for e in client.get("/api/audit/events?limit=50", headers=H["analyst"]).json()["rows"]]
    assert "approval.request" in acts and "approval.executed" in acts
    v = client.get("/api/audit/verify", headers=H["analyst"]).json()
    assert v["ok"]
    live = client.put("/api/governance/settings/live_trading_enabled", json={"value": True}, headers=H["super_admin"]).json()
    d2 = client.post(f"/api/governance/approvals/{live['pending']['id']}/decide", json={"approve": True}, headers=H["pm2"]).json()
    assert d2["status"] == "FAILED" and db.get_setting("live_trading_enabled") is False


def test_risk_limit_change_flow(client, H):
    from astraquant.inst import riskctl
    r = client.post("/api/riskctl/limits", json={"key": "max_gross_exposure", "value": 2.0}, headers=H["portfolio_manager"])
    assert r.status_code == 400                                               # leverage refused outright
    r = client.post("/api/riskctl/limits", json={"key": "max_sector_pct", "value": 0.3, "reason": "tighten"}, headers=H["portfolio_manager"]).json()
    client.post(f"/api/governance/approvals/{r['id']}/decide", json={"approve": True}, headers=H["pm2"])
    assert riskctl.limits()["max_sector_pct"] == 0.3


# ================================================================== portfolio + lab
def test_portfolio_optimise_and_simulate(client, H):
    o = client.post("/api/portfolio/optimise", json={"method": "risk_parity"}, headers=H["viewer"]).json()
    assert abs(sum(o["weights"].values()) + o["cash"] - 1) < 1e-6
    s = client.post("/api/portfolio/simulate", json={"scenario": "crash", "horizon_days": 63, "n_paths": 300}, headers=H["viewer"]).json()
    assert s["basis"] == "SIMULATED" and s["disclaimer"] and s["final"]["p5"] <= s["final"]["p50"] <= s["final"]["p95"]
    bad = client.post("/api/portfolio/simulate", json={"weights": {"AI intraday sleeve": 0.8, "Momentum + 200-day MA": 0.8}}, headers=H["viewer"])
    assert bad.status_code == 400


def test_strategy_profile_journal_version(client, H):
    p = client.get("/api/lab/strategy/ai_intraday", headers=H["viewer"]).json()
    assert p["metrics"]["trades"] > 1000 and p["decay"]["status"] in ("OK", "WATCH", "DECAYING")
    assert client.post("/api/lab/journal", json={"title": "note", "body": "x"}, headers=H["viewer"]).status_code == 403
    assert client.post("/api/lab/journal", json={"title": "note", "body": "x", "strategy": "ai_intraday"}, headers=H["quant_researcher"]).status_code == 200
    v = client.post("/api/lab/strategy/momentum_ma200/version", json={"params": {"top_n": 25}, "note": "wider"}, headers=H["quant_researcher"]).json()
    assert v["version"] == 2 and v["metrics"]["sharpe"] is not None
    mc = client.get("/api/lab/montecarlo/momentum_ma200", headers=H["viewer"]).json()
    assert 0 <= mc["prob_sharpe_le_0"] <= 1


# ================================================================== regression: existing platform features still work
def test_regression_existing_endpoints(client, H):
    h = H["viewer"]
    ov = client.get("/api/overview", headers=h).json()
    assert ov["kpi"]["sharpe"] == pytest.approx(5.69, abs=0.01) and ov["kpi"]["cagr"] == pytest.approx(101.65, abs=0.1)
    for u in ("/api/meta", "/api/models", "/api/risk", "/api/stocks", "/api/stock/SAIL", "/api/research", "/api/paper/series", "/api/paper/day/5", "/api/live/days"):
        assert client.get(u, headers=h).status_code == 200, u
    bt = client.post("/api/backtest", json={"alloc": 0.5}, headers=h).json()
    assert bt["metrics"]["Sharpe"] == pytest.approx(5.69, abs=0.01)
    assert client.post("/api/backtest", json={"model": "ModelD_HGB"}, headers=h).status_code == 400   # public mode still hides it
    run = client.get(f"/api/live/run?day={DAY}", headers=h).json()
    assert run["identical"] and all(p["side"] == "INTRADAY" for p in run["picks"])


def test_websocket_requires_token(client, H):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/replay") as ws:
            ws.receive_text()
    tok = H["viewer"]["Authorization"][7:]
    with client.websocket_connect(f"/ws/replay?token={tok}") as ws:
        ws.send_text(json.dumps({"cmd": "play", "from": 0, "speed": 10}))
        m = json.loads(ws.receive_text())
        assert m["type"] == "tick" and m["i"] == 0


def test_frontend_wiring(client):
    html = client.get("/").text
    assert "/static/ops.js" in html and 'id="login"' in html
    js = client.get("/static/ops.js").text
    for route in ("portfolio:", "ai:", "risk:", "execution:", "audit:", "security:", "health:"):
        assert route in js
    assert "stratlab:" not in js and "dqPage" not in js                       # removed pages
    for api in ("/api/portfolio/overview", "/api/ai/overview", "/api/riskctl/summary", "/api/exec/orders",
                "/api/governance/approvals", "/api/security/overview", "/api/system/status"):
        assert api in js
    bj = client.get("/static/broker.js").text
    for route in ("orders:", "positions:", "holdings:", "funds:", "charts:"):
        assert route in bj
    for api in ("/api/watchlists", "/api/mkt/quotes", "/api/mkt/search", "/api/mkt/candles", "/api/account", "/api/holdings", "/api/auth/unlock"):
        assert api in bj
    assert "Research Log" not in html and "Strategy Lab" not in html and "Data Quality" not in html
    r = client.get("/")
    assert r.headers["x-frame-options"] == "DENY" and "content-security-policy" in r.headers
