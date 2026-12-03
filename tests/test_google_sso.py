"""Sign in with Google: ID-token verification and the callback flow, with a locally generated RSA key standing in for
Google's signing key (no network)."""
import base64, json, time
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

CID = "test-client.apps.googleusercontent.com"


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


@pytest.fixture(scope="module")
def key():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    n = k.public_key().public_numbers()
    jwk = {"kid": "k1", "kty": "RSA", "alg": "RS256", "n": b64u(n.n.to_bytes(256, "big")), "e": b64u(n.e.to_bytes(3, "big"))}
    return k, {"k1": jwk}


def token(k, **claims):
    c = {"iss": "https://accounts.google.com", "aud": CID, "exp": time.time() + 600, "iat": time.time(), "email_verified": True}
    c.update(claims)
    h = b64u(json.dumps({"alg": "RS256", "kid": "k1"}).encode()); p = b64u(json.dumps(c).encode())
    sig = k.sign(f"{h}.{p}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{h}.{p}.{b64u(sig)}"


@pytest.fixture()
def configured(client, H, monkeypatch):
    monkeypatch.setenv("ASTRA_GOOGLE_CLIENT_ID", CID)
    monkeypatch.setenv("ASTRA_GOOGLE_CLIENT_SECRET", "test-secret")


def test_config_and_start_redirect(client, configured):
    assert client.get("/api/auth/google/config").json()["enabled"]
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 302
    u = urlparse(r.headers["location"]); q = parse_qs(u.query)
    assert u.netloc == "accounts.google.com" and q["client_id"] == [CID] and q["code_challenge_method"] == ["S256"]
    assert q["redirect_uri"][0].endswith("/api/auth/google/callback") and q["state"] and q["nonce"]


def test_id_token_checks(key, configured):
    from astraquant.inst import google_sso as G, security as S
    k, jwks = key
    kf = lambda force=False: jwks
    assert G.verify_id_token(token(k, nonce="n1", email="a@x.com"), "n1", kf)["email"] == "a@x.com"
    for bad in (token(k, nonce="n2", email="a@x.com"), token(k, nonce="n1", email="a@x.com", aud="other"),
                token(k, nonce="n1", email="a@x.com", exp=time.time() - 600), token(k, nonce="n1", email="a@x.com", email_verified=False)):
        with pytest.raises(S.AuthError):
            G.verify_id_token(bad, "n1", kf)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(S.AuthError):
        G.verify_id_token(token(other, nonce="n1", email="a@x.com"), "n1", kf)        # forged signature


def test_callback_linked_unlinked_and_replay(client, H, key, configured):
    from astraquant.inst import db, google_sso as G, security as S
    k, jwks = key
    kf = lambda force=False: jwks
    uid = db.q1("SELECT id FROM users WHERE username='u_trader'")["id"]
    assert client.put(f"/api/security/users/{uid}/email", json={"email": "Trader@Example.com"}, headers=H["super_admin"]).status_code == 200
    assert client.put(f"/api/security/users/{uid}/email", json={"email": "x"}, headers=H["trader"]).status_code == 403

    def flow(email):
        loc = client.get("/api/auth/google/start", follow_redirects=False).headers["location"]
        q = parse_qs(urlparse(loc).query)
        st, nonce = q["state"][0], q["nonce"][0]
        return st, (lambda code, row: token(k, nonce=nonce, email=email))

    st, ex = flow("trader@example.com")
    out = G.callback("code", st, "127.0.0.1", "pytest", exchange=ex, keys_fn=kf)
    assert out["user"]["username"] == "u_trader" and out["refresh_token"]
    with pytest.raises(S.AuthError) as e:                                            # state is single-use
        G.callback("code", st, "127.0.0.1", "pytest", exchange=ex, keys_fn=kf)
    assert e.value.code == "bad_state"
    st2, ex2 = flow("stranger@example.com")
    with pytest.raises(S.AuthError) as e:
        G.callback("code", st2, "127.0.0.1", "pytest", exchange=ex2, keys_fn=kf)
    assert e.value.code == "not_linked"
    assert db.q1("SELECT COUNT(*) n FROM security_events WHERE kind='google_login_unlinked'")["n"] >= 1


def test_callback_errors_redirect_to_login(client, configured):
    r = client.get("/api/auth/google/callback?error=access_denied", follow_redirects=False)
    assert r.status_code == 302 and "login_error=access_denied" in r.headers["location"]
    r = client.get("/api/auth/google/callback?code=x&state=nope", follow_redirects=False)
    assert "login_error=bad_state" in r.headers["location"]
