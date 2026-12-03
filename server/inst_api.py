"""Institutional API: authentication middleware + routes for security, governance/audit, data quality, risk control,
AI intelligence, execution, portfolio, strategy lab and system health. Mounted onto the existing app by install()."""
import asyncio, os, time
from functools import wraps

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from astraquant.inst import (advisor, ai_ops, audit, core, dataquality, db, execution, google_sso, governance, market, marketdata, pipeline, portfolio,
                             reliability, riskctl, security as SEC, strategy_lab)

OPEN = {"/api/auth/login", "/api/auth/refresh", "/api/health/live", "/api/health/ready",
        "/api/auth/google/config", "/api/auth/google/start", "/api/auth/google/callback"}
CTX = {}
_cache = {}


def cached(ttl):
    def deco(fn):
        @wraps(fn)
        def wrap(*a, **k):
            key = (fn.__name__, a, tuple(sorted(k.items())))
            hit = _cache.get(key)
            if hit and time.time() - hit[0] < ttl:
                return hit[1]
            v = fn(*a, **k)
            _cache[key] = (time.time(), v)
            return v
        return wrap
    return deco


def R(o, status=200):
    return JSONResponse(core.clean(o), status_code=status)


def ip_of(req: Request):
    return req.client.host if req.client else None


# ------------------------------------------------------------------ middleware
class Gate(BaseHTTPMiddleware):
    async def dispatch(self, req: Request, call_next):
        t = time.perf_counter()
        path = req.url.path
        user = None
        try:
            if path.startswith("/api/") and path not in OPEN:
                tok = req.headers.get("authorization", "")
                tok = tok[7:] if tok.lower().startswith("bearer ") else None
                p = await asyncio.to_thread(SEC.authenticate, tok, ip_of(req))
                if not SEC.limiter.allow(f"api:{p.user_id}", int(db.get_setting("rate_limit_api_per_min"))):
                    await asyncio.to_thread(SEC.event, "api_rate_limited", "warning", p.user_id, p.username, ip_of(req))
                    raise SEC.AuthError(429, "rate_limited", "Too many requests")
                if not p.can("view"):
                    raise SEC.AuthError(403, "forbidden", "No read permission")
                req.state.user = p
                user = (p.user_id, p.username)
            elif path in OPEN and not SEC.ip_allowed(ip_of(req)):
                raise SEC.AuthError(403, "ip_blocked", "Access from this IP address is not allowed")
            elif path == "/metrics":
                ip = ip_of(req) or ""
                if not (ip.startswith("127.") or ip in ("::1", "testclient")):
                    tok = req.headers.get("authorization", "")[7:]
                    p = await asyncio.to_thread(SEC.authenticate, tok, ip)
                    if not p.can("security_admin"):
                        raise SEC.AuthError(403, "forbidden", "metrics need security_admin outside localhost")
            resp = await call_next(req)
        except SEC.AuthError as e:
            resp = JSONResponse({"error": e.code, "message": e.msg, **e.extra}, status_code=e.status)
        except db.DatabaseUnavailable as e:
            resp = JSONResponse({"error": "database_unavailable", "message": "Database unavailable - trading functions are disabled"}, status_code=503)
        route = req.scope.get("route")
        rp = getattr(route, "path", None) or ("/static" if path.startswith("/static") else path if not path.startswith("/api") else "/api/<unmatched>")
        reliability.record_request(rp, req.method, resp.status_code, time.perf_counter() - t, user, ip_of(req), path)
        h = resp.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Cache-Control"] = "no-store" if path.startswith("/api") else h.get("Cache-Control", "no-cache")
        h["Content-Security-Policy"] = ("default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                                        "img-src 'self' data: blob:; connect-src 'self' ws: wss:; frame-ancestors 'none'")
        if req.url.scheme == "https":
            h["Strict-Transport-Security"] = "max-age=31536000"
        if resp.status_code == 403 and user:
            try:
                await asyncio.to_thread(SEC.event, "forbidden", "warning", user[0], user[1], ip_of(req), path=path, method=req.method)
            except Exception:
                pass
        return resp


def me(req: Request) -> SEC.Principal:
    return req.state.user


def need(*perms):
    def dep(req: Request):
        p = req.state.user
        if not any(p.can(x) for x in perms):
            raise SEC.AuthError(403, "forbidden", f"Needs one of: {', '.join(perms)}")
        return p
    return dep


# ------------------------------------------------------------------ AUTH
auth = APIRouter(prefix="/api/auth")


class LoginReq(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    otp: str | None = Field(default=None, max_length=8)
    pin: str | None = Field(default=None, max_length=8)


def _set_refresh(resp, token, req):
    resp.set_cookie("aq_refresh", token, httponly=True, samesite="strict", secure=req.url.scheme == "https", path="/api/auth",
                    max_age=3600 * int(db.get_setting("session_absolute_hours")))


@auth.post("/login")
def login(q: LoginReq, req: Request):
    out = SEC.login(q.username, q.password, q.otp, ip_of(req), req.headers.get("user-agent"), q.pin)
    rt = out.pop("refresh_token")
    resp = R(out)
    _set_refresh(resp, rt, req)
    return resp


@auth.get("/google/config")
def google_config():
    return R({"enabled": google_sso.configured()["enabled"]})


def _redirect_uri(req: Request):
    return str(req.base_url).rstrip("/") + "/api/auth/google/callback"


@auth.get("/google/start")
def google_start(req: Request):
    try:
        return RedirectResponse(google_sso.start(_redirect_uri(req), ip_of(req)), status_code=302)
    except SEC.AuthError as e:
        return RedirectResponse(f"/?login_error={e.code}", status_code=302)


@auth.get("/google/callback")
def google_callback(req: Request, code: str = "", state: str = "", error: str = ""):
    from urllib.parse import quote
    if error or not code:
        return RedirectResponse(f"/?login_error={quote(error or 'cancelled')}", status_code=302)
    try:
        out = google_sso.callback(code, state, ip_of(req), req.headers.get("user-agent"))
    except SEC.AuthError as e:
        return RedirectResponse(f"/?login_error={quote(e.code)}&msg={quote(e.msg)}", status_code=302)
    resp = RedirectResponse("/", status_code=302)
    _set_refresh(resp, out["refresh_token"], req)
    return resp


@auth.post("/refresh")
def refresh(req: Request):
    try:
        out = SEC.refresh(req.cookies.get("aq_refresh"), ip_of(req), req.headers.get("user-agent"))
        if SEC.no_login():
            out["no_login"] = True
    except SEC.AuthError:
        if not SEC.no_login():
            raise
        out = SEC.auto_session(ip_of(req), req.headers.get("user-agent"))      # no sign-in page: open a session as the admin
    rt = out.pop("refresh_token")
    resp = R(out)
    _set_refresh(resp, rt, req)
    return resp


@auth.post("/logout")
def logout(req: Request):
    SEC.logout(me(req))
    resp = R({"ok": True})
    resp.delete_cookie("aq_refresh", path="/api/auth")
    return resp


@auth.get("/me")
def whoami(req: Request):
    p = me(req)
    u = db.q1("SELECT mfa_enabled, must_change_pw, pin_hash, email FROM users WHERE id=?", (p.user_id,))
    return R({**p.public(), "mfa_enabled": bool(u["mfa_enabled"]), "must_change_password": bool(u["must_change_pw"]),
              "pin_set": bool(u["pin_hash"]), "email": u["email"], "recent_logins": SEC.last_logins(p.user_id)})


class PinReq(BaseModel):
    password: str = Field(max_length=256)
    pin: str | None = Field(default=None, max_length=8)


@auth.post("/pin")
def pin_set(q: PinReq, req: Request):
    SEC.set_pin(me(req), q.password, q.pin)
    return R({"ok": True})


@auth.post("/pin/remove")
def pin_remove(q: PinReq, req: Request):
    SEC.remove_pin(me(req), q.password)
    return R({"ok": True})


class UnlockReq(BaseModel):
    pin: str | None = Field(default=None, max_length=8)
    password: str | None = Field(default=None, max_length=256)


@auth.post("/unlock")
def unlock(q: UnlockReq, req: Request):
    return R({"ok": SEC.unlock(me(req), q.pin, q.password)})


@auth.post("/logout_all")
def logout_all(req: Request):
    SEC.logout_all(me(req))
    resp = R({"ok": True})
    resp.delete_cookie("aq_refresh", path="/api/auth")
    return resp


class PwReq(BaseModel):
    old_password: str
    new_password: str


@auth.post("/password")
def password(q: PwReq, req: Request):
    SEC.change_password(me(req), q.old_password, q.new_password)
    return R({"ok": True})


@auth.post("/mfa/begin")
def mfa_begin(req: Request):
    return R(SEC.mfa_begin(me(req)))


@auth.post("/mfa/confirm")
def mfa_confirm(req: Request, code: str = Body(..., embed=True)):
    SEC.mfa_confirm(me(req), code)
    return R({"ok": True})


# ------------------------------------------------------------------ SECURITY CENTER
sec = APIRouter(prefix="/api/security")


@sec.get("/overview")
def sec_overview(req: Request):
    return R(SEC.overview(me(req)))


class UserReq(BaseModel):
    username: str
    password: str
    role: str


@sec.post("/users")
def user_create(q: UserReq, p=Depends(need("security_admin"))):
    return R({"id": SEC.create_user(q.username, q.password, q.role, p)})


class UserPatch(BaseModel):
    role: str | None = None
    disabled: bool | None = None
    unlock: bool = False


@sec.patch("/users/{uid}")
def user_patch(uid: int, q: UserPatch, p=Depends(need("security_admin"))):
    SEC.update_user(uid, p, q.role, q.disabled, q.unlock)
    return R({"ok": True})


@sec.put("/users/{uid}/email")
def user_email(uid: int, email: str = Body("", embed=True), p=Depends(need("security_admin"))):
    google_sso.link_email(uid, email, p)
    return R({"ok": True})


@sec.post("/users/{uid}/mfa_reset")
def user_mfa_reset(uid: int, p=Depends(need("security_admin"))):
    SEC.mfa_disable(uid, p)
    return R({"ok": True})


@sec.delete("/sessions/{sid}")
def session_revoke(sid: str, req: Request):
    SEC.revoke_session(sid, me(req))
    return R({"ok": True})


class CredReq(BaseModel):
    provider: str = Field(max_length=40)
    name: str = Field(max_length=60)
    secret: str = Field(min_length=4, max_length=4096)


@sec.get("/credentials")
def cred_list(p=Depends(need("credentials_manage"))):
    return R(SEC.list_credentials())


@sec.post("/credentials")
def cred_store(q: CredReq, p=Depends(need("credentials_manage"))):
    if q.provider.lower() == "google" and q.name == "client_secret":
        google_sso.validate_client_secret(q.secret)
    cid = SEC.store_credential(q.provider, q.name, q.secret, p)
    return R({"id": cid, "masked": db.q1("SELECT masked FROM credentials WHERE id=?", (cid,))["masked"]})


@sec.delete("/credentials/{cid}")
def cred_delete(cid: int, p=Depends(need("credentials_manage"))):
    SEC.delete_credential(cid, p)
    return R({"ok": True})


class CidrReq(BaseModel):
    cidr: str
    note: str = ""


@sec.post("/ip_whitelist")
def wl_add(q: CidrReq, p=Depends(need("security_admin"))):
    import ipaddress
    try:
        ipaddress.ip_network(q.cidr, strict=False)
    except ValueError:
        raise SEC.AuthError(400, "bad_cidr", "Not a valid IP / CIDR")
    db.x("INSERT OR IGNORE INTO ip_whitelist(cidr,note,created_by,created_at) VALUES(?,?,?,?)", (q.cidr, q.note, p.username, core.now_iso()))
    audit.log(p.username, "security.ip_whitelist.add", "ip_whitelist", q.cidr)
    return R({"ok": True})


@sec.delete("/ip_whitelist/{wid}")
def wl_del(wid: int, p=Depends(need("security_admin"))):
    db.x("DELETE FROM ip_whitelist WHERE id=?", (wid,))
    audit.log(p.username, "security.ip_whitelist.remove", "ip_whitelist", wid)
    return R({"ok": True})


# ------------------------------------------------------------------ GOVERNANCE / AUDIT / COMPLIANCE
gov = APIRouter(prefix="/api")


@gov.get("/governance/approvals")
def approvals(status: str | None = None):
    return R({"rows": governance.listing(status), "kinds": {k: {"permission": v[0], "description": v[1]} for k, v in governance.KINDS.items()}})


class Decide(BaseModel):
    approve: bool
    reason: str = ""


@gov.post("/governance/approvals/{aid}/decide")
def decide(aid: int, q: Decide, req: Request):
    return R(governance.decide(aid, q.approve, me(req), q.reason))


class GenReq(BaseModel):
    kind: str
    title: str = Field(max_length=200)
    payload: dict = {}


@gov.post("/governance/request")
def gen_request(q: GenReq, req: Request):
    if q.kind not in ("dq_override", "manual_risk_override", "live_trading_activation"):
        raise SEC.AuthError(400, "use_specific_endpoint", "Use the module's own endpoint for this request kind")
    pl = dict(q.payload)
    if q.kind in ("dq_override", "manual_risk_override"):
        if not pl.get("key"):
            raise SEC.AuthError(400, "key_required", "payload.key required (strategy name / 'global' / 'order:<client_order_id>')")
        hours = min(float(pl.get("hours", 8)), 24)
        pl["valid_until"] = (core.now() + __import__("datetime").timedelta(hours=hours)).isoformat(timespec="seconds")
    return R(governance.request(q.kind, q.title, pl, me(req)))


@gov.get("/governance/settings")
def settings_get():
    s = db.all_settings()
    return R({"settings": s, "critical": sorted(core.CRITICAL_SETTINGS)})


@gov.put("/governance/settings/{key}")
def settings_put(key: str, req: Request, value=Body(..., embed=True)):
    if key == "google_client_id":
        google_sso.validate_client_id(value)
    return R(governance.change_setting(key, value, me(req)))


@gov.get("/audit/events")
def audit_events(limit: int = 200, offset: int = 0, actor: str | None = None, action: str | None = None, entity: str | None = None,
                 p=Depends(need("audit_view"))):
    return R(audit.search(min(limit, 1000), offset, actor, action, entity))


@gov.get("/audit/verify")
def audit_verify(p=Depends(need("audit_view"))):
    return R(audit.verify())


@gov.get("/audit/export")
def audit_export(fmt: str = "csv", p=Depends(need("audit_view"))):
    body, mt = audit.export(fmt)
    audit.log(p.username, "audit.export", "audit", None, {"format": fmt})
    return Response(body, media_type=mt, headers={"Content-Disposition": f"attachment; filename=audit_{core.now().strftime('%Y%m%d_%H%M')}.{fmt}"})


@gov.get("/audit/traces")
def traces(p=Depends(need("audit_view", "trade"))):
    return R(pipeline.cycles())


@gov.get("/audit/trace/{tid}")
def trace(tid: str, p=Depends(need("audit_view", "trade"))):
    return R(pipeline.trace(tid, public=CTX["public"]))


@gov.get("/compliance/controls")
def compliance(p=Depends(need("audit_view", "security_admin"))):
    s = db.all_settings()
    ks = riskctl.kill_state()
    users = db.q("SELECT COUNT(*) n, SUM(mfa_enabled) m FROM users WHERE disabled=0")[0]
    av = audit.verify()
    rows = [
        ("SEBI retail algo framework (circular of 4 Feb 2025, phased in from 2025): API orders must come through a registered broker, "
         "tagged with an exchange-approved algo ID", "Broker / exchange", "No live broker adapter; orders are paper/shadow only",
         "NOT APPLICABLE YET - needs broker integration"),
        ("API access from registered static IP addresses", "Client + broker", f"IP allow-list {'ENABLED' if s['ip_whitelist_enabled'] else 'available, disabled'}",
         "CONFIGURED" if s["ip_whitelist_enabled"] else "CONFIGURABLE"),
        ("Two-factor authentication for API / platform access", "Broker + platform", f"TOTP MFA: {users['m'] or 0} of {users['n']} active users enrolled",
         "IMPLEMENTED" if users["m"] == users["n"] else "PARTIAL - enrol all users"),
        ("Pre-trade risk controls (quantity / value limits, price bands)", "Broker / exchange (RMS) + platform",
         "Independent risk controller: order value, position, gross exposure, sector, ADV, VaR, loss / drawdown breakers; 20% price band guardrail",
         "IMPLEMENTED (platform side)"),
        ("Kill switch to stop algorithmic orders", "Broker + platform", f"Kill switch {'ACTIVE' if ks['active'] else 'armed'}; recovery needs approval",
         "IMPLEMENTED"),
        ("Audit trail of orders and decisions, retained per SEBI record-keeping rules", "Broker + platform",
         f"Hash-chained audit log ({av['checked']} events, chain {'intact' if av['ok'] else 'BROKEN'}), decision chain per trade, backups",
         "IMPLEMENTED - retention period to be set by policy"),
        ("Order-to-trade ratio / message-rate thresholds", "Exchange / broker", "API rate limiting per user; no exchange connectivity",
         "PARTIAL"),
        ("Change control for algos and models", "Platform / firm policy", "Four-eyes approvals for model, strategy, risk-limit and setting changes",
         "IMPLEMENTED" if s["four_eyes"] else "CONFIGURED OFF"),
        ("Live trading activation", "Firm + broker", "Requires approval and a broker adapter; currently impossible by design", "DISABLED"),
    ]
    return R({"note": "Requirement summaries are for orientation only; verify against the current SEBI / NSE circulars and your "
                      "broker's rules. A row marked IMPLEMENTED describes a platform control, not regulatory compliance.",
              "rows": [{"requirement": a, "responsible": b, "platform_control": c, "status": d} for a, b, c, d in rows]})


# ------------------------------------------------------------------ DATA QUALITY
dq = APIRouter(prefix="/api/dq")


@dq.get("/latest")
def dq_latest():
    r = dataquality.latest()
    return R({"report": r, "history": dataquality.history(), "thresholds": {"min_score": db.get_setting("dq_min_score"),
                                                                              "max_staleness_days": db.get_setting("dq_max_staleness_days")},
              "feed": marketdata.health(), "versions": db.q("SELECT * FROM data_versions ORDER BY id DESC LIMIT 30"),
              "weights": dataquality.WEIGHTS})


@dq.post("/scan")
def dq_scan(p=Depends(need("research", "trade", "data_override"))):
    return R(dataquality.run_scan(by=p.username))


@dq.get("/symbol/{sym}")
def dq_symbol(sym: str):
    try:
        return R({"minute": dataquality.check_minute_symbol(sym), "reconcile": dataquality.reconcile(sym)})
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))


@dq.get("/gate")
def dq_gate(day: int, symbols: str = ""):
    return R(dataquality.gate([s for s in symbols.split(",") if s], day))


# ------------------------------------------------------------------ RISK CONTROL
rk = APIRouter(prefix="/api/riskctl")


@cached(600)
def _exposure():
    return riskctl.exposure_report()


@cached(600)
def _var():
    return riskctl.var_report()


@cached(600)
def _stress():
    return riskctl.stress_report()


def _pub_stress(s):
    if not CTX["public"]:
        return s
    s = dict(s)
    s["hypothetical"] = [{k: v for k, v in r.items() if k != "AI sleeve"} if "Market gaps" in r["scenario"] else r for r in s["hypothetical"]]
    s["betas"] = {k: v for k, v in s["betas"].items() if k != "AI sleeve"}
    return s


@rk.get("/summary")
def risk_summary():
    return R({"limits": riskctl.limits_table(), "kill_switch": riskctl.kill_state(), "exposure": _exposure(),
              "book_paper": riskctl.book("paper"), "book_shadow": riskctl.book("shadow"), "decisions": riskctl.decisions(50)})


@rk.get("/var")
def risk_var():
    return R(_var())


@rk.get("/stress")
def risk_stress():
    return R(_pub_stress(_stress()))


class AuthzReq(BaseModel):
    symbol: str
    side: str
    qty: int
    price: float
    trade_date: int
    mode: str = "paper"
    strategy: str = "manual"


@rk.post("/authorize")
def risk_authorize(q: AuthzReq, p=Depends(need("trade", "risk_manage", "research"))):
    return R(riskctl.authorize(q.model_dump(), actor=p.username, record=False))


class LimitReq(BaseModel):
    key: str
    value: float
    reason: str = ""


@rk.post("/limits")
def risk_limit(q: LimitReq, p=Depends(need("risk_manage"))):
    return R(riskctl.request_limit_change(q.key, q.value, p, q.reason))


@rk.post("/kill")
def kill(req: Request, reason: str = Body(..., embed=True)):
    return R(riskctl.activate_kill_switch(reason, me(req)))


@rk.post("/kill/recover")
def kill_recover(reason: str = Body(..., embed=True), p=Depends(need("kill_switch", "risk_manage"))):
    return R(riskctl.request_recovery(p, reason))


# ------------------------------------------------------------------ AI INTELLIGENCE
ai = APIRouter(prefix="/api/ai")


@cached(900)
def _concept():
    return ai_ops.concept_drift()


@cached(900)
def _eval(m):
    return ai_ops.evaluation(m)


@ai.get("/overview")
def ai_overview():
    z = CTX["S"]["zoo"]
    z = z[~z.model.isin(CTX["hidden"])]
    board = [{"model": r.model, "accuracy": r.accuracy, "f1": r.f1, "auc": r.roc_auc, "win": r.pick_win_rate, "sharpe": r.sharpe,
              "cagr": r.cagr_pct} for r in z.itertuples()]
    cal = ai_ops.calibration().reset_index()
    return R({"versions": ai_ops.versions(), "integrity": ai_ops.integrity(), "drift_events": ai_ops.drift_events(),
              "concept": _concept(), "prediction_drift": ai_ops.prediction_drift(), "leaderboard": board,
              "calibration": cal.to_dict("records"), "strategies": strategy_lab.leaderboard(),
              "confidence_formula": ai_ops.confidence.__doc__.strip(),
              "retraining": "Controlled retraining needs the training feature store (pretest/models_zoo.py pipeline); "
                            "registry, promotion and rollback are live, automated retraining is not wired in this build."})


@ai.get("/evaluation")
def ai_eval(model: str = "Hybrid"):
    if model not in ("Hybrid", "LightGBM", "MLP", "LSTM", "XGBoost", "RandomForest", "LogReg"):
        raise HTTPException(400, "unknown model")
    return R(_eval(model))


@ai.get("/signals")
def ai_signals(day: int):
    fe, le = CTX["engine"]()
    if day not in set(le.days()):
        raise HTTPException(404, "day not available")
    return R({"day": day, "signals": pipeline.signals(le, day, public=CTX["public"])})


@ai.get("/drift/features")
def ai_feature_drift():
    fe, le = CTX["engine"]()
    return R(ai_ops.feature_drift(le))


@ai.post("/drift/check")
def ai_drift_check(p=Depends(need("model_manage", "research"))):
    _cache.clear()
    fe, le = CTX["engine"]()
    out = ai_ops.check_all(le)
    out["strategy_decay"] = {k: strategy_lab.decay(k)["status"] for k in strategy_lab.COL}
    return R(out)


@ai.post("/models/register")
def ai_register(p=Depends(need("model_manage"))):
    return R(ai_ops.register_models())


@ai.post("/models/{vid}/promote")
def ai_promote(vid: int, req: Request, note: str = Body("", embed=True)):
    return R(ai_ops.request_promotion(vid, me(req), note))


# ------------------------------------------------------------------ EXECUTION
ex = APIRouter(prefix="/api/exec")


class OrderReq(BaseModel):
    client_order_id: str = Field(min_length=4, max_length=64)
    symbol: str
    side: str
    qty: int = Field(gt=0, le=10_000_000)
    trade_date: int
    algo: str = "MARKET"
    mode: str = "paper"
    strategy: str = "manual"
    limit_price: float | None = Field(None, gt=0)
    trigger_price: float | None = Field(None, gt=0)
    order_type: str | None = None
    validity: str = "DAY"
    start: str = "09:15"
    end: str = "15:29"
    expected_edge_bps: float | None = None
    product: str = "intraday"


@ex.post("/estimate")
def ex_estimate(q: OrderReq):
    return R({"estimate": (e := execution.estimate(q.model_dump())), "guardrails": execution.guardrails(e, q.model_dump()),
              "schedule": [(t.isoformat(), n) for t, n in execution.schedule(q.algo.upper(), q.qty, q.symbol, q.trade_date, q.start, q.end)]})


@ex.post("/orders")
def ex_submit(q: OrderReq, req: Request):
    p = me(req)
    if q.mode == "paper" and not p.can("trade"):
        raise SEC.AuthError(403, "forbidden", "Paper orders need the 'trade' permission")
    if q.mode == "shadow" and not (p.can("trade") or p.can("research")):
        raise SEC.AuthError(403, "forbidden", "Shadow orders need 'trade' or 'research'")
    o = q.model_dump()
    o["manual"] = True
    return R(execution.submit(o, p))


def _pub_side(o):
    """Public mode hides the AI sleeve's trade direction in the UI (as on every other page)."""
    if CTX["public"] and o.get("strategy") == "ai_intraday" and o.get("side") in pipeline.PUBLIC_SIDE:
        o["side"] = pipeline.PUBLIC_SIDE[o["side"]]
    return o


@ex.get("/orders")
def ex_orders(mode: str | None = None, limit: int = 300):
    a = execution.analytics(mode, min(limit, 2000))
    a["orders"] = [_pub_side(o) for o in a["orders"]]
    return R(a)


@ex.get("/orders/{oid}")
def ex_order(oid: int):
    r = execution.get_order(oid)
    if not r:
        raise HTTPException(404, "no such order")
    r["quality"] = execution.quality(r)
    return R(_pub_side(r))


@ex.post("/orders/{oid}/cancel")
def ex_cancel(oid: int, p=Depends(need("trade"))):
    return R(execution.cancel(oid, p))


@ex.get("/positions")
def ex_positions():
    return R({"positions": db.q("SELECT * FROM positions ORDER BY mode, strategy, symbol"),
              "ledger": db.q("SELECT mode, strategy, kind, ROUND(SUM(amount),2) amount FROM ledger GROUP BY mode, strategy, kind"),
              "capabilities": execution.BROKER_CAPABILITIES})


class CycleReq(BaseModel):
    day: int
    mode: str = "paper"


@ex.post("/cycle")
def ex_cycle(q: CycleReq, req: Request):
    fe, le = CTX["engine"]()
    if q.day not in set(le.days()):
        raise HTTPException(404, "day not available in the live feature window")
    return R(pipeline.run_cycle(le, q.day, q.mode, me(req), public=CTX["public"]))


@ex.get("/cycles")
def ex_cycles():
    return R(pipeline.cycles())


@ex.get("/days")
def ex_days():
    fe, le = CTX["engine"]()
    return R([int(d) for d in le.days()])


# ------------------------------------------------------------------ PORTFOLIO
pf = APIRouter(prefix="/api/portfolio")


@cached(900)
def _attr():
    return portfolio.attribution()


@pf.get("/overview")
def pf_overview():
    sm = CTX["S"]["summary"]
    rows = []
    for k, basis in (("PLATFORM (combined)", "BACKTEST"), ("AI intraday: LightGBM+DL+RL", "BACKTEST"), ("Momentum + 200-day MA", "BACKTEST"),
                     ("Benchmark: NIFTY 500 EW buy & hold", "BENCHMARK")):
        r = sm.loc[k].to_dict()
        rows.append({"name": CTX["label"].get(k, k), "basis": basis, **r})
    paper = {}
    for mode in ("paper", "shadow"):
        b = riskctl.book(mode)
        led = db.q("SELECT kind, SUM(amount) a FROM ledger WHERE mode=? GROUP BY kind", (mode,))
        cyc = db.q("SELECT summary FROM trade_cycles WHERE mode=? AND status='COMPLETED'", (mode,))
        import json as _j
        rets = [_j.loads(c["summary"]).get("sleeve_return_pct", 0) for c in cyc]
        wins = sum(1 for x in rets if x > 0)
        paper[mode] = {"equity": b["equity"], "drawdown_pct": 100 * b["drawdown"], "cycles": len(cyc), "win_cycles": wins,
                       "pnl": {x["kind"]: x["a"] for x in led}, "basis": mode.upper() + " (simulated fills on historical 1-minute bars)"}
    return R({"rows": rows, "paper": paper, "allocation": portfolio.active_allocation() or
              {"weights": {"AI intraday sleeve": 0.5, "Momentum + 200-day MA": 0.5}, "method": "default (config.ALLOC_AI)"},
              "attribution": _attr(), "utilisation": portfolio.utilisation(),
              "live": {"available": False, "note": "No live trading: no broker adapter configured"}})


class OptReq(BaseModel):
    method: str = "risk_parity"
    lookback: int = Field(252, ge=60, le=1000)
    cash_floor: float = Field(0.0, ge=0, le=0.9)


@pf.post("/optimise")
def pf_opt(q: OptReq):
    return R(portfolio.optimise(q.method, None, q.lookback, q.cash_floor))


@pf.post("/allocation")
def pf_alloc(q: OptReq, p=Depends(need("risk_manage"))):
    return R(portfolio.save_allocation(portfolio.optimise(q.method, None, q.lookback, q.cash_floor), p))


class SimReq(BaseModel):
    capital: float = Field(1_000_000, gt=0, le=1e10)
    weights: dict | None = None
    vol_target_pct: float | None = Field(None, gt=0, le=100)
    horizon_days: int = Field(252, ge=20, le=1260)
    n_paths: int = Field(2000, ge=100, le=10000)
    scenario: str = "base"
    crash_pct: float = Field(-0.15, ge=-0.6, le=0)
    cost_bps_extra: float = Field(0, ge=0, le=100)
    max_dd_stop_pct: float | None = Field(None, gt=0, le=90)


@pf.post("/simulate")
def pf_sim(q: SimReq):
    if q.scenario not in ("base", "crash", "stressed_regime", "high_vol"):
        raise HTTPException(400, "unknown scenario")
    try:
        return R(portfolio.simulate(**q.model_dump()))
    except ValueError as e:
        raise HTTPException(400, str(e))


@pf.get("/twin")
def pf_twin():
    return R(portfolio.twin())


# ------------------------------------------------------------------ STRATEGY LAB
lab = APIRouter(prefix="/api/lab")


@lab.get("/leaderboard")
def lab_board():
    return R(strategy_lab.leaderboard())


@cached(900)
def _profile(k):
    return strategy_lab.profile(k)


@lab.get("/strategy/{key}")
def lab_profile(key: str):
    if key not in strategy_lab.COL:
        raise HTTPException(404, "unknown strategy")
    return R(_profile(key))


@cached(3600)
def _sens():
    return strategy_lab.sensitivity()


@lab.get("/sensitivity")
def lab_sens():
    return R(_sens())


@cached(900)
def _mc(k):
    return strategy_lab.monte_carlo(k)


@lab.get("/montecarlo/{key}")
def lab_mc(key: str):
    if key not in strategy_lab.COL:
        raise HTTPException(404, "unknown strategy")
    return R(_mc(key))


class VerReq(BaseModel):
    params: dict
    note: str = Field("", max_length=2000)


@lab.post("/strategy/{key}/version")
def lab_version(key: str, q: VerReq, req: Request):
    _cache.clear()
    return R(strategy_lab.new_version(key, q.params, q.note, me(req)))


class DeployReq(BaseModel):
    version: int
    target: str


@lab.post("/strategy/{key}/deploy")
def lab_deploy(key: str, q: DeployReq, p=Depends(need("research"))):
    return R(strategy_lab.request_deploy(key, q.version, q.target, p))


class JReq(BaseModel):
    strategy: str | None = None
    kind: str = "observation"
    title: str = Field(max_length=200)
    body: str = Field("", max_length=10000)


@lab.get("/journal")
def lab_journal(strategy: str | None = None):
    return R(strategy_lab.journal(strategy=strategy))


@lab.post("/journal")
def lab_journal_add(q: JReq, p=Depends(need("research"))):
    return R({"id": strategy_lab.journal_add(p, q.strategy, q.kind, q.title, q.body)})


@lab.get("/live_vs_backtest")
def lab_lvb(mode: str = "paper"):
    return R(strategy_lab.live_vs_backtest(mode))


@lab.post("/shadow")
def lab_shadow(req: Request, day: int = Body(..., embed=True)):
    fe, le = CTX["engine"]()
    if day not in set(le.days()):
        raise HTTPException(404, "day not available")
    return R(pipeline.run_cycle(le, day, "shadow", me(req), public=CTX["public"]))


# ------------------------------------------------------------------ SYSTEM
sysr = APIRouter()


class ClientErr(BaseModel):
    where: str = Field("", max_length=80)
    message: str = Field("", max_length=400)
    stack: str = Field("", max_length=1500)
    page: str = Field("", max_length=120)


@sysr.post("/api/system/client_error")
def client_error(q: ClientErr, req: Request):
    """Browser-side errors, written to the server log for diagnosis (no state change)."""
    u = getattr(req.state, "user", None)
    print(f"[client-error] user={getattr(u, 'username', '?')} page={q.page!r} where={q.where!r} msg={q.message!r}\n    {q.stack[:900]!r}", flush=True)
    return {"ok": True}


@sysr.get("/api/health/live")
def live():
    return {"status": "ok"}


@sysr.get("/api/health/ready")
def ready():
    ok = True
    try:
        with db.conn() as c:
            c.execute("SELECT 1")
    except Exception:
        ok = False
    feed = marketdata.is_up()
    return JSONResponse({"status": "ready" if ok else "not_ready", "database": ok, "market_data": feed,
                         "trading": "blocked" if (not ok or not feed or riskctl.kill_state()["active"]) else "allowed"},
                        status_code=200 if ok else 503)


@sysr.get("/api/system/status")
def system_status():
    reliability.flush_access()
    svc = reliability.check_all(CTX["engine_getter"])
    summ, routes = reliability.latency_table()
    return R({"services": svc, "resources": reliability.resources(), "latency": summ, "routes": routes[:40],
              "uptime": reliability.uptime_history(), "jobs": reliability.jobs_recent(), "recovery": reliability.recovery_status(),
              "breakers": [marketdata.breaker.snapshot()], "kill_switch": riskctl.kill_state()["active"],
              "feed_interruptions_24h": db.q1("SELECT COUNT(*) n FROM health_checks WHERE service='market_data_feed' AND status!='UP' AND ts>=?",
                                              ((core.now() - __import__("datetime").timedelta(hours=24)).isoformat(),))["n"]})


@sysr.post("/api/system/backup")
def sys_backup(p=Depends(need("security_admin"))):
    return R(reliability.backup("manual", p.username))


@sysr.post("/api/system/restore_test")
def sys_restore_test(p=Depends(need("security_admin"))):
    return R(reliability.restore_test(p.username))


@sysr.get("/metrics")
def metrics():
    return PlainTextResponse(reliability.prometheus(), media_type="text/plain; version=0.0.4")


# ------------------------------------------------------------------ BROKER TERMINAL (market data, watchlists, account)
mk = APIRouter(prefix="/api")


@mk.get("/mkt/search")
def mkt_search(q: str = ""):
    return R(market.search(q[:30]))


@mk.get("/mkt/quotes")
def mkt_quotes(syms: str = ""):
    return R(market.quotes([s.strip().upper() for s in syms.split(",") if s.strip()][:100]))


@mk.get("/mkt/movers")
def mkt_movers():
    return R(market.movers())


@mk.get("/mkt/candles")
def mkt_candles(sym: str, interval: str = "D", days: int = 120, before: str | None = None):
    if before and not __import__("re").fullmatch(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?", before):
        raise HTTPException(400, "before must be YYYY-MM-DD")
    return R(market.candles(sym.upper(), interval, max(1, min(days, 2000)), before))


@mk.get("/mkt/universe")
def mkt_universe():
    return R(market.universe())


@mk.get("/ai/symbol")
def ai_symbol(sym: str, day: int | None = None):
    fe, le = CTX["engine"]()
    return R(pipeline.symbol_signal(le, sym, day, public=CTX["public"]))


@mk.get("/ai/top")
def ai_top(day: int | None = None, n: int = 12):
    fe, le = CTX["engine"]()
    days = [int(d) for d in le.days()]
    day = int(day or days[-1])
    if day not in days:
        raise HTTPException(404, "day not available")
    A = pipeline._all_scores(le)
    x = A[A.date == day].sort_values("score", ascending=False).head(max(1, min(n, 30)))
    picks = set(le.run_day(day)["picks"].sym)
    sm = marketdata.sector_map()
    return R({"day": day, "rows": [{"symbol": r.sym, "sector": sm.get(r.sym, "Unknown"), "score_pct": float(r.score_pct), "selected": r.sym in picks,
                                    "models": {k: float(getattr(r, f"{k}_pct")) for k in ("LightGBM", "MLP", "LSTM")}} for r in x.itertuples()]})


@mk.get("/watchlists")
def wl_get(req: Request):
    return R(market.watchlists(me(req)))


class WatchReq(BaseModel):
    symbols: list[str] | None = None
    name: str | None = Field(default=None, max_length=24)


@mk.put("/watchlists/{pos}")
def wl_put(pos: int, q: WatchReq, req: Request):
    return R(market.save_watchlist(me(req), pos, q.symbols, q.name))


@mk.get("/account")
def account(mode: str = "paper"):
    if mode not in ("paper", "shadow"):
        raise HTTPException(400, "mode must be paper or shadow")
    a = market.account(mode)
    for r in a["positions"]:
        if CTX["public"] and r["strategy"] == "ai_intraday":
            r["strategy"] = "AI intraday"
    return R(a)


@mk.get("/holdings")
def holdings_get():
    return R(market.holdings())


@mk.get("/exec/trades")
def trades(limit: int = 300):
    rows = db.q("SELECT f.id, f.order_id, f.bar_time, f.qty, f.price, f.charges, o.symbol, o.side, o.mode, o.strategy, o.product, o.order_type, "
                "o.trade_date FROM fills f JOIN orders o ON o.id=f.order_id ORDER BY f.id DESC LIMIT ?", (min(limit, 2000),))
    return R([_pub_side(r) for r in rows])


# ------------------------------------------------------------------ LAKSHMI AI ADVISOR
adv = APIRouter(prefix="/api/advisor")
PAGES = {"home", "ai", "portfolio", "holdings", "risk", "overview", "lab", "live", "paper"}


@adv.get("/insights")
def adv_insights(page: str = "home"):
    if page not in PAGES:
        raise HTTPException(400, "unknown page")
    return R(advisor.insights(page))


@adv.get("/portfolio")
def adv_portfolio():
    return R(advisor.portfolio_brief())


@adv.get("/allocation")
def adv_allocation(lookback: int = 63, rebalance: int = 5, stress_cash: float = 0.15):
    if lookback not in (21, 42, 63, 126, 252) or rebalance not in (1, 5, 10, 21) or not 0 <= stress_cash <= 0.5:
        raise HTTPException(400, "lookback 21/42/63/126/252, rebalance 1/5/10/21, stress_cash 0-0.5")
    return R(advisor.dynamic_allocation(lookback, rebalance, round(stress_cash, 2)))


@adv.get("/regimes")
def adv_regimes():
    d = advisor._daily()
    return R(advisor.regime_table({"Full platform": d[advisor.PLAT_COL].fillna(0), "AI intraday sleeve": d[advisor.AI_COL].fillna(0),
                                   "Momentum sleeve": d[advisor.MOM_COL].fillna(0), "NIFTY 500 buy & hold": d[advisor.BENCH_COL].fillna(0)}))


class OptBTReq(BaseModel):
    model: str = "Hybrid"
    use_rl: bool = True
    slip_bps: float = Field(0.0, ge=0, le=50)


@adv.post("/optimise")
def adv_optimise(q: OptBTReq):
    if q.model in CTX["hidden"]:
        raise HTTPException(400, "model not available")
    return R(advisor.optimise_backtest(q.model, q.use_rl, float(q.slip_bps)))


class SimCfg(BaseModel):
    capital: float = Field(1_000_000, ge=10_000, le=1e10)
    start: str = Field("2023-01-02", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str = Field("2026-10-29", pattern=r"^\d{4}-\d{2}-\d{2}$")
    ai_pct: float = Field(50, ge=0, le=100)
    mom_pct: float = Field(50, ge=0, le=100)
    model: str = "Hybrid"
    picks: int = Field(8, ge=1, le=20)
    universe: str = Field("all", pattern="^(all|sector|custom)$")
    sectors: list[str] = Field(default_factory=list, max_length=30)
    symbols: list[str] = Field(default_factory=list, max_length=200)
    top_n: int = Field(20, ge=2, le=60)
    regime: str = Field("ma200", pattern="^(ma200|jump|hmm|none)$")
    use_rl: bool = True
    slip_bps: float = Field(0, ge=0, le=50)
    stop_dd_pct: float | None = Field(None, gt=0, le=60)


@adv.post("/simulate")
def adv_simulate(q: SimCfg):
    if q.model in CTX["hidden"]:
        raise HTTPException(400, "model not available")
    return R(advisor.paper_sim(q.model_dump()))


@adv.get("/sectors")
def adv_sectors():
    sm = marketdata.sector_map()
    syms = set(advisor._P()["close"].columns)
    out = {}
    for s, sec in sm.items():
        if s in syms:
            out[sec] = out.get(sec, 0) + 1
    return R(sorted(({"sector": k, "n": v} for k, v in out.items()), key=lambda x: x["sector"]))


# ------------------------------------------------------------------ install
def install(app, S, engine, engine_getter, public, hidden, label):
    CTX.update(S=S, engine=engine, engine_getter=engine_getter, public=public, hidden=hidden, label=label)
    app.add_middleware(Gate)
    for r in (auth, sec, gov, dq, rk, ai, ex, pf, lab, mk, adv, sysr):
        app.include_router(r)

    @app.exception_handler(SEC.AuthError)
    async def _auth_err(req, e: SEC.AuthError):
        return JSONResponse({"error": e.code, "message": e.msg, **e.extra}, status_code=e.status)

    @app.exception_handler(db.DatabaseUnavailable)
    async def _db_err(req, e):
        return JSONResponse({"error": "database_unavailable", "message": "Database unavailable - trading functions are disabled"}, status_code=503)

    @app.exception_handler(ValueError)
    async def _val_err(req, e):
        return JSONResponse({"error": "bad_request", "message": str(e)[:300]}, status_code=400)

    def boot():
        db.migrate()
        SEC.bootstrap_admin()
        riskctl.ensure_limits()
        strategy_lab.seed()
        ai_ops.register_models()

    boot()
    try:
        db.checkpoint()
    except Exception:
        pass

    @app.on_event("shutdown")
    def _checkpoint_on_exit():
        try:
            db.checkpoint()
        except Exception:
            pass

    @app.on_event("startup")
    async def _workers():
        if os.environ.get("ASTRA_WORKERS", "1") != "1":
            return
        jobs = [("warm_ai_engine", 10 ** 9, lambda: bool(engine()), True),
                ("warm_advisor", 10 ** 9, lambda: bool(advisor.portfolio_brief() and advisor.dynamic_allocation() and advisor.optimise_backtest()), True),
                ("health_snapshot", 60, lambda: len(reliability.check_all(engine_getter)), True),
                ("access_log_flush", 5, reliability.flush_access, False),
                ("backup", 3600, lambda: reliability.backup("scheduled"), True),
                ("restore_test", 24 * 3600, reliability.restore_test, True),
                ("data_quality_scan", 24 * 3600, lambda: dataquality.run_scan()["score"], True),
                ("drift_check", 3600, lambda: {"concept": [c["status"] for c in ai_ops.concept_drift()],
                                               "decay": {k: strategy_lab.decay(k)["status"] for k in strategy_lab.COL}}, True)]
        app.state.scheduler = asyncio.create_task(reliability.scheduler(jobs))
