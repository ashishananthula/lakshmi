"""Sign in with Google (OpenID Connect, authorization-code flow with PKCE).

Only users an admin has linked to a Google email can sign in this way - a Google account alone never creates a user.
The ID token's RS256 signature is verified against Google's published keys, together with issuer, audience, expiry,
nonce and email_verified. Configuration (Security Center, or environment):
  client ID      setting `google_client_id`        or env ASTRA_GOOGLE_CLIENT_ID
  client secret  credential vault google/client_secret or env ASTRA_GOOGLE_CLIENT_SECRET
Authorised redirect URI to register in Google Cloud: <terminal URL>/api/auth/google/callback
"""
import base64, hashlib, json, os, secrets, time
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from . import audit, core, db, security as S

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
_jwks = {"t": 0.0, "keys": {}}


def client_id():
    return os.environ.get("ASTRA_GOOGLE_CLIENT_ID") or db.get_setting("google_client_id") or None


def client_secret():
    return os.environ.get("ASTRA_GOOGLE_CLIENT_SECRET") or S._credential_secret("google", "client_secret")


def validate_client_id(v):
    import re
    if v and not re.fullmatch(r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", str(v).strip()):
        raise S.AuthError(400, "bad_client_id", "That is not a Google OAuth Client ID. It looks like "
                          "123456789012-abc123def456.apps.googleusercontent.com (Google Cloud Console > Credentials > OAuth 2.0 Client IDs)")


def validate_client_secret(v):
    if not str(v).startswith("GOCSPX-"):
        raise S.AuthError(400, "bad_client_secret", "That is not a Google OAuth client secret (they start with GOCSPX-). "
                          "Never paste your Lakshmi password here.")


def configured() -> dict:
    cid, sec = client_id(), client_secret()
    return {"enabled": bool(cid and sec), "client_id_set": bool(cid), "client_secret_set": bool(sec)}


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def start(redirect_uri: str, ip: str) -> str:
    if not configured()["enabled"]:
        raise S.AuthError(503, "google_not_configured", "Google sign-in is not configured yet (Security Center → Google sign-in)")
    if not S.ip_allowed(ip):
        raise S.AuthError(403, "ip_blocked", "Access from this IP address is not allowed")
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    db.x("DELETE FROM oauth_states WHERE created_at<?", ((core.now() - timedelta(minutes=10)).isoformat(),))
    db.x("INSERT INTO oauth_states(state,nonce,code_verifier,redirect_uri,created_at,ip) VALUES(?,?,?,?,?,?)",
         (state, nonce, verifier, redirect_uri, core.now().isoformat(), ip))
    q = {"client_id": client_id(), "redirect_uri": redirect_uri, "response_type": "code", "scope": "openid email profile",
         "state": state, "nonce": nonce, "code_challenge": _b64u(hashlib.sha256(verifier.encode()).digest()),
         "code_challenge_method": "S256", "prompt": "select_account"}
    return f"{AUTH_URL}?{urlencode(q)}"


def _keys(force=False):
    if force or time.time() - _jwks["t"] > 3600 or not _jwks["keys"]:
        r = httpx.get(JWKS_URL, timeout=10)
        r.raise_for_status()
        _jwks["keys"] = {k["kid"]: k for k in r.json()["keys"]}
        _jwks["t"] = time.time()
    return _jwks["keys"]


def verify_id_token(tok: str, nonce: str, keys_fn=_keys) -> dict:
    try:
        h, p, s = tok.split(".")
        hdr = json.loads(_unb64(h))
        if hdr.get("alg") != "RS256":
            raise ValueError("unexpected alg")
        keys = keys_fn()
        if hdr["kid"] not in keys:
            keys = keys_fn(force=True)
        k = keys[hdr["kid"]]
        pub = rsa.RSAPublicNumbers(int.from_bytes(_unb64(k["e"]), "big"), int.from_bytes(_unb64(k["n"]), "big")).public_key()
        pub.verify(_unb64(s), f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())
        c = json.loads(_unb64(p))
    except Exception as e:
        raise S.AuthError(401, "bad_id_token", f"Google token could not be verified ({type(e).__name__})")
    now = time.time()
    if c.get("iss") not in ISSUERS or c.get("aud") != client_id():
        raise S.AuthError(401, "bad_id_token", "Google token issuer/audience mismatch")
    if c.get("exp", 0) < now - 60 or c.get("iat", now) > now + 300:
        raise S.AuthError(401, "bad_id_token", "Google token expired")
    if c.get("nonce") != nonce:
        raise S.AuthError(401, "bad_id_token", "Google token nonce mismatch")
    if not c.get("email_verified") or not c.get("email"):
        raise S.AuthError(401, "email_unverified", "Google account email is not verified")
    return c


def callback(code: str, state: str, ip: str, ua: str, exchange=None, keys_fn=_keys) -> dict:
    st = db.q1("SELECT * FROM oauth_states WHERE state=?", (state or "",))
    db.x("DELETE FROM oauth_states WHERE state=?", (state or "",))          # one-time use
    if not st or st["created_at"] < (core.now() - timedelta(minutes=10)).isoformat():
        S.event("google_login_failed", "warning", ip=ip, reason="bad_or_expired_state")
        raise S.AuthError(400, "bad_state", "Sign-in request expired, try again")
    if exchange is None:
        r = httpx.post(TOKEN_URL, data={"code": code, "client_id": client_id(), "client_secret": client_secret(),
                                        "redirect_uri": st["redirect_uri"], "grant_type": "authorization_code",
                                        "code_verifier": st["code_verifier"]}, timeout=15)
        if r.status_code != 200:
            S.event("google_login_failed", "warning", ip=ip, reason="token_exchange", status=r.status_code)
            raise S.AuthError(401, "google_exchange_failed", "Google did not accept the sign-in code")
        tok = r.json().get("id_token")
    else:
        tok = exchange(code, st)
    c = verify_id_token(tok, st["nonce"], keys_fn)
    email = c["email"].lower()
    u = db.q1("SELECT * FROM users WHERE email=?", (email,))
    if not u:
        S.event("google_login_unlinked", "warning", ip=ip, email=email)
        raise S.AuthError(403, "not_linked", f"{email} is not linked to any Lakshmi user. Ask an admin to link it.")
    if u["disabled"]:
        S.event("login_disabled_account", "warning", u["id"], u["username"], ip, via="google")
        raise S.AuthError(403, "disabled", "Account disabled")
    if u["locked_until"] and u["locked_until"] > core.now().isoformat(timespec="seconds"):
        raise S.AuthError(423, "locked", "Account temporarily locked")
    flags = S._suspicious(u, ip)
    db.x("UPDATE users SET failed_count=0, last_login_at=?, last_login_ip=? WHERE id=?", (core.now().isoformat(timespec="seconds"), ip, u["id"]))
    for f in flags:
        S.event("suspicious_login", "high", u["id"], u["username"], ip, flag=f, via="google")
    S.event("login_success", "info", u["id"], u["username"], ip, via="google", email=email)
    audit.log(u["username"], "auth.login", "user", u["id"], {"ip": ip, "via": "google", "email": email, "flags": flags})
    out = S._new_session(u, ip, ua)
    out["must_change_password"] = False
    return out


def link_email(uid: int, email: str, by: S.Principal):
    email = (email or "").strip().lower() or None
    if email and ("@" not in email or len(email) > 254):
        raise S.AuthError(400, "bad_email", "Not a valid email address")
    if email and db.q1("SELECT id FROM users WHERE email=? AND id<>?", (email, uid)):
        raise S.AuthError(409, "email_in_use", "That email is linked to another user")
    db.x("UPDATE users SET email=? WHERE id=?", (email, uid))
    audit.log(by.username, "user.google_link" if email else "user.google_unlink", "user", uid, {"email": email})
