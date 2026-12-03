"""Lakshmi AI advisor: portfolio brief, dynamic allocation, regimes, paper simulator, optimiser, insight cards, symbol top list."""


def test_portfolio_brief(client, H):
    b = client.get("/api/advisor/portfolio", headers=H["viewer"]).json()
    assert b["rows"] and abs(sum(r["weight_pct"] for r in b["rows"]) - 100) < 1e-6
    assert all(r["action"] in {"EXIT", "TRIM", "REVIEW", "ADD", "HOLD"} and r["why"] for r in b["rows"])
    assert 0 <= b["overall"]["score"] <= 100 and b["overall"]["level"] in {"Low", "Moderate", "High"}
    p = b["projection"]["63"]
    assert p["p5"] <= p["p50"] <= p["p95"] and 0 <= p["prob_loss"] <= 1 and len(p["bands"]["50"]) == len(p["t"])
    assert b["risk"]["var95_rs"] > 0 and b["verdict"] and all(c["symbol"] not in {r["symbol"] for r in b["rows"]} for c in b["candidates"])


def test_dynamic_allocation(client, H):
    d = client.get("/api/advisor/allocation?lookback=63&rebalance=5&stress_cash=0.15", headers=H["viewer"]).json()
    tot = [a + m + c for a, m, c in zip(d["w_ai"], d["w_mom"], d["w_cash"])]
    assert all(abs(t - 100) < 1e-6 for t in tot) and len(d["equity"]["dynamic"]) == len(d["x"])
    assert {"dynamic", "static", "bench", "ai", "mom"} <= set(d["metrics"])
    assert client.get("/api/advisor/allocation?lookback=7", headers=H["viewer"]).status_code == 400


def test_regimes_and_backtest_regime_split(client, H):
    g = client.get("/api/advisor/regimes", headers=H["viewer"]).json()
    assert [r["regime"] for r in g["rows"]] == ["Bull trend", "Sideways", "Bear trend", "High volatility"]
    assert abs(sum(r["share_pct"] for r in g["rows"]) - 100) < 1e-6 and g["current"] in {r["regime"] for r in g["rows"]}
    r = client.post("/api/backtest", json={"alloc": 0.5}, headers=H["viewer"]).json()
    assert r["regimes"]["names"] == ["This run", "AI sleeve", "Momentum", "NIFTY 500"]


def test_paper_simulator(client, H):
    h = H["viewer"]
    r = client.post("/api/advisor/simulate", json={"capital": 500000, "start": "2025-01-01", "end": "2026-10-29", "ai_pct": 40, "mom_pct": 40,
                                                   "universe": "sector", "sectors": ["Information Technology"], "model": "LightGBM", "picks": 3, "stop_dd_pct": 10}, headers=h).json()
    assert len(r["x"]) == len(r["equity"]) == len(r["dd"]) and r["equity"][0] > 0
    assert all(t["side"] == "INTRADAY" for t in r["trades"])              # public mode never shows the trade direction
    assert r["config"]["universe_size"] >= 3 and r["review"]
    assert client.post("/api/advisor/simulate", json={"ai_pct": 80, "mom_pct": 40}, headers=h).status_code == 400   # >100% = leverage
    assert client.post("/api/advisor/simulate", json={"model": "ModelD_HGB"}, headers=h).status_code == 400          # hidden base model
    assert client.post("/api/advisor/simulate", json={"universe": "custom", "symbols": ["NOPE"]}, headers=h).status_code == 400


def test_insights_every_page(client, H):
    for page in ("home", "ai", "portfolio", "holdings", "risk", "overview", "lab", "live", "paper"):
        r = client.get(f"/api/advisor/insights?page={page}", headers=H["viewer"]).json()
        assert r["cards"] and all(c["title"] and c["text"] for c in r["cards"]), page
        assert not any(c["title"] == "AI insights unavailable" for c in r["cards"]), (page, r["cards"])
    assert client.get("/api/advisor/insights?page=x", headers=H["viewer"]).status_code == 400


def test_optimiser_and_ai_top(client, H):
    o = client.post("/api/advisor/optimise", json={"model": "Hybrid"}, headers=H["viewer"]).json()
    assert o["top"] and o["top"][0]["score"] >= o["top"][-1]["score"]
    d = client.get("/api/exec/days", headers=H["viewer"]).json()
    t = client.get(f"/api/ai/top?day={d[-1]}&n=10", headers=H["viewer"]).json()
    assert len(t["rows"]) == 10 and t["rows"][0]["score_pct"] >= t["rows"][-1]["score_pct"] and "rank" not in t["rows"][0]
