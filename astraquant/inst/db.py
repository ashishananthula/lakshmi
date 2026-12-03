"""SQLite access with WAL, foreign keys and numbered, checksummed migrations.

Fail-closed: any caller that needs the database (orders, approvals, security) raises DatabaseUnavailable when it
cannot be reached, and the API turns that into HTTP 503 - nothing ever trades on a degraded database.
"""
import hashlib, json, sqlite3, threading
from contextlib import contextmanager
from pathlib import Path

from . import core

MIGRATIONS = Path(__file__).parent / "migrations"
_lock = threading.RLock()
_forced_down = False          # used by failure tests / maintenance mode


class DatabaseUnavailable(RuntimeError):
    pass


def path() -> Path:
    return core.data_dir() / "astraquant.db"


def set_forced_down(flag: bool):
    global _forced_down
    _forced_down = flag


def connect() -> sqlite3.Connection:
    if _forced_down:
        raise DatabaseUnavailable("database marked unavailable")
    try:
        c = sqlite3.connect(str(path()), timeout=10, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=10000")
        return c
    except sqlite3.Error as e:
        raise DatabaseUnavailable(str(e)) from e


def checkpoint() -> dict:
    """Fold the write-ahead log into the main database file. Run often, so the main file is always complete and a
    killed server process cannot leave most of the data only in the -wal file."""
    with _lock:
        c = connect()
        try:
            busy, log, done = c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            return {"busy": busy, "wal_pages": log, "checkpointed": done}
        finally:
            c.close()


@contextmanager
def conn():
    c = connect()
    try:
        yield c
    finally:
        c.close()


@contextmanager
def tx():
    """Serializable write transaction."""
    with _lock:
        c = connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.execute("COMMIT")
        except Exception:
            try:
                c.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            c.close()


def q(sql, args=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def x(sql, args=()):
    with tx() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def migrate() -> list:
    """Apply pending migrations in order; refuse to run if an applied migration file was edited."""
    applied_now = []
    with _lock:
        c = connect()
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                         checksum TEXT NOT NULL, applied_at TEXT NOT NULL)""")
            done = {r["version"]: r["checksum"] for r in c.execute("SELECT version, checksum FROM schema_migrations")}
            for f in sorted(MIGRATIONS.glob("*.sql")):
                ver = int(f.name.split("_")[0])
                sql = f.read_text(encoding="utf-8")
                ck = hashlib.sha256(sql.encode()).hexdigest()
                if ver in done:
                    if done[ver] != ck:
                        raise RuntimeError(f"migration {f.name} was modified after being applied")
                    continue
                c.execute("BEGIN IMMEDIATE")
                try:
                    for stmt in _split(sql):
                        c.execute(stmt)
                    c.execute("INSERT INTO schema_migrations VALUES (?,?,?,?)", (ver, f.name, ck, core.now_iso()))
                    c.execute("COMMIT")
                except Exception:
                    c.execute("ROLLBACK")
                    raise
                applied_now.append(f.name)
        finally:
            c.close()
    return applied_now


def _split(sql: str):
    """Split a migration script into statements (handles CREATE TRIGGER ... END;)."""
    out, buf, in_trigger = [], [], False
    for line in sql.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        buf.append(line)
        up = s.upper()
        if up.startswith("CREATE TRIGGER"):
            in_trigger = True
        if (in_trigger and up.endswith("END;")) or (not in_trigger and s.endswith(";")):
            out.append("\n".join(buf))
            buf, in_trigger = [], False
    if buf:
        out.append("\n".join(buf))
    return out


def schema_version() -> int:
    r = q1("SELECT MAX(version) v FROM schema_migrations")
    return r["v"] if r else 0


# ------------------------------------------------------------------ settings
_cache = {"t": 0.0, "v": None, "path": None}


def get_setting(key):
    import time as _t
    if _cache["v"] is None or _t.monotonic() - _cache["t"] > 2.0 or _cache["path"] != str(path()):
        _cache["v"] = all_settings()
        _cache["t"] = _t.monotonic()
        _cache["path"] = str(path())
    return _cache["v"].get(key)


def all_settings() -> dict:
    out = dict(core.DEFAULT_SETTINGS)
    for r in q("SELECT key, value FROM settings"):
        out[r["key"]] = json.loads(r["value"])
    return out


def put_setting(key, value, by):
    x("INSERT INTO settings(key,value,updated_at,updated_by) VALUES(?,?,?,?) "
      "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at, updated_by=excluded.updated_by",
      (key, json.dumps(value), core.now_iso(), by))
    _cache["v"] = None
