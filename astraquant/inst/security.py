"""Module 1 - authentication, RBAC, MFA, sessions, lockout, rate limiting, IP allow-list, credential vault,
suspicious-access detection. Everything is enforced server side; the browser only ever holds a short-lived
access token in memory and an httpOnly refresh cookie.
"""
import base64, hashlib, hmac, ipaddress, json, os, re, secrets, struct, threading, time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import quote

from . import audit, core, db, secrets_mgr
from .. import config as _cfg

_ROOT = _cfg.ROOT.resolve()

# ------------------------------------------------------------------ roles & permissions
PERMS = {
    "view": "Read dashboards and analytics",
    "research": "Run backtests, simulations, shadow trading, write the research journal",
    "trade": "Run paper trade cycles and submit paper orders",
    "risk_manage": "Request risk-limit changes, run stress tests",
    "kill_switch": "Activate the emergency kill switch",
    "approve": "Approve or reject governance requests (four-eyes)",
    "model_manage": "Register, promote and roll back model versions (via approval)",
    "data_override": "Request data-quality overrides",
    "audit_view": "Read and export audit / compliance records",
    "security_admin": "Manage users, roles, sessions, IP allow-list and settings",
    "credentials_manage": "Store and rotate broker API credentials (never readable back)",
}
ROLES = {
    "super_admin": ("Super Admin", set(PERMS)),
    "portfolio_manager": ("Portfolio Manager", {"view", "research", "trade", "risk_manage", "kill_switch", "approve",
                                                "model_manage", "data_override", "audit_view"}),
    "quant_researcher": ("Quantitative Researcher", {"view", "research", "model_manage"}),
    "trader": ("Trader", {"view", "trade", "kill_switch"}),
    "analyst": ("Analyst", {"view", "research", "audit_view"}),
    "viewer": ("Read-Only Viewer", {"view"}),
}


class AuthError(Exception):
    def __init__(self, status, code, msg, **extra):
        super().__init__(msg)
        self.status, self.code, self.msg, self.extra = status, code, msg, extra


@dataclass
class Principal:
    user_id: int
    username: str
    role: str
    sid: str
    perms: set = field(default_factory=set)
    ip: str = None

    def can(self, perm):
        return perm in self.perms

    def public(self):
        return {"id": self.user_id, "username": self.username, "role": self.role, "role_name": ROLES[self.role][0],
                "permissions": sorted(self.perms)}


SYSTEM = Principal(0, "system", "super_admin", "-", set(PERMS))


# ------------------------------------------------------------------ passwords
def _iters():
    return int(os.environ.get("ASTRA_PBKDF2_ITER", "310000"))


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    it = _iters()
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, it)
    return f"pbkdf2_sha256${it}${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), base64.b64decode(salt), int(it))
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


def check_policy(pw: str):
    problems = []
    if len(pw) < 12: problems.append("at least 12 characters")
    if not re.search(r"[A-Z]", pw): problems.append("an upper-case letter")
    if not re.search(r"[a-z]", pw): problems.append("a lower-case letter")
    if not re.search(r"\d", pw): problems.append("a digit")
    if not re.search(r"[^A-Za-z0-9]", pw): problems.append("a symbol")
    if problems:
        raise AuthError(400, "weak_password", "Password needs " + ", ".join(problems))


def _dummy_verify():
    hashlib.pbkdf2_hmac("sha256", b"x", b"saltsaltsaltsalt", _iters())   # equalise timing for unknown users


# ------------------------------------------------------------------ JWT (HS256)
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def jwt_encode(claims: dict) -> str:
    h = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(secrets_mgr.derive("jwt"), f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{_b64(sig)}"


def jwt_decode(tok: str) -> dict:
    try:
        h, p, s = tok.split(".")
        hdr = json.loads(_unb64(h))
        if hdr.get("alg") != "HS256":
            raise ValueError("alg")
        exp_sig = hmac.new(secrets_mgr.derive("jwt"), f"{h}.{p}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(exp_sig, _unb64(s)):
            raise ValueError("signature")
        c = json.loads(_unb64(p))
    except Exception:
        raise AuthError(401, "invalid_token", "Invalid token")
    if c.get("exp", 0) < time.time():
        raise AuthError(401, "token_expired", "Token expired")
    return c


# ------------------------------------------------------------------ TOTP (RFC 6238)
_used_otp = {}


def totp(secret_b32: str, t: float = None, step=30, digits=6) -> str:
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    ctr = int((t or time.time()) // step)
    hm = hmac.new(key, struct.pack(">Q", ctr), hashlib.sha1).digest()
    o = hm[-1] & 0x0F
    code = (struct.unpack(">I", hm[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp_ok(secret_b32: str, code: str, user_id: int) -> bool:
    if not code or not code.isdigit():
        return False
    now = time.time()
    for k in (-1, 0, 1):
        t = now + 30 * k
        if hmac.compare_digest(totp(secret_b32, t), code):
            ctr = int(t // 30)
            if _used_otp.get(user_id, -1) >= ctr:      # replay protection
                return False
            _used_otp[user_id] = ctr
            return True
    return False


# ------------------------------------------------------------------ rate limiting (sliding window, in-process)
class RateLimiter:
    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self):
        with self.lock:
            self.hits.clear()


limiter = RateLimiter()


# ------------------------------------------------------------------ security events
def event(kind, severity="info", user_id=None, username=None, ip=None, **detail):
    db.x("INSERT INTO security_events(ts,user_id,username,ip,kind,severity,detail) VALUES(?,?,?,?,?,?,?)",
         (core.now_iso(), user_id, username, ip, kind, severity, core.dumps(detail)))


# ------------------------------------------------------------------ IP allow-list
def ip_allowed(ip: str) -> bool:
    if not db.get_setting("ip_whitelist_enabled"):
        return True
    try:
        a = ipaddress.ip_address(ip or "127.0.0.1")
    except ValueError:
        return False
    if a.is_loopback:
        return True                       # never lock the operator out of the local console
    return any(a in ipaddress.ip_network(r["cidr"], strict=False) for r in db.q("SELECT cidr FROM ip_whitelist"))


# ------------------------------------------------------------------ users
def bootstrap_admin() -> bool:
    """Create the first Super Admin with a random password written to <data_dir>/secrets/initial_admin.txt."""
    if db.q1("SELECT COUNT(*) n FROM users")["n"]:
        return False
    preset = os.environ.get("ASTRA_ADMIN_PASSWORD")      # hosted deploys: the operator sets the password, no file to read
    if preset:
        check_policy(preset)
        db.x("INSERT INTO users(username,pw_hash,role,must_change_pw,created_at) VALUES(?,?,?,?,?)",
             ("admin", hash_password(preset), "super_admin", 0, core.now_iso()))
        audit.log("system", "user.bootstrap_admin", "user", "admin", {"note": "initial super admin created from ASTRA_ADMIN_PASSWORD"})
        return True
    pw = secrets.token_urlsafe(12) + "aA1!"
    db.x("INSERT INTO users(username,pw_hash,role,must_change_pw,created_at) VALUES(?,?,?,?,?)",
         ("admin", hash_password(pw), "super_admin", 1, core.now_iso()))
    f = core.data_dir() / "secrets" / "initial_admin.txt"
    f.write_text(f"username: admin\npassword: {pw}\n(change it at first login; delete this file afterwards)\n")
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    audit.log("system", "user.bootstrap_admin", "user", "admin", {"note": "initial super admin created"})
    return True


def create_user(username, password, role, by: Principal, must_change=True):
    if role not in ROLES:
        raise AuthError(400, "bad_role", "Unknown role")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username or ""):
        raise AuthError(400, "bad_username", "Username must be 3-32 letters, digits, . _ -")
    check_policy(password)
    if db.q1("SELECT id FROM users WHERE username=?", (username,)):
        raise AuthError(409, "exists", "User already exists")
    uid = db.x("INSERT INTO users(username,pw_hash,role,must_change_pw,created_at) VALUES(?,?,?,?,?)",
               (username, hash_password(password), role, 1 if must_change else 0, core.now_iso()))
    audit.log(by.username, "user.create", "user", uid, {"username": username, "role": role})
    return uid


def list_users():
    rows = db.q("SELECT id,username,email,role,mfa_enabled,failed_count,locked_until,must_change_pw,disabled,created_at,"
                "last_login_at,last_login_ip FROM users ORDER BY id")
    for r in rows:
        r["role_name"] = ROLES.get(r["role"], (r["role"],))[0]
    return rows


def update_user(uid: int, by: Principal, role=None, disabled=None, unlock=False):
    u = db.q1("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise AuthError(404, "not_found", "No such user")
    if role is not None:
        if role not in ROLES:
            raise AuthError(400, "bad_role", "Unknown role")
        if u["role"] == "super_admin" and role != "super_admin" and _admins() <= 1:
            raise AuthError(400, "last_admin", "Cannot demote the last Super Admin")
        db.x("UPDATE users SET role=? WHERE id=?", (role, uid))
        revoke_user_sessions(uid, "role changed", by)
    if disabled is not None:
        if disabled and u["role"] == "super_admin" and _admins() <= 1:
            raise AuthError(400, "last_admin", "Cannot disable the last Super Admin")
        db.x("UPDATE users SET disabled=? WHERE id=?", (1 if disabled else 0, uid))
        if disabled:
            revoke_user_sessions(uid, "account disabled", by)
    if unlock:
        db.x("UPDATE users SET failed_count=0, locked_until=NULL WHERE id=?", (uid,))
    audit.log(by.username, "user.update", "user", uid, {"role": role, "disabled": disabled, "unlock": unlock})


def _admins():
    return db.q1("SELECT COUNT(*) n FROM users WHERE role='super_admin' AND disabled=0")["n"]


def change_password(p: Principal, old, new):
    u = db.q1("SELECT * FROM users WHERE id=?", (p.user_id,))
    if not verify_password(old, u["pw_hash"]):
        event("password_change_failed", "warning", p.user_id, p.username, p.ip)
        raise AuthError(400, "bad_password", "Current password is wrong")
    if old == new:
        raise AuthError(400, "same_password", "New password must differ")
    check_policy(new)
    db.x("UPDATE users SET pw_hash=?, must_change_pw=0 WHERE id=?", (hash_password(new), p.user_id))
    revoke_user_sessions(p.user_id, "password changed", p, keep=p.sid)
    event("password_changed", "info", p.user_id, p.username, p.ip)
    audit.log(p.username, "user.password_change", "user", p.user_id)


# ------------------------------------------------------------------ MFA
def mfa_begin(p: Principal) -> dict:
    s = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    db.x("UPDATE users SET mfa_secret_enc=?, mfa_enabled=0 WHERE id=?", (secrets_mgr.encrypt(s), p.user_id))
    uri = f"otpauth://totp/Lakshmi:{quote(p.username)}?secret={s}&issuer=Lakshmi&digits=6&period=30"
    audit.log(p.username, "mfa.enroll_started", "user", p.user_id)
    return {"secret": s, "otpauth_uri": uri}           # shown once, to the account owner only


def mfa_confirm(p: Principal, code: str):
    u = db.q1("SELECT mfa_secret_enc FROM users WHERE id=?", (p.user_id,))
    if not u or not u["mfa_secret_enc"]:
        raise AuthError(400, "no_enrollment", "Start MFA enrolment first")
    if not totp_ok(secrets_mgr.decrypt(u["mfa_secret_enc"]), code, p.user_id):
        raise AuthError(400, "bad_otp", "Code did not match")
    db.x("UPDATE users SET mfa_enabled=1 WHERE id=?", (p.user_id,))
    event("mfa_enabled", "info", p.user_id, p.username, p.ip)
    audit.log(p.username, "mfa.enabled", "user", p.user_id)


def mfa_disable(uid: int, by: Principal):
    db.x("UPDATE users SET mfa_enabled=0, mfa_secret_enc=NULL WHERE id=?", (uid,))
    event("mfa_disabled", "warning", uid, None, by.ip, by=by.username)
    audit.log(by.username, "mfa.disabled", "user", uid)


# ------------------------------------------------------------------ login / sessions
def _ts(delta: timedelta = timedelta()):
    return (core.now() + delta).isoformat(timespec="seconds")


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _suspicious(u, ip):
    """Heuristics on recent history: new IP for this user; several usernames tried from one IP."""
    flags = []
    if u and u["last_login_ip"] and ip and ip != u["last_login_ip"]:
        seen = db.q1("SELECT COUNT(*) n FROM security_events WHERE user_id=? AND kind='login_success' AND ip=?", (u["id"], ip))["n"]
        if not seen:
            flags.append("new_ip_for_user")
    since = _ts(timedelta(minutes=-10))
    users = db.q1("SELECT COUNT(DISTINCT username) n FROM security_events WHERE ip=? AND kind='login_failed' AND ts>=?", (ip, since))["n"]
    if users >= 3:
        flags.append("many_usernames_from_ip")
    return flags


def login(username: str, password: str, otp: str = None, ip: str = None, ua: str = None, pin: str = None) -> dict:
    if not limiter.allow(f"login:{ip}", int(db.get_setting("rate_limit_login_per_min"))):
        event("login_rate_limited", "warning", username=username, ip=ip)
        raise AuthError(429, "rate_limited", "Too many login attempts, wait a minute")
    if not ip_allowed(ip):
        event("ip_blocked", "high", username=username, ip=ip, where="login")
        raise AuthError(403, "ip_blocked", "Access from this IP address is not allowed")
    u = db.q1("SELECT * FROM users WHERE username=?", (username or "",))
    if not u:
        _dummy_verify()
        event("login_failed", "warning", username=username, ip=ip, reason="unknown_user")
        _post_fail_checks(None, username, ip)
        raise AuthError(401, "bad_credentials", "Invalid username or password")
    if u["disabled"]:
        event("login_disabled_account", "warning", u["id"], username, ip)
        raise AuthError(403, "disabled", "Account disabled")
    if u["locked_until"] and u["locked_until"] > _ts():
        event("login_while_locked", "warning", u["id"], username, ip)
        raise AuthError(423, "locked", "Account temporarily locked after repeated failures", locked_until=u["locked_until"])
    if not verify_password(password or "", u["pw_hash"]):
        n = u["failed_count"] + 1
        thr = int(db.get_setting("lockout_threshold"))
        locked = _ts(timedelta(minutes=int(db.get_setting("lockout_minutes")))) if n >= thr else None
        db.x("UPDATE users SET failed_count=?, locked_until=COALESCE(?, locked_until) WHERE id=?", (n, locked, u["id"]))
        event("login_failed", "warning", u["id"], username, ip, reason="bad_password", failures=n)
        if locked:
            event("account_locked", "high", u["id"], username, ip, failures=n, until=locked)
            audit.log("system", "user.locked", "user", u["id"], {"failures": n, "until": locked})
        _post_fail_checks(u, username, ip)
        raise AuthError(401, "bad_credentials", "Invalid username or password")
    if u["mfa_enabled"]:
        if not otp:
            raise AuthError(401, "mfa_required", "Enter the 6-digit code from your authenticator app", mfa_required=True)
        if not totp_ok(secrets_mgr.decrypt(u["mfa_secret_enc"]), otp, u["id"]):
            db.x("UPDATE users SET failed_count=failed_count+1 WHERE id=?", (u["id"],))
            event("mfa_failed", "warning", u["id"], username, ip)
            raise AuthError(401, "bad_otp", "Invalid authentication code", mfa_required=True)
    elif u["pin_hash"]:                    # second step when no authenticator app is enrolled
        if not pin:
            raise AuthError(401, "pin_required", "Enter your 6-digit PIN", pin_required=True)
        if not verify_password(pin, u["pin_hash"]):
            n = u["failed_count"] + 1
            locked = _ts(timedelta(minutes=int(db.get_setting("lockout_minutes")))) if n >= int(db.get_setting("lockout_threshold")) else None
            db.x("UPDATE users SET failed_count=?, locked_until=COALESCE(?, locked_until) WHERE id=?", (n, locked, u["id"]))
            event("pin_failed", "warning", u["id"], username, ip, failures=n)
            raise AuthError(401, "bad_pin", "Incorrect PIN", pin_required=True)
    flags = _suspicious(u, ip)
    db.x("UPDATE users SET failed_count=0, locked_until=NULL, last_login_at=?, last_login_ip=? WHERE id=?", (_ts(), ip, u["id"]))
    for f in flags:
        event("suspicious_login", "high", u["id"], username, ip, flag=f)
    event("login_success", "info", u["id"], username, ip, mfa=bool(u["mfa_enabled"]))
    audit.log(username, "auth.login", "user", u["id"], {"ip": ip, "mfa": bool(u["mfa_enabled"]), "flags": flags})
    return _new_session(u, ip, ua)


def _post_fail_checks(u, username, ip):
    since = _ts(timedelta(minutes=-10))
    n = db.q1("SELECT COUNT(*) n FROM security_events WHERE ip=? AND kind='login_failed' AND ts>=?", (ip, since))["n"]
    if n in (5, 10, 20):
        event("brute_force_suspected", "high", None, username, ip, failures_10min=n)
    if "many_usernames_from_ip" in _suspicious(None, ip) and n in (3, 6):
        event("credential_stuffing_suspected", "high", None, username, ip)


def _new_session(u, ip, ua):
    sid = secrets.token_urlsafe(16)
    refresh = secrets.token_urlsafe(32)
    hours = int(db.get_setting("session_absolute_hours"))
    db.x("INSERT INTO sessions(id,user_id,refresh_hash,created_at,expires_at,last_seen,ip,user_agent) VALUES(?,?,?,?,?,?,?,?)",
         (sid, u["id"], _sha(refresh), _ts(), _ts(timedelta(hours=hours)), _ts(), ip, (ua or "")[:200]))
    return {"access_token": _access(u, sid), "refresh_token": refresh, "session_id": sid,
            "expires_in": 60 * int(db.get_setting("access_token_minutes")), "must_change_password": bool(u["must_change_pw"]),
            "user": {"id": u["id"], "username": u["username"], "role": u["role"], "role_name": ROLES[u["role"]][0],
                     "permissions": sorted(ROLES[u["role"]][1])}}


def no_login() -> bool:
    """ASTRA_NO_LOGIN=1 (current default) opens the terminal without a sign-in page: every visitor is signed in as the
    first super admin. Set ASTRA_NO_LOGIN=0 to bring back passwords, PIN, MFA and Google sign-in. Local use only."""
    return os.environ.get("ASTRA_NO_LOGIN", "1") == "1"


def auto_session(ip=None, ua=None) -> dict:
    u = db.q1("SELECT * FROM users WHERE role='super_admin' AND disabled=0 ORDER BY id LIMIT 1")
    if not u:
        raise AuthError(401, "no_admin", "No administrator account exists")
    out = _new_session(u, ip, ua)
    out["must_change_password"] = False
    out["no_login"] = True
    event("auto_login", "info", u["id"], u["username"], ip, mode="ASTRA_NO_LOGIN")
    return out


def _access(u, sid):
    t = int(time.time())
    return jwt_encode({"sub": u["id"], "usr": u["username"], "role": u["role"], "sid": sid, "iat": t,
                       "exp": t + 60 * int(db.get_setting("access_token_minutes")), "jti": secrets.token_hex(8), "typ": "access"})


def refresh(refresh_token: str, ip=None, ua=None) -> dict:
    if not refresh_token:
        raise AuthError(401, "no_refresh", "Not signed in")
    h = _sha(refresh_token)
    s = db.q1("SELECT * FROM sessions WHERE refresh_hash=?", (h,))
    if not s:
        reused = db.q1("SELECT * FROM sessions WHERE prev_refresh_hash=?", (h,))
        if reused and not reused["revoked_at"]:
            db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE id=?", (_ts(), "refresh token reuse detected", reused["id"]))
            event("refresh_token_reuse", "high", reused["user_id"], None, ip, session=reused["id"])
            audit.log("system", "session.revoked", "session", reused["id"], {"reason": "refresh token reuse"})
        raise AuthError(401, "invalid_refresh", "Session expired, sign in again")
    _check_session(s)
    u = db.q1("SELECT * FROM users WHERE id=?", (s["user_id"],))
    if not u or u["disabled"]:
        raise AuthError(401, "invalid_refresh", "Session expired, sign in again")
    new = secrets.token_urlsafe(32)
    db.x("UPDATE sessions SET refresh_hash=?, prev_refresh_hash=?, last_seen=? WHERE id=?", (_sha(new), h, _ts(), s["id"]))
    out = _new_payload(u, s["id"])
    out["refresh_token"] = new
    return out


def _new_payload(u, sid):
    return {"access_token": _access(u, sid), "session_id": sid, "expires_in": 60 * int(db.get_setting("access_token_minutes")),
            "must_change_password": bool(u["must_change_pw"]),
            "user": {"id": u["id"], "username": u["username"], "role": u["role"], "role_name": ROLES[u["role"]][0],
                     "permissions": sorted(ROLES[u["role"]][1])}}


def _check_session(s):
    if s["revoked_at"]:
        raise AuthError(401, "session_revoked", "Session was revoked")
    if s["expires_at"] < _ts():
        raise AuthError(401, "session_expired", "Session expired")
    idle = int(db.get_setting("session_idle_minutes"))
    if s["last_seen"] < _ts(timedelta(minutes=-idle)):
        db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE id=?", (_ts(), "idle timeout", s["id"]))
        raise AuthError(401, "session_idle", "Session timed out")


_touch = {}


def authenticate(token: str, ip: str = None) -> Principal:
    if not token:
        raise AuthError(401, "no_token", "Authentication required")
    c = jwt_decode(token)
    if c.get("typ") != "access":
        raise AuthError(401, "invalid_token", "Invalid token")
    s = db.q1("SELECT * FROM sessions WHERE id=?", (c["sid"],))
    if not s:
        raise AuthError(401, "session_revoked", "Session was revoked")
    _check_session(s)
    u = db.q1("SELECT id,username,role,disabled FROM users WHERE id=?", (c["sub"],))
    if not u or u["disabled"]:
        raise AuthError(401, "invalid_token", "Account disabled")
    if not ip_allowed(ip):
        event("ip_blocked", "high", u["id"], u["username"], ip, where="api")
        raise AuthError(403, "ip_blocked", "Access from this IP address is not allowed")
    now = time.time()
    if now - _touch.get(s["id"], 0) > 15:
        _touch[s["id"]] = now
        db.x("UPDATE sessions SET last_seen=? WHERE id=?", (_ts(), s["id"]))
    return Principal(u["id"], u["username"], u["role"], s["id"], set(ROLES[u["role"]][1]), ip)


# ------------------------------------------------------------------ trading PIN (login step 2 + screen unlock)
_WEAK = {"123456", "654321", "000000", "111111", "121212", "123123", "112233"}


def set_pin(p: Principal, password: str, pin: str):
    u = db.q1("SELECT pw_hash FROM users WHERE id=?", (p.user_id,))
    if not verify_password(password or "", u["pw_hash"]):
        event("pin_change_failed", "warning", p.user_id, p.username, p.ip)
        raise AuthError(400, "bad_password", "Current password is wrong")
    if not (pin or "").isdigit() or len(pin) != 6:
        raise AuthError(400, "bad_pin", "PIN must be exactly 6 digits")
    if pin in _WEAK or len(set(pin)) <= 2 or pin in "0123456789" or pin in "9876543210":
        raise AuthError(400, "weak_pin", "PIN is too easy to guess")
    db.x("UPDATE users SET pin_hash=?, pin_failed=0 WHERE id=?", (hash_password(pin), p.user_id))
    event("pin_set", "info", p.user_id, p.username, p.ip)
    audit.log(p.username, "user.pin_set", "user", p.user_id)


def remove_pin(p: Principal, password: str):
    u = db.q1("SELECT pw_hash FROM users WHERE id=?", (p.user_id,))
    if not verify_password(password or "", u["pw_hash"]):
        raise AuthError(400, "bad_password", "Current password is wrong")
    db.x("UPDATE users SET pin_hash=NULL, pin_failed=0 WHERE id=?", (p.user_id,))
    audit.log(p.username, "user.pin_removed", "user", p.user_id)


def unlock(p: Principal, pin: str = None, password: str = None) -> bool:
    """Unlock a locked screen. Five wrong attempts end the session."""
    if not limiter.allow(f"unlock:{p.sid}", 10):
        raise AuthError(429, "rate_limited", "Too many attempts")
    u = db.q1("SELECT pw_hash, pin_hash, pin_failed FROM users WHERE id=?", (p.user_id,))
    ok = verify_password(pin or "", u["pin_hash"]) if (u["pin_hash"] and pin) else verify_password(password or "", u["pw_hash"])
    if ok:
        db.x("UPDATE users SET pin_failed=0 WHERE id=?", (p.user_id,))
        return True
    n = u["pin_failed"] + 1
    db.x("UPDATE users SET pin_failed=? WHERE id=?", (n, p.user_id))
    event("unlock_failed", "warning", p.user_id, p.username, p.ip, failures=n)
    if n >= 5:
        db.x("UPDATE users SET pin_failed=0 WHERE id=?", (p.user_id,))
        db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE id=?", (_ts(), "too many unlock attempts", p.sid))
        event("session_revoked", "high", p.user_id, p.username, p.ip, reason="unlock attempts")
        raise AuthError(401, "session_revoked", "Too many wrong attempts - signed out")
    raise AuthError(400, "bad_pin", f"Incorrect {'PIN' if u['pin_hash'] else 'password'} ({5 - n} attempts left)")


def logout_all(p: Principal):
    db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE user_id=? AND revoked_at IS NULL", (_ts(), "logout from all devices", p.user_id))
    event("logout_all", "info", p.user_id, p.username, p.ip)
    audit.log(p.username, "auth.logout_all", "user", p.user_id)


def last_logins(uid: int, n=5):
    return db.q("SELECT ts, ip, detail FROM security_events WHERE user_id=? AND kind='login_success' ORDER BY id DESC LIMIT ?", (uid, n))


def logout(p: Principal):
    db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE id=? AND revoked_at IS NULL", (_ts(), "logout", p.sid))
    audit.log(p.username, "auth.logout", "session", p.sid)


def revoke_session(sid: str, by: Principal, reason="revoked by user"):
    s = db.q1("SELECT * FROM sessions WHERE id=?", (sid,))
    if not s:
        raise AuthError(404, "not_found", "No such session")
    if s["user_id"] != by.user_id and not by.can("security_admin"):
        event("forbidden", "warning", by.user_id, by.username, by.ip, action="revoke_session", target=sid)
        raise AuthError(403, "forbidden", "Not allowed")
    db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE id=? AND revoked_at IS NULL", (_ts(), reason, sid))
    event("session_revoked", "info", s["user_id"], None, by.ip, by=by.username, session=sid)
    audit.log(by.username, "session.revoke", "session", sid, {"reason": reason})


def revoke_user_sessions(uid, reason, by: Principal, keep=None):
    db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE user_id=? AND revoked_at IS NULL AND id IS NOT ?",
         (_ts(), reason, uid, keep))
    audit.log(by.username, "session.revoke_all", "user", uid, {"reason": reason})


def sessions(user_id=None, active_only=True):
    w = ["1=1"]; a = []
    if user_id is not None:
        w.append("s.user_id=?"); a.append(user_id)
    if active_only:
        w.append("s.revoked_at IS NULL AND s.expires_at>?"); a.append(_ts())
    return db.q(f"SELECT s.id,s.user_id,u.username,s.created_at,s.expires_at,s.last_seen,s.ip,s.user_agent,s.revoked_at,s.revoke_reason "
                f"FROM sessions s JOIN users u ON u.id=s.user_id WHERE {' AND '.join(w)} ORDER BY s.last_seen DESC LIMIT 200", a)


# ------------------------------------------------------------------ credential vault
def store_credential(provider, name, secret, by: Principal):
    if not secret or len(secret) < 4:
        raise AuthError(400, "bad_secret", "Secret too short")
    enc, m = secrets_mgr.encrypt(secret), secrets_mgr.mask(secret)
    ex = db.q1("SELECT id FROM credentials WHERE provider=? AND name=?", (provider, name))
    if ex:
        db.x("UPDATE credentials SET secret_enc=?, masked=?, rotated_at=? WHERE id=?", (enc, m, core.now_iso(), ex["id"]))
        cid, act = ex["id"], "credential.rotate"
    else:
        cid = db.x("INSERT INTO credentials(owner_user_id,name,provider,secret_enc,masked,created_at) VALUES(?,?,?,?,?,?)",
                   (by.user_id, name, provider, enc, m, core.now_iso()))
        act = "credential.store"
    audit.log(by.username, act, "credential", cid, {"provider": provider, "name": name})
    return cid


def list_credentials():
    return db.q("SELECT c.id,c.provider,c.name,c.masked,c.created_at,c.rotated_at,u.username owner FROM credentials c "
                "LEFT JOIN users u ON u.id=c.owner_user_id ORDER BY c.id")


def delete_credential(cid, by: Principal):
    db.x("DELETE FROM credentials WHERE id=?", (cid,))
    audit.log(by.username, "credential.delete", "credential", cid)


def _credential_secret(provider, name) -> str:
    """Server-side use only (broker adapters). Never exposed through any endpoint."""
    r = db.q1("SELECT secret_enc FROM credentials WHERE provider=? AND name=?", (provider, name))
    return secrets_mgr.decrypt(r["secret_enc"]) if r else None


# ------------------------------------------------------------------ overview for the Security Center
def overview(p: Principal):
    since = _ts(timedelta(days=-7))
    admin = p.can("security_admin")
    uw, ua = ("", []) if admin else (" AND user_id=?", [p.user_id])
    ev = db.q(f"SELECT * FROM security_events WHERE ts>=?{uw} ORDER BY id DESC LIMIT 300", [since] + ua)
    for e in ev:
        e["detail"] = json.loads(e["detail"] or "{}")
    me = db.q1("SELECT mfa_enabled, must_change_pw, last_login_at, last_login_ip FROM users WHERE id=?", (p.user_id,))
    checks = [
        {"check": "Multi-factor authentication", "ok": bool(me["mfa_enabled"])},
        {"check": "Password changed from initial", "ok": not me["must_change_pw"]},
        {"check": "Secrets stored outside the project folder", "ok": not str(core.data_dir().resolve()).lower().startswith(str(_ROOT).lower())},
        {"check": "Audit chain intact", "ok": audit.verify()["ok"]},
        {"check": "IP allow-list enabled", "ok": bool(db.get_setting("ip_whitelist_enabled"))},
    ]
    return {
        "me": p.public(), "status": checks, "sessions": sessions(None if admin else p.user_id),
        "logins": [e for e in ev if e["kind"] in ("login_success", "login_failed", "mfa_failed", "login_while_locked")][:100],
        "failed_24h": sum(1 for e in ev if e["kind"] in ("login_failed", "mfa_failed") and e["ts"] >= _ts(timedelta(days=-1))),
        "alerts": [e for e in ev if e["severity"] == "high"][:100],
        "access": db.q(f"SELECT ts,username,method,path,status,ms,ip FROM api_access WHERE ts>=?{uw} ORDER BY id DESC LIMIT 200",
                       [since] + ua),
        "roles": {k: {"name": v[0], "permissions": sorted(v[1])} for k, v in ROLES.items()},
        "permissions": PERMS,
        "users": list_users() if admin else None,
        "credentials": list_credentials() if p.can("credentials_manage") else None,
        "ip_whitelist": db.q("SELECT * FROM ip_whitelist ORDER BY id") if admin else None,
        "ip_whitelist_enabled": bool(db.get_setting("ip_whitelist_enabled")),
        "google": _google_status() if admin else None,
    }


def _google_status():
    from . import google_sso
    return {**google_sso.configured(), "client_id": google_sso.client_id() or ""}


if __name__ == "__main__":
    # Local recovery (server console only):  python -m astraquant.inst.security reset-admin
    import getpass, sys
    if sys.argv[1:] == ["reset-admin"]:
        db.migrate()
        name = input("Username to reset [admin]: ").strip() or "admin"
        pw = getpass.getpass("New password (12+ chars, upper, lower, digit, symbol): ")
        check_policy(pw)
        if not db.q1("SELECT id FROM users WHERE username=?", (name,)):
            raise SystemExit("no such user")
        db.x("UPDATE users SET pw_hash=?, failed_count=0, locked_until=NULL, disabled=0, must_change_pw=0 WHERE username=?", (hash_password(pw), name))
        db.x("UPDATE sessions SET revoked_at=?, revoke_reason=? WHERE revoked_at IS NULL AND user_id=(SELECT id FROM users WHERE username=?)", (_ts(), "password reset from console", name))
        audit.log("local-console", "user.password_reset", "user", name)
        print(f"password for {name} reset; account unlocked")
    else:
        print("usage: python -m astraquant.inst.security reset-admin")
