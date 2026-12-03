"""Test setup: an isolated data directory (database, secrets, backups) per test session, fast password hashing and
no background workers. The read-only NSE source data and model files are used as they are."""
import os, sys, tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="astraquant_test_")
os.environ["ASTRA_DATA_DIR"] = TMP
os.environ["ASTRA_PBKDF2_ITER"] = "1000"
os.environ["ASTRA_WORKERS"] = "0"
os.environ["ASTRA_NO_LOGIN"] = "0"            # tests cover the real sign-in flow
os.environ.setdefault("ASTRA_PUBLIC", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pytest
from fastapi.testclient import TestClient

PW = "Test!Passw0rd#1"
ROLES = ["portfolio_manager", "quant_researcher", "trader", "analyst", "viewer"]
DAY = 20261021


@pytest.fixture(scope="session")
def client():
    from server.app import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_pw(client):
    from astraquant.inst import core
    txt = (core.data_dir() / "secrets" / "initial_admin.txt").read_text()
    return txt.split("password: ")[1].split()[0]


def login(client, user, pw, otp=None):
    from astraquant.inst import security
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": user, "password": pw, "otp": otp})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def H(client, admin_pw):
    """Auth headers per role (admin + one user for each other role)."""
    h = {"super_admin": login(client, "admin", admin_pw)}
    for role in ROLES:
        r = client.post("/api/security/users", json={"username": f"u_{role}", "password": PW, "role": role}, headers=h["super_admin"])
        assert r.status_code in (200, 409), r.text
        h[role] = login(client, f"u_{role}", PW)
    # a second portfolio manager for four-eyes approvals
    client.post("/api/security/users", json={"username": "pm2", "password": PW, "role": "portfolio_manager"}, headers=h["super_admin"])
    h["pm2"] = login(client, "pm2", PW)
    return h


@pytest.fixture(scope="session")
def dq_ready(client, H):
    r = client.post("/api/dq/scan", headers=H["portfolio_manager"])
    assert r.status_code == 200, r.text
    return r.json()
