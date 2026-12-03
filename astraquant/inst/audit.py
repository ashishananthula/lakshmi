"""Tamper-evident audit log (Module 9).

Each event stores hash = sha256(prev_hash + canonical JSON of the event). Rows are append-only (DB triggers block
UPDATE/DELETE). verify() recomputes the chain; any edit made outside the application breaks it at that row.
"""
import csv, hashlib, io, json, threading

from . import core, db

GENESIS = "0" * 64
_lock = threading.Lock()
SENSITIVE = {"password", "pw", "secret", "token", "otp", "api_key", "refresh", "access_token", "new_password", "old_password"}


def _scrub(d):
    if isinstance(d, dict):
        return {k: ("[REDACTED]" if k.lower() in SENSITIVE else _scrub(v)) for k, v in d.items()}
    if isinstance(d, list):
        return [_scrub(v) for v in d]
    return d


def _digest(prev, ts, actor, action, entity, entity_id, detail):
    body = core.dumps({"ts": ts, "actor": actor, "action": action, "entity": entity, "entity_id": entity_id, "detail": detail})
    return hashlib.sha256((prev + body).encode()).hexdigest()


def log(actor: str, action: str, entity: str = None, entity_id=None, detail: dict = None) -> int:
    detail_s = core.dumps(_scrub(detail or {}))
    eid = None if entity_id is None else str(entity_id)
    with _lock, db.tx() as c:
        r = c.execute("SELECT hash FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
        prev = r["hash"] if r else GENESIS
        ts = core.now_iso()
        h = _digest(prev, ts, actor, action, entity, eid, detail_s)
        cur = c.execute("INSERT INTO audit_events(ts,actor,action,entity,entity_id,detail,prev_hash,hash) VALUES(?,?,?,?,?,?,?,?)",
                        (ts, actor, action, entity, eid, detail_s, prev, h))
        return cur.lastrowid


def verify() -> dict:
    rows = db.q("SELECT * FROM audit_events ORDER BY id")
    prev = GENESIS
    for r in rows:
        if r["prev_hash"] != prev:
            return {"ok": False, "checked": len(rows), "broken_at": r["id"], "reason": "prev_hash mismatch"}
        h = _digest(prev, r["ts"], r["actor"], r["action"], r["entity"], r["entity_id"], r["detail"])
        if h != r["hash"]:
            return {"ok": False, "checked": len(rows), "broken_at": r["id"], "reason": "content hash mismatch"}
        prev = h
    return {"ok": True, "checked": len(rows), "head": prev}


def search(limit=200, offset=0, actor=None, action=None, entity=None, since=None):
    w, a = [], []
    for col, v in (("actor", actor), ("entity", entity)):
        if v:
            w.append(f"{col}=?"); a.append(v)
    if action:
        w.append("action LIKE ?"); a.append(f"%{action}%")
    if since:
        w.append("ts>=?"); a.append(since)
    where = ("WHERE " + " AND ".join(w)) if w else ""
    total = db.q1(f"SELECT COUNT(*) n FROM audit_events {where}", a)["n"]
    rows = db.q(f"SELECT * FROM audit_events {where} ORDER BY id DESC LIMIT ? OFFSET ?", a + [limit, offset])
    for r in rows:
        r["detail"] = json.loads(r["detail"] or "{}")
    return {"total": total, "rows": rows}


def export(fmt="csv", **filters) -> tuple:
    rows = search(limit=1_000_000, **filters)["rows"][::-1]
    if fmt == "json":
        return json.dumps({"verify": verify(), "events": rows}, default=str, indent=1), "application/json"
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "ts", "actor", "action", "entity", "entity_id", "detail", "prev_hash", "hash"])
    for r in rows:
        w.writerow([r["id"], r["ts"], r["actor"], r["action"], r["entity"], r["entity_id"], json.dumps(r["detail"]), r["prev_hash"], r["hash"]])
    return buf.getvalue(), "text/csv"
