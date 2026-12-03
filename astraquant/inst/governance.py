"""Module 9 - approval workflows (four-eyes) for critical actions.

A request is stored PENDING. Another user with the 'approve' permission approves or rejects it; on approval the
registered handler for that kind runs and the result is stored (EXECUTED / FAILED). Every step is audited.
"""
import json
from datetime import timedelta

from . import audit, core, db
from .security import AuthError, Principal

KINDS = {
    "risk_limit_change": ("risk_manage", "Change a portfolio risk limit"),
    "kill_switch_recovery": ("kill_switch", "Re-enable trading after the kill switch"),
    "model_promotion": ("model_manage", "Promote / roll back a model version"),
    "strategy_deployment": ("research", "Deploy a strategy version to shadow or paper trading"),
    "live_trading_activation": ("security_admin", "Enable live trading through a broker adapter"),
    "high_value_order": ("trade", "Release an order above the high-value threshold"),
    "dq_override": ("data_override", "Allow execution despite a failed data-quality gate"),
    "manual_risk_override": ("risk_manage", "Allow an order the risk engine rejected"),
    "setting_change": ("security_admin", "Change a critical platform setting"),
    "allocation_change": ("risk_manage", "Apply a new capital allocation across strategies"),
}
_handlers = {}


def handler(kind):
    def deco(fn):
        _handlers[kind] = fn
        return fn
    return deco


def request(kind: str, title: str, payload: dict, by: Principal, ttl_hours: float = 24) -> dict:
    if kind not in KINDS:
        raise AuthError(400, "bad_kind", f"Unknown approval kind {kind}")
    perm = KINDS[kind][0]
    if not by.can(perm):
        raise AuthError(403, "forbidden", f"Requesting '{kind}' needs the '{perm}' permission")
    exp = (core.now() + timedelta(hours=ttl_hours)).isoformat(timespec="seconds")
    aid = db.x("INSERT INTO approvals(kind,title,payload,status,requested_by,requested_at,expires_at) VALUES(?,?,?,?,?,?,?)",
               (kind, title, core.dumps(payload), "PENDING", by.username, core.now_iso(), exp))
    audit.log(by.username, "approval.request", "approval", aid, {"kind": kind, "title": title, "payload": payload})
    return get(aid)


def get(aid: int) -> dict:
    r = db.q1("SELECT * FROM approvals WHERE id=?", (aid,))
    if not r:
        raise AuthError(404, "not_found", "No such approval")
    r["payload"] = json.loads(r["payload"])
    r["result"] = json.loads(r["result"]) if r["result"] else None
    return r


def listing(status=None, limit=200):
    w, a = "", []
    if status:
        w, a = "WHERE status=?", [status]
    _expire()
    rows = db.q(f"SELECT * FROM approvals {w} ORDER BY id DESC LIMIT ?", a + [limit])
    for r in rows:
        r["payload"] = json.loads(r["payload"])
        r["result"] = json.loads(r["result"]) if r["result"] else None
    return rows


def _expire():
    db.x("UPDATE approvals SET status='EXPIRED' WHERE status='PENDING' AND expires_at<?", (core.now().isoformat(timespec="seconds"),))


def decide(aid: int, approve: bool, by: Principal, reason: str = "") -> dict:
    if not by.can("approve"):
        raise AuthError(403, "forbidden", "You do not have the 'approve' permission")
    _expire()
    r = get(aid)
    if r["status"] != "PENDING":
        raise AuthError(409, "not_pending", f"Request is {r['status']}")
    if db.get_setting("four_eyes") and r["requested_by"].lower() == by.username.lower():
        raise AuthError(403, "four_eyes", "A different user must approve this request (four-eyes rule)")
    status = "APPROVED" if approve else "REJECTED"
    db.x("UPDATE approvals SET status=?, decided_by=?, decided_at=?, reason=? WHERE id=? AND status='PENDING'",
         (status, by.username, core.now_iso(), reason, aid))
    audit.log(by.username, f"approval.{status.lower()}", "approval", aid, {"kind": r["kind"], "reason": reason})
    if approve:
        fn = _handlers.get(r["kind"])
        try:
            res = fn(r["payload"], r, by) if fn else {"note": "approved; no automatic action for this kind"}
            db.x("UPDATE approvals SET status='EXECUTED', executed_at=?, result=? WHERE id=?", (core.now_iso(), core.dumps(res), aid))
            audit.log(by.username, "approval.executed", "approval", aid, {"kind": r["kind"], "result": res})
        except Exception as e:
            db.x("UPDATE approvals SET status='FAILED', executed_at=?, result=? WHERE id=?",
                 (core.now_iso(), core.dumps({"error": str(e)}), aid))
            audit.log(by.username, "approval.failed", "approval", aid, {"kind": r["kind"], "error": str(e)})
    return get(aid)


def active_override(kind: str, key: str) -> dict:
    """An executed approval of `kind` whose payload.key == key and whose payload.valid_until is in the future."""
    now = core.now_iso()
    for r in db.q("SELECT * FROM approvals WHERE kind=? AND status='EXECUTED' ORDER BY id DESC LIMIT 50", (kind,)):
        p = json.loads(r["payload"])
        if p.get("key") == key and p.get("valid_until", "") > now:
            return {"id": r["id"], "approved_by": r["decided_by"], "valid_until": p["valid_until"]}
    return None


def change_setting(key, value, by: Principal):
    """Critical settings go through approval; others apply immediately. Both are audited."""
    if key not in core.DEFAULT_SETTINGS:
        raise AuthError(400, "bad_setting", "Unknown setting")
    if not by.can("security_admin"):
        raise AuthError(403, "forbidden", "Changing settings needs 'security_admin'")
    if key in core.CRITICAL_SETTINGS:
        return {"pending": request("setting_change", f"Set {key} = {value}", {"key": key, "value": value,
                                                                               "old": db.get_setting(key)}, by)}
    old = db.get_setting(key)
    db.put_setting(key, value, by.username)
    audit.log(by.username, "setting.change", "setting", key, {"old": old, "new": value})
    return {"applied": {key: value}}


@handler("setting_change")
def _apply_setting(p, appr, by):
    if p["key"] == "live_trading_enabled" and p["value"]:
        raise RuntimeError("No live broker adapter is configured in this build; live trading cannot be enabled")
    db.put_setting(p["key"], p["value"], f"{appr['requested_by']} (approved by {by.username})")
    return {"applied": {p["key"]: p["value"]}}


@handler("live_trading_activation")
def _live(p, appr, by):
    raise RuntimeError("No live broker adapter is configured in this build (needs broker API + credentials); "
                       "live trading stays disabled")
