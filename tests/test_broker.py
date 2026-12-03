"""Broker-terminal features: market data, watchlists, account views, SL / SL-M / IOC orders, PIN login and lock screen."""
import pytest

from conftest import DAY, PW, login


def test_search_quotes_movers_candles(client, H):
    h = H["viewer"]
    s = client.get("/api/mkt/search?q=relian", headers=h).json()
    assert s and s[0]["symbol"] == "RELIANCE"
    q = client.get("/api/mkt/quotes?syms=RELIANCE,SAIL,NOPE", headers=h).json()
    assert set(q["quotes"]) == {"RELIANCE", "SAIL"} and q["asof"]
    r = q["quotes"]["SAIL"]
    assert r["low"] <= r["ltp"] <= r["high"] and r["low_52w"] <= r["ltp"] <= r["high_52w"]
    m = client.get("/api/mkt/movers", headers=h).json()
    assert m["gainers"][0]["change_pct"] >= m["losers"][0]["change_pct"]
    assert sum(m["breadth"].values()) > 400
    c = client.get("/api/mkt/candles?sym=SAIL&interval=5&days=1", headers=h).json()
    assert 70 <= len(c["x"]) <= 80 and all(lo <= hi for lo, hi in zip(c["low"], c["high"]))
    assert client.get("/api/mkt/candles?sym=SAIL&interval=7", headers=h).status_code == 400


def test_watchlists_are_per_user_and_validated(client, H):
    a = client.get("/api/watchlists", headers=H["viewer"]).json()
    assert len(a) == 5 and "RELIANCE" in a[0]["symbols"]
    r = client.put("/api/watchlists/2", json={"symbols": ["TCS", "INFY"], "name": "IT"}, headers=H["viewer"]).json()
    assert r[1]["symbols"] == ["TCS", "INFY"] and r[1]["name"] == "IT"
    assert client.get("/api/watchlists", headers=H["analyst"]).json()[1]["symbols"] == []        # other user's lists untouched
    assert client.put("/api/watchlists/2", json={"symbols": ["NOTASTOCK"]}, headers=H["viewer"]).status_code == 400
    assert client.put("/api/watchlists/9", json={"symbols": []}, headers=H["viewer"]).status_code == 400


def test_account_and_holdings(client, H):
    a = client.get("/api/account", headers=H["viewer"]).json()
    f = a["funds"]
    assert f["opening_balance"] > 0 and abs(f["available_margin"] - (f["opening_balance"] + f["realized_pnl"] + f["charges"] - f["used_margin"])) < 1e-6
    h = client.get("/api/holdings", headers=H["viewer"]).json()
    assert len(h["rows"]) == 20 and abs(h["current"] - sum(r["current"] for r in h["rows"])) < 1e-6


def test_stop_and_ioc_orders(client, H, dq_ready):
    t = H["trader"]
    bad = client.post("/api/exec/orders", json={"client_order_id": "sl-bad", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY, "order_type": "SL-M"}, headers=t)
    assert bad.status_code == 400                                                          # trigger missing
    far = client.post("/api/exec/orders", json={"client_order_id": "sl-far", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY,
                                                "order_type": "SL-M", "trigger_price": 99999}, headers=t).json()
    assert far["status"] == "CANCELLED" and "trigger" in far["reject_reason"]
    q = client.get("/api/mkt/candles?sym=SAIL&interval=1&days=60", headers=t).json()
    day = [i for i, x in enumerate(q["x"]) if x.startswith("2026-10-21")]
    hi = max(q["high"][i] for i in day)
    trig = round(hi * 0.999, 2)
    sl = client.post("/api/exec/orders", json={"client_order_id": "sl-hit", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY,
                                               "order_type": "SL-M", "trigger_price": trig}, headers=t).json()
    assert sl["status"] == "FILLED" and sl["fills"][0]["bar_time"] >= q["x"][day[0]].replace(" ", "T")
    ioc = client.post("/api/exec/orders", json={"client_order_id": "ioc-1", "symbol": "SAIL", "side": "BUY", "qty": 5, "trade_date": DAY,
                                                "order_type": "LIMIT", "limit_price": 1.0, "validity": "IOC"}, headers=t).json()
    assert ioc["filled_qty"] == 0 and ioc["validity"] == "IOC"


def test_pin_login_unlock_and_logout_all(client, H):
    from astraquant.inst import security
    h = login(client, "u_quant_researcher", PW)
    assert client.post("/api/auth/pin", json={"password": PW, "pin": "123456"}, headers=h).status_code == 400   # weak
    assert client.post("/api/auth/pin", json={"password": "wrong", "pin": "482916"}, headers=h).status_code == 400
    assert client.post("/api/auth/pin", json={"password": PW, "pin": "482916"}, headers=h).status_code == 200
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": "u_quant_researcher", "password": PW})
    assert r.status_code == 401 and r.json()["error"] == "pin_required"
    r = client.post("/api/auth/login", json={"username": "u_quant_researcher", "password": PW, "pin": "000001"})
    assert r.json()["error"] == "bad_pin"
    r = client.post("/api/auth/login", json={"username": "u_quant_researcher", "password": PW, "pin": "482916"})
    assert r.status_code == 200
    h2 = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert client.post("/api/auth/unlock", json={"pin": "482916"}, headers=h2).json()["ok"]
    for k in range(4):
        assert client.post("/api/auth/unlock", json={"pin": "111112"}, headers=h2).status_code == 400
    assert client.post("/api/auth/unlock", json={"pin": "111112"}, headers=h2).status_code == 401                 # 5th wrong ends session
    assert client.get("/api/auth/me", headers=h2).status_code == 401
    security.limiter.reset()
    r = client.post("/api/auth/login", json={"username": "u_quant_researcher", "password": PW, "pin": "482916"})
    h3 = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert client.post("/api/auth/logout_all", headers=h3).status_code == 200
    assert client.get("/api/auth/me", headers=h3).status_code == 401 and client.get("/api/auth/me", headers=h).status_code == 401
    H["quant_researcher"] = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "u_quant_researcher", "password": PW, "pin": "482916"}).json()["access_token"]}


def test_universe_all_symbols_have_minute_data(client, H):
    u = client.get("/api/mkt/universe", headers=H["viewer"]).json()
    assert u["n"] >= 490 and u["with_minute"] == u["n"]
    assert all(r["minute_from"] == "2021-10-29" for r in u["rows"][:20])


def test_candles_paging_back_in_history(client, H):
    h = H["viewer"]
    a = client.get("/api/mkt/candles?sym=TCS&interval=1&days=2", headers=h).json()
    b = client.get(f"/api/mkt/candles?sym=TCS&interval=1&days=2&before={a['first']}", headers=h).json()
    assert a["more"] and b["t"] and max(b["t"]) < min(a["t"]) and len(a["t"]) == len(a["open"])
    assert client.get("/api/mkt/candles?sym=TCS&interval=1&before=bad", headers=h).status_code == 400


def test_ai_symbol_signal(client, H):
    d = client.get("/api/exec/days", headers=H["viewer"]).json()
    r = client.get(f"/api/ai/symbol?sym=SAIL&day={d[-1]}", headers=H["viewer"]).json()
    assert r["symbol"] == "SAIL" and "signal" in r and r["history"] is not None
    if r["covered"]:
        assert 0 <= r["confidence"]["confidence"] <= 1 and r["top_features"] and "of" not in r      # universe size hidden in public mode
    out = client.get("/api/ai/symbol?sym=SAIL&day=20200101", headers=H["viewer"])
    assert out.status_code == 404


def test_google_config_validation(client, H):
    a = H["super_admin"]
    assert client.put("/api/governance/settings/google_client_id", json={"value": "admin"}, headers=a).status_code == 400
    assert client.post("/api/security/credentials", json={"provider": "google", "name": "client_secret", "secret": "MyPassw0rd!"}, headers=a).status_code == 400
    ok = client.put("/api/governance/settings/google_client_id", json={"value": "123456789012-abc123.apps.googleusercontent.com"}, headers=a)
    assert ok.status_code == 200
    client.put("/api/governance/settings/google_client_id", json={"value": ""}, headers=a)
