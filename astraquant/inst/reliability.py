"""Module 10 - health checks, request metrics (Prometheus), backups with integrity checks, RPO/RTO tracking and a
small background-job runner. Failures here can only block trading, never start it.

Restore procedure (server stopped):  python -m astraquant.inst.reliability restore <backup-file>
"""
import asyncio, hashlib, os, shutil, sqlite3, sys, threading, time, traceback
from collections import defaultdict, deque

import numpy as np
import psutil
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

from . import audit, core, db, marketdata as MD

START = time.time()
REG = CollectorRegistry()
REQ_LAT = Histogram("astra_http_request_seconds", "API latency", ["route", "method"], registry=REG,
                    buckets=(.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10))
REQ_N = Counter("astra_http_requests_total", "API requests", ["route", "method", "status"], registry=REG)
SVC_UP = Gauge("astra_service_up", "1 if the service health check passes", ["service"], registry=REG)
JOB_FAIL = Counter("astra_job_failures_total", "Background job failures", ["job"], registry=REG)
KILL = Gauge("astra_kill_switch_active", "Kill switch state", registry=REG)
DQ = Gauge("astra_data_quality_score", "Latest data quality score", registry=REG)

_lat = defaultdict(lambda: deque(maxlen=2000))
_err = defaultdict(int)
_cnt = defaultdict(int)
_access_buf = deque(maxlen=20000)
_lock = threading.Lock()
WORKERS = {"heartbeat": None, "jobs": {}}


def record_request(route, method, status, seconds, user=None, ip=None, path=None):
    REQ_LAT.labels(route, method).observe(seconds)
    REQ_N.labels(route, method, str(status)).inc()
    with _lock:
        _lat[route].append(seconds * 1000)
        _cnt[route] += 1
        if status >= 500:
            _err[route] += 1
    if route.startswith("/api") and not route.startswith("/api/health"):
        _access_buf.append((core.now_iso(), user[0] if user else None, user[1] if user else None, method, path, route, status,
                            seconds * 1000, ip))


def flush_access():
    rows = []
    while _access_buf:
        rows.append(_access_buf.popleft())
    if rows:
        with db.tx() as c:
            c.executemany("INSERT INTO api_access(ts,user_id,username,method,path,route,status,ms,ip) VALUES(?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def latency_table():
    out = []
    with _lock:
        items = [(k, list(v), _cnt[k], _err[k]) for k, v in _lat.items()]
    allv = []
    for route, v, n, e in items:
        allv += v
        out.append({"route": route, "n": n, "errors": e, "error_rate": e / n if n else 0, "p50_ms": float(np.percentile(v, 50)),
                    "p95_ms": float(np.percentile(v, 95)), "p99_ms": float(np.percentile(v, 99))})
    tot = sum(r["n"] for r in out); errs = sum(r["errors"] for r in out)
    summ = {"requests": tot, "errors": errs, "error_rate": errs / tot if tot else 0.0,
            "p50_ms": float(np.percentile(allv, 50)) if allv else None, "p95_ms": float(np.percentile(allv, 95)) if allv else None,
            "p99_ms": float(np.percentile(allv, 99)) if allv else None}
    return summ, sorted(out, key=lambda r: -r["n"])


# ------------------------------------------------------------------ health checks
def _check(name, fn):
    t = time.perf_counter()
    try:
        ok, detail = fn()
        st = "UP" if ok else "DEGRADED"
    except Exception as e:
        st, detail = "DOWN", {"error": str(e)[:300]}
    ms = 1000 * (time.perf_counter() - t)
    SVC_UP.labels(name).set(1 if st == "UP" else 0)
    return {"service": name, "status": st, "latency_ms": ms, "detail": core.clean(detail)}


def check_all(engine_getter=None, persist=True) -> list:
    from . import ai_ops, riskctl, execution

    def database():
        with db.conn() as c:
            c.execute("SELECT 1").fetchone()
            qc = c.execute("PRAGMA quick_check").fetchone()[0]
        return qc == "ok", {"quick_check": qc, "schema_version": db.schema_version(), "path": str(db.path()),
                            "size_mb": os.path.getsize(db.path()) / 1e6}

    def feed():
        h = MD.health()
        return h["status"] == "UP", h

    def ai():
        integ = ai_ops.integrity()
        loaded = bool(engine_getter and engine_getter(loaded_only=True))
        return integ["ok"], {"integrity": integ, "engine_loaded": loaded}

    def risk():
        k = riskctl.kill_state()
        KILL.set(1 if k["active"] else 0)
        lim = riskctl.limits()
        return len(lim) >= 10, {"limits": len(lim), "kill_switch": bool(k["active"])}

    def exe():
        return True, {"adapter": execution.BROKER_CAPABILITIES["adapter"], "live": False,
                      "open_orders": db.q1("SELECT COUNT(*) n FROM orders WHERE status IN ('NEW','SUBMITTED','PENDING_APPROVAL')")["n"]}

    def workers():
        hb = WORKERS["heartbeat"]
        age = None if hb is None else time.time() - hb
        failed = db.q1("SELECT COUNT(*) n FROM job_runs WHERE status='FAILED' AND started_at>=?",
                       ((core.now() - __import__("datetime").timedelta(hours=24)).isoformat(),))["n"]
        return (age is not None and age < 180), {"heartbeat_age_s": age, "failed_jobs_24h": failed, "jobs": WORKERS["jobs"]}

    def api():
        s, _ = latency_table()
        return s["error_rate"] < 0.05, s

    res = [_check("backend_api", api), _check("database", database), _check("market_data_feed", feed), _check("ai_inference", ai),
           _check("risk_engine", risk), _check("execution_service", exe), _check("background_workers", workers)]
    if persist:
        try:
            with db.tx() as c:
                c.executemany("INSERT INTO health_checks(ts,service,status,latency_ms,detail) VALUES(?,?,?,?,?)",
                              [(core.now_iso(), r["service"], r["status"], r["latency_ms"], core.dumps(r["detail"])) for r in res])
        except Exception:
            pass
    return res


def resources() -> dict:
    p = psutil.Process()
    du = shutil.disk_usage(core.data_dir())
    return {"cpu_pct": psutil.cpu_percent(interval=None), "mem_pct": psutil.virtual_memory().percent,
            "process_rss_mb": p.memory_info().rss / 1e6, "threads": p.num_threads(), "disk_free_gb": du.free / 1e9,
            "uptime_s": time.time() - START}


def uptime_history(hours=24):
    since = (core.now() - __import__("datetime").timedelta(hours=hours)).isoformat()
    rows = db.q("SELECT service, status, COUNT(*) n FROM health_checks WHERE ts>=? GROUP BY service, status", (since,))
    out = defaultdict(lambda: {"up": 0, "total": 0})
    for r in rows:
        out[r["service"]]["total"] += r["n"]
        if r["status"] == "UP":
            out[r["service"]]["up"] += r["n"]
    return {k: {"availability_pct": 100 * v["up"] / v["total"] if v["total"] else None, "checks": v["total"]} for k, v in out.items()}


def prometheus() -> bytes:
    try:
        from . import dataquality
        r = dataquality.latest()
        if r:
            DQ.set(r["score"])
    except Exception:
        pass
    return generate_latest(REG)


# ------------------------------------------------------------------ backups / recovery
def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def backup(kind="scheduled", by="system") -> dict:
    t = time.perf_counter()
    dst = core.data_dir() / "backups" / f"astraquant_{core.now().strftime('%Y%m%d_%H%M%S_%f')}.db"
    src = sqlite3.connect(str(db.path()))
    out = sqlite3.connect(str(dst))
    with out:
        src.backup(out)
    src.close(); out.close()
    chk = sqlite3.connect(str(dst)); ic = chk.execute("PRAGMA integrity_check").fetchone()[0]; chk.close()
    ms = 1000 * (time.perf_counter() - t)
    rec = {"path": str(dst), "bytes": dst.stat().st_size, "sha256": _sha_file(dst), "integrity": ic, "duration_ms": ms}
    db.x("INSERT INTO backups(ts,kind,path,bytes,sha256,integrity,duration_ms,detail) VALUES(?,?,?,?,?,?,?,?)",
         (core.now_iso(), kind, rec["path"], rec["bytes"], rec["sha256"], ic, ms, None))
    keep = int(db.get_setting("backup_keep"))
    files = sorted((core.data_dir() / "backups").glob("astraquant_*.db"))
    for f in files[:-keep]:
        f.unlink(missing_ok=True)
    audit.log(by, "backup.created", "backup", rec["path"], {"integrity": ic, "bytes": rec["bytes"]})
    return rec


def restore_test(by="system") -> dict:
    """Restore the newest backup into a scratch file, verify it and time it -> measured RTO."""
    b = db.q1("SELECT * FROM backups WHERE kind!='restore_test' ORDER BY id DESC LIMIT 1")
    if not b or not os.path.exists(b["path"]):
        return {"ok": False, "error": "no backup available"}
    t = time.perf_counter()
    tmp = core.data_dir() / "backups" / "restore_test.db"
    shutil.copy2(b["path"], tmp)
    c = sqlite3.connect(str(tmp))
    ic = c.execute("PRAGMA integrity_check").fetchone()[0]
    tables = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    audit_rows = c.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    c.close(); tmp.unlink(missing_ok=True)
    ms = 1000 * (time.perf_counter() - t)
    ok = ic == "ok" and _sha_file(b["path"]) == b["sha256"]
    db.x("INSERT INTO backups(ts,kind,path,bytes,sha256,integrity,duration_ms,detail) VALUES(?,?,?,?,?,?,?,?)",
         (core.now_iso(), "restore_test", b["path"], b["bytes"], b["sha256"], ic, ms, core.dumps({"tables": tables, "audit_rows": audit_rows, "ok": ok})))
    audit.log(by, "backup.restore_test", "backup", b["path"], {"ok": ok, "rto_ms": ms})
    return {"ok": ok, "integrity": ic, "tables": tables, "audit_rows": audit_rows, "rto_ms": ms, "backup": b["path"]}


def recovery_status() -> dict:
    last = db.q1("SELECT * FROM backups WHERE kind!='restore_test' ORDER BY id DESC LIMIT 1")
    rt = db.q1("SELECT * FROM backups WHERE kind='restore_test' ORDER BY id DESC LIMIT 1")
    rpo = None
    if last:
        rpo = (core.now() - __import__("datetime").datetime.fromisoformat(last["ts"])).total_seconds()
    return {"last_backup": last, "last_restore_test": rt, "rpo_seconds": rpo, "rto_ms": rt["duration_ms"] if rt else None,
            "backups": db.q("SELECT id,ts,kind,bytes,integrity,duration_ms FROM backups ORDER BY id DESC LIMIT 20"),
            "procedure": ["Stop the server", "python -m astraquant.inst.reliability restore <backup .db>",
                          "Start the server; health page must show database UP and audit chain intact",
                          "Kill switch state and approvals are restored with the database"]}


def restore(path: str):
    p = os.path.abspath(path)
    chk = sqlite3.connect(p); ic = chk.execute("PRAGMA integrity_check").fetchone()[0]; chk.close()
    if ic != "ok":
        raise SystemExit(f"backup failed integrity check: {ic}")
    cur = db.path()
    if cur.exists():
        shutil.copy2(cur, str(cur) + f".before_restore_{int(time.time())}")
    for ext in ("-wal", "-shm"):
        try:
            os.remove(str(cur) + ext)
        except FileNotFoundError:
            pass
    shutil.copy2(p, cur)
    audit.log("system", "backup.restored", "backup", p, {"integrity": ic})
    print(f"restored {p} -> {cur}")


# ------------------------------------------------------------------ background jobs (asyncio, never place orders)
def run_job(name, fn):
    rid = db.x("INSERT INTO job_runs(job,started_at,status) VALUES(?,?,?)", (name, core.now_iso(), "RUNNING"))
    t = time.perf_counter()
    try:
        res = fn()
        db.x("UPDATE job_runs SET status='OK', finished_at=?, duration_ms=?, detail=? WHERE id=?",
             (core.now_iso(), 1000 * (time.perf_counter() - t), core.dumps(res if isinstance(res, (dict, list, int, float, str)) else {}), rid))
        WORKERS["jobs"][name] = {"last_ok": core.now_iso()}
        return res
    except Exception as e:
        JOB_FAIL.labels(name).inc()
        db.x("UPDATE job_runs SET status='FAILED', finished_at=?, duration_ms=?, detail=? WHERE id=?",
             (core.now_iso(), 1000 * (time.perf_counter() - t), core.dumps({"error": str(e)[:300], "trace": traceback.format_exc()[-800:]}), rid))
        WORKERS["jobs"][name] = {"last_error": str(e)[:200], "at": core.now_iso()}
        return None


async def scheduler(jobs: list):
    """jobs: (name, every_seconds, fn, run_at_start). Runs in a thread pool so the API stays responsive."""
    last = {n: (0 if start else time.time()) for n, _, _, start in jobs}
    ckpt = 0.0
    while True:
        WORKERS["heartbeat"] = time.time()
        if time.time() - ckpt >= 60:                        # keep the main database file complete (see db.checkpoint)
            ckpt = time.time()
            try:
                await asyncio.to_thread(db.checkpoint)
            except Exception:
                pass
        for name, every, fn, _ in jobs:
            if time.time() - last[name] >= every:
                last[name] = time.time()
                await asyncio.to_thread(run_job, name, fn)
        await asyncio.sleep(2)


def jobs_recent(limit=50):
    return db.q("SELECT id,job,started_at,finished_at,status,duration_ms FROM job_runs ORDER BY id DESC LIMIT ?", (limit,))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "restore":
        restore(sys.argv[2])
    elif len(sys.argv) == 2 and sys.argv[1] == "backup":
        db.migrate(); print(backup("manual"))
    else:
        print(__doc__)
