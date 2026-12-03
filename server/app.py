"""AstraQuant platform API (FastAPI) - serves the astraquant engine, trained models and the web terminal.

Run:   python -m uvicorn server.app:app --port 8600        (from the project root, after run_platform.py)
Open:  http://localhost:8600

ASTRA_PUBLIC=1 (default) hides strategy internals in the UI (trade direction, entry filter, universe rule, base model).
All /api routes and the replay WebSocket require a signed-in user (see server/inst_api.py and README section 13).
"""
import asyncio, json, math, os, sys, time
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import plotly
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from astraquant import config as C, data, features as F
from astraquant.backtest import metrics, monthly_table, yearly
from astraquant.strategies import AIGapShort, MomentumMA200

PUBLIC = os.environ.get("ASTRA_PUBLIC", "1") == "1"
WEB = ROOT / "web"
app = FastAPI(title="AstraQuant X 2026 API", version="1.0")
S = {}   # loaded state

LABEL = {"PLATFORM (combined)": "Full platform", "AI intraday: LightGBM+DL+RL": "AI intraday sleeve (LightGBM + DL + RL)",
         "AI intraday: LightGBM+DL (1x, no RL)": "AI sleeve without RL", "AI intraday: LightGBM only (1x)": "LightGBM only",
         "Momentum + 200-day MA": "Momentum + 200-day MA", "Benchmark: NIFTY 500 EW buy & hold": "NIFTY 500 buy & hold"}
MODEL_NAME = {"LogReg": "Logistic Regression", "RandomForest": "Random Forest", "XGBoost": "XGBoost", "LightGBM": "LightGBM",
              "MLP": "MLP (DL)", "LSTM": "LSTM (DL)", "Ensemble": "Rank ensemble", "ModelD_HGB": "Base tree", "Hybrid": "Hybrid LightGBM+MLP+LSTM"}
FAMILY = {"LogReg": "ML · linear", "RandomForest": "ML · bagging", "XGBoost": "ML · boosting", "LightGBM": "ML · boosting",
          "MLP": "DL · feed-forward", "LSTM": "DL · recurrent", "Ensemble": "Ensemble", "ModelD_HGB": "ML"}
HIDDEN_MODELS = {"ModelD_HGB", "Ensemble", "ModelD_v6_full"} if PUBLIC else set()
SIDE = "INTRADAY" if PUBLIC else "SELL (short)"


# ------------------------------------------------------------------ JSON helpers
def J(o):
    if isinstance(o, dict):
        return {str(k): J(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [J(v) for v in o]
    if isinstance(o, np.ndarray):
        return J(o.tolist())
    if isinstance(o, (float, np.floating)):
        x = float(o)
        return None if (math.isnan(x) or math.isinf(x)) else x
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(o).strftime("%Y-%m-%d")
    return o


def R(o):
    return JSONResponse(J(o))


def ser(s: pd.Series, scale=1.0):
    return {"x": [d.strftime("%Y-%m-%d") for d in s.index], "y": J((s * scale).round(6).to_numpy())}


def feat_group(name: str) -> str:
    for p, g in [("f_", "Corporate filings & events"), ("e_", "Results calendar"), ("q_", "Fundamentals"), ("d_", "Delivery & volume"),
                 ("o_", "Derivatives (F&O)"), ("b_", "Bulk / block deals"), ("g_", "News flow")]:
        if name.startswith(p):
            return g
    return "Price behaviour & volatility"


# ------------------------------------------------------------------ startup
@app.on_event("startup")
def load():
    t0 = time.time()
    O = C.OUT
    S["summary"] = pd.read_csv(O / "summary.csv", index_col=0)
    S["yearly"] = pd.read_csv(O / "yearly.csv", index_col=0)
    S["daily"] = pd.read_parquet(O / "daily.parquet")
    S["equity"] = pd.read_parquet(O / "equity.parquet")
    S["blotter"] = pd.read_parquet(O / "blotter.parquet")
    S["picks"] = pd.read_parquet(O / "ai_picks.parquet")
    S["hold"] = pd.read_parquet(O / "mom_holdings.parquet")
    S["meta"] = json.load(open(O / "meta.json"))
    S["lat"] = pd.read_csv(O / "latency_fastpath.csv")
    S["panel"] = data.load_daily()
    S["scores"] = data.load_ai_scores()
    S["rl"] = data.load_rl_exposure()
    S["zoo"] = pd.read_csv(C.ZOO / "leaderboard.csv")
    S["integ"] = pd.read_csv(C.INTEG / "summary.csv")
    S["integ_daily"] = pd.read_csv(C.INTEG / "daily.csv", index_col=0, parse_dates=True)
    S["stress"] = pd.read_csv(C.INTEG / "stress.csv")
    S["fi"] = pd.read_csv(C.ZOO / "lightgbm_feature_importance.csv", index_col=0).iloc[:, 0]
    # per-day replay payloads
    eq, bl, hd = S["equity"], S["blotter"], S["hold"]
    blg = {d: g for d, g in bl.groupby("date")}
    hdg = {d: g for d, g in hd.groupby("date")}
    peak = eq.total.cummax()
    frames = []
    prev = C.CAPITAL
    for i, d in enumerate(eq.index):
        b = blg.get(d, pd.DataFrame(columns=bl.columns))
        ai = b[b.sleeve == "AI intraday"]
        mo = b[b.sleeve == "Momentum"]
        h = hdg.get(d)
        frames.append(dict(
            i=i, date=d.strftime("%Y-%m-%d"), total=eq.total.iloc[i], ai=eq.ai_equity.iloc[i], mom=eq.mom_equity.iloc[i],
            ret=eq.total.iloc[i] / prev - 1, dd=eq.total.iloc[i] / peak.iloc[i] - 1,
            positions=[dict(sym=r.sym, side=SIDE, qty=int(r.qty), entry=r.price, exit=r.get("exit_price"), pnl=r.pnl)
                       for _, r in ai.iterrows()],
            orders=[dict(sym=r.sym, side=r.side, qty=int(r.qty), price=r.price, value=r.value) for _, r in mo.iterrows()],
            n_hold=0 if h is None else len(h)))
        prev = eq.total.iloc[i]
    S["frames"] = frames
    print(f"[astraquant] state loaded in {time.time() - t0:.1f}s (public mode={PUBLIC})")


def fast_engine():
    if "fe" not in S:
        from astraquant.fastpath import FastEngine
        from astraquant.live import LiveEngine
        S["le"] = LiveEngine()
        S["fe"] = FastEngine(S["le"])
    return S["fe"], S["le"]


def engine_loaded(loaded_only=False):
    return S.get("le") if loaded_only else fast_engine()[1]


def reload_engine():
    """Called after an approved model promotion / rollback."""
    S.pop("fe", None); S.pop("le", None)


from astraquant.inst import ai_ops as _ai_ops, advisor as _adv  # noqa: E402
from server.inst_api import install as _install  # noqa: E402

_ai_ops.set_reload_hook(reload_engine)
_install(app, S, fast_engine, engine_loaded, PUBLIC, HIDDEN_MODELS, LABEL)


# ------------------------------------------------------------------ static
THEME = os.environ.get("ASTRA_THEME", "")      # "" = default blue-white look; "teal" = teal-black glass look (dark / light)


@app.get("/")
def index():
    if THEME != "teal":
        return FileResponse(WEB / "index.html")
    from fastapi.responses import HTMLResponse
    html = (WEB / "index.html").read_text(encoding="utf-8")
    v = int((WEB / "theme-teal.css").stat().st_mtime)
    html = html.replace('<body class="broker">', '<body class="broker teal" data-mode="dark">', 1)
    html = html.replace("</head>", f'<link rel="stylesheet" href="/static/theme-teal.css?v={v}"></head>', 1)
    html = html.replace("</body>", f'<script src="/static/theme.js?v={v}"></script></body>', 1)
    return HTMLResponse(html)


@app.get("/vendor/plotly.min.js")
def plotly_js():
    return FileResponse(Path(plotly.__file__).parent / "package_data" / "plotly.min.js", media_type="application/javascript")


# ------------------------------------------------------------------ API
@app.get("/api/meta")
def meta():
    return R(dict(public=PUBLIC, capital=C.CAPITAL, alloc_ai=S["meta"]["alloc_ai"], start=S["meta"]["start"], end=S["meta"]["end"],
                  weights=C.HYBRID_WEIGHTS, n_days=len(S["frames"])))


@app.get("/api/overview")
def overview():
    sm, eq, dl = S["summary"], S["equity"], S["daily"]
    p, b = sm.loc["PLATFORM (combined)"], sm.loc["Benchmark: NIFTY 500 EW buy & hold"]
    bh = (1 + dl["Benchmark: NIFTY 500 EW buy & hold"]).cumprod() * C.CAPITAL
    rows = [dict(name=LABEL[k], **sm.loc[k].to_dict()) for k in sm.index]
    yr = S["yearly"].rename(columns=LABEL)
    return R(dict(
        kpi=dict(cagr=p["CAGR_%"], sharpe=p["Sharpe"], sortino=p["Sortino"], maxdd=p["MaxDD_%"], windays=p["WinDays_%"],
                 final=eq.total.iloc[-1], bench_final=bh.iloc[-1], bench_cagr=b["CAGR_%"], bench_sharpe=b["Sharpe"],
                 latency_us=float(S["lat"].after_us_median.iloc[0]), calmar=p["Calmar"], vol=p["Volatility_%"]),
        equity=dict(total=ser(eq.total), ai=ser(eq.ai_equity), mom=ser(eq.mom_equity), bench=ser(bh)),
        table=rows, yearly=dict(years=[str(y) for y in yr.index], series={c: J(yr[c].to_numpy()) for c in yr.columns})))


@app.get("/api/paper/series")
def paper_series():
    f = S["frames"]
    return R(dict(dates=[x["date"] for x in f], total=[x["total"] for x in f], ai=[x["ai"] for x in f], mom=[x["mom"] for x in f]))


@app.get("/api/paper/day/{i}")
def paper_day(i: int):
    f = S["frames"]
    if not 0 <= i < len(f):
        raise HTTPException(404)
    fr = dict(f[i])
    d = pd.Timestamp(fr["date"])
    h = S["hold"][S["hold"].date == d]
    px = S["panel"]["close"].loc[d] if d in S["panel"]["close"].index else None
    fr["holdings"] = [dict(sym=r.sym, weight=r.w, price=None if px is None else px.get(r.sym),
                           qty=None if px is None or not px.get(r.sym) else int(r.w * fr["mom"] // px.get(r.sym)))
                      for r in h.sort_values("w", ascending=False).itertuples()]
    return R(fr)


@app.websocket("/ws/replay")
async def ws_replay(ws: WebSocket):
    """Client sends {"cmd":"play","from":i,"speed":ms} | {"cmd":"pause"}. Server streams day frames.
    Authentication: ?token=<access token> (browsers cannot set headers on WebSockets)."""
    from astraquant.inst import security as _sec
    try:
        _sec.authenticate(ws.query_params.get("token"), ws.client.host if ws.client else None)
    except Exception:
        await ws.close(code=4401)
        return
    await ws.accept()
    f = S["frames"]
    playing, i, speed = False, 0, 150
    try:
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=(speed / 1000) if playing else None)
                m = json.loads(msg)
                if m.get("cmd") == "play":
                    playing, i, speed = True, int(m.get("from", i)), max(10, int(m.get("speed", speed)))
                elif m.get("cmd") == "pause":
                    playing = False
                elif m.get("cmd") == "speed":
                    speed = max(10, int(m.get("speed", speed)))
                continue
            except asyncio.TimeoutError:
                pass
            if playing:
                if i >= len(f):
                    playing = False
                    await ws.send_text(json.dumps({"type": "end"}))
                    continue
                await ws.send_text(json.dumps(J({"type": "tick", **f[i]})))
                i += 1
    except WebSocketDisconnect:
        return


@app.get("/api/live/days")
def live_days():
    fe, le = fast_engine()
    return R([str(d) for d in le.days()])


def _warm(fn, reps):
    for _ in range(20):
        fn()
    t = np.empty(reps)
    for k in range(reps):
        a = time.perf_counter_ns(); fn(); t[k] = (time.perf_counter_ns() - a) / 1000
    return float(np.median(t)), float(np.percentile(t, 99))


@app.get("/api/live/run")
def live_run(day: int):
    from astraquant.fastpath import _pct_rank
    fe, le = fast_engine()
    if day not in set(le.days()):
        raise HTTPException(404, "day not available")
    o = le.run_day(day)
    m = (le.rows.date == day).to_numpy()
    Rw = le.rows[m]; X = le.X[m]; SQ = le.SEQ[m]
    gap = Rw.gap.to_numpy(); op = Rw.open.to_numpy().astype(float)
    st = o["state"][fe.state_keys].to_numpy(np.float32); cap = C.CAPITAL * C.ALLOC_AI
    X64 = X.astype(np.float64); Z = fe.standardize(X)
    sc, (pl, pm, ps) = fe.score(X, SQ)
    sel, expo, qty = fe.auction_path(sc, gap, op, st, cap)
    same = list(Rw.sym.to_numpy()[sel]) == list(o["picks"].sym) and expo == o["exposure"]
    stages = [("Feature scaling", lambda: fe.standardize(X), 200),
              ("MLP · deep learning", lambda: fe.mlp_predict(Z), 200),
              ("LSTM · deep learning", lambda: fe.lstm_predict(SQ, Z[:, fe.npf:]), 100),
              ("LightGBM · machine learning", lambda: fe.lgb_predict(X64), 100),
              ("Hybrid rank blend", lambda: (_pct_rank(pl), _pct_rank(pm.astype(np.float64)), _pct_rank(ps.astype(np.float64))), 300),
              ("Decision: select + RL sizing + order qty", lambda: fe.auction_path(sc, gap, op, st, cap), 500)]
    timing = [dict(stage=n, median_us=a, p99_us=b) for n, f, r in stages for a, b in [_warm(f, r)]]
    one = dict(lgb=_warm(lambda: fe.lgb_predict(X64[:1]), 300)[0],
               all3=_warm(lambda: (fe.lgb_predict(X64[:1]), fe.mlp_predict(Z[:1]), fe.lstm_predict(SQ[:1], Z[:1, fe.npf:])), 300)[0])
    p = o["picks"]
    picks = [dict(rank=k + 1, sym=r.sym, side=SIDE, score=r.score, lgb=r.LightGBM, mlp=r.MLP, lstm=r.LSTM, price=r.open,
                  qty=int(r.qty), capital=r.capital_Rs, realized_pct=100 * r.r_v2, **({} if PUBLIC else {"gap_pct": 100 * r.gap}))
             for k, r in enumerate(p.itertuples())]
    rk = pd.DataFrame({"LightGBM": _pct_rank(pl), "MLP": _pct_rank(pm.astype(np.float64)), "LSTM": _pct_rank(ps.astype(np.float64))})
    sel_rk = rk.iloc[sel]
    contrib = [dict(sym=Rw.sym.to_numpy()[j], lgb=C.HYBRID_WEIGHTS["LightGBM"] * sel_rk.LightGBM.iloc[k],
                    mlp=C.HYBRID_WEIGHTS["MLP"] * sel_rk.MLP.iloc[k], lstm=C.HYBRID_WEIGHTS["LSTM"] * sel_rk.LSTM.iloc[k])
               for k, j in enumerate(sel)]
    return R(dict(day=str(day), n_universe=None if PUBLIC else int(m.sum()), exposure=expo, actions=list(fe.actions), identical=same,
                  realized_pct=100 * o["realized"], timings=timing, single=one, picks=picks, contrib=contrib,
                  state={k: float(v) for k, v in o["state"].items()},
                  old_total_us=1000 * sum(o["timings_ms"].values())))


class BTReq(BaseModel):
    alloc: float = 0.5
    model: str = "Hybrid"
    use_rl: bool = True
    slip_bps: float = 0.0
    top_n: int = 20
    regime: str = "ma200"
    mom_cost_bps: float = C.DELIVERY_COST_BPS


@lru_cache(maxsize=32)
def _mom(top_n, regime, cost):
    r, _ = MomentumMA200(top_n=top_n, regime=regime, cost_bps=cost).run(S["panel"])
    return r


@app.post("/api/backtest")
def backtest(q: BTReq):
    if q.model in HIDDEN_MODELS:
        raise HTTPException(400, "model not available")
    t0 = time.time()
    r_ai, P = AIGapShort(model=q.model, use_rl=q.use_rl, extra_slip_bps=q.slip_bps).run(S["scores"], S["rl"])
    r_m = _mom(q.top_n, q.regime, q.mom_cost_bps)
    days = r_ai.index[r_ai.index.isin(S["panel"]["close"].index)]
    ea = (1 + r_ai.reindex(days).fillna(0)).cumprod()
    em = (1 + r_m.reindex(days).fillna(0)).cumprod()
    tot = q.alloc * ea + (1 - q.alloc) * em
    r = tot.pct_change().fillna(tot.iloc[0] - 1)
    bh = F.returns(S["panel"]["close"]).mean(axis=1).reindex(days).fillna(0)
    eq = tot * C.CAPITAL
    dd = eq / eq.cummax() - 1
    mt = monthly_table(r)
    net = P.net.to_numpy()
    return R(dict(
        metrics=metrics(r, None, C.CAPITAL), ai_metrics=metrics(r_ai.reindex(days).fillna(0)), mom_metrics=metrics(r_m.reindex(days).fillna(0)),
        trades=dict(n=len(net), win=100 * (net > 0).mean(), pf=net[net > 0].sum() / -net[net < 0].sum(), avg=100 * net.mean()),
        equity=dict(total=ser(eq), ai=ser(ea * C.CAPITAL), mom=ser(em * C.CAPITAL), bench=ser((1 + bh).cumprod() * C.CAPITAL)),
        dd=ser(dd, 100), yearly=J(yearly(r).round(2).to_dict()),
        monthly=dict(years=[str(y) for y in mt.index], months=[str(c) for c in mt.columns], z=J(mt.round(2).to_numpy())),
        regimes=_adv.regime_table({"This run": r, "AI sleeve": r_ai.reindex(days).fillna(0), "Momentum": r_m.reindex(days).fillna(0), "NIFTY 500": bh}),
        runtime_ms=1000 * (time.time() - t0)))


@app.get("/api/models")
def models():
    z = S["zoo"]
    z = z[~z.model.isin(HIDDEN_MODELS)]
    board = [dict(model=MODEL_NAME.get(r.model, r.model), key=r.model, family=FAMILY.get(r.model, ""), accuracy=r.accuracy,
                  precision=r.precision, recall=r.recall, f1=r.f1, auc=r.roc_auc, win=r.pick_win_rate, cagr=r.cagr_pct,
                  sharpe=r.sharpe, maxdd=r.max_dd_pct, pf=r.profit_factor, train_s=r.train_sec, lat_us=getattr(r, "latency_us_median", None))
             for r in z.itertuples()]
    ig = S["integ"][~S["integ"].model.str.contains("Model D")]
    abl = [dict(model=r.model.replace("(1x)", "(full size)"), cagr=r.cagr_pct, sharpe=r.sharpe, maxdd=r.max_dd_pct,
                vol=r.vol_pct, win=r.pick_win_pct, pf=r.profit_factor) for r in ig.itertuples()]
    fi = S["fi"]
    grp = fi.groupby([feat_group(n) for n in fi.index]).sum().sort_values(ascending=False)
    grp = 100 * grp / grp.sum()
    feats = ({"groups": J(grp.round(2).to_dict())} if PUBLIC else
             {"groups": J(grp.round(2).to_dict()), "top": J((100 * fi / fi.sum()).head(20).round(2).to_dict())})
    di = S["integ_daily"]
    return R(dict(board=board, ablation=abl, features=feats,
                  rl=dict(exposure=ser(di.exposure.rolling(10).mean().dropna()), regime=ser(di.regime)),
                  weights=C.HYBRID_WEIGHTS))


@app.get("/api/risk")
def risk():
    dl = S["daily"]
    r = dl["PLATFORM (combined)"]
    eq = (1 + r).cumprod()
    dd = eq / eq.cummax() - 1
    rv = r.rolling(20).std() * np.sqrt(252)
    mt = monthly_table(r)
    worst = dl[["PLATFORM (combined)", "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA"]].nsmallest(10, "PLATFORM (combined)")
    return R(dict(
        dd=ser(dd, 100), vol=ser(rv.dropna(), 100), exposure=ser(dl.rl_exposure.rolling(10).mean().dropna()),
        mom_regime=ser(dl.mom_regime.fillna(0)), hist=J((100 * r[r != 0]).round(3).to_numpy()),
        stress=J(S["stress"][["extra_bps_per_side", "cagr_pct", "sharpe", "max_dd_pct", "end_of_10k"]].to_dict("records")),
        worst=[dict(date=d.strftime("%Y-%m-%d"), platform=100 * v[0], ai=100 * v[1], mom=100 * v[2]) for d, v in zip(worst.index, worst.to_numpy())],
        monthly=dict(years=[str(y) for y in mt.index], months=[str(c) for c in mt.columns], z=J(mt.round(2).to_numpy())),
        var95=float(100 * np.percentile(r, 5)), cvar95=float(100 * r[r <= np.percentile(r, 5)].mean()),
        loss_days_5pct=int((r < -0.05).sum())))


@app.get("/api/stocks")
def stocks():
    return R(sorted(S["panel"]["close"].columns.tolist()))


@app.get("/api/stock/{sym}")
def stock(sym: str, days: int = 400):
    pn = S["panel"]
    if sym not in pn["close"].columns:
        raise HTTPException(404, "unknown symbol")
    c = pn["close"][[sym]]
    idx = c.dropna().index[-days:]
    o, h, l, cl, v = (pn[k][sym].reindex(idx) for k in ("open", "high", "low", "close", "volume"))
    rsi = F.rsi(pn["close"][[sym]])[sym].reindex(idx)
    macd = F.macd_hist(pn["close"][[sym]])[sym].reindex(idx)
    if "mom_score" not in S:
        S["mom_score"] = F.momentum_score(pn["close"], pn["value"])
    mom = S["mom_score"][sym].reindex(idx)
    pk = S["picks"][(S["picks"].sym == sym) & S["picks"].dt.isin(idx)]
    hd = S["hold"][(S["hold"].sym == sym) & S["hold"].date.isin(idx)]
    sn = F.snapshot(pn, idx[-1])
    snap = sn.loc[sym].to_dict() if sym in sn.index else {}
    return R(dict(sym=sym, x=[d.strftime("%Y-%m-%d") for d in idx], open=J(o.to_numpy()), high=J(h.to_numpy()), low=J(l.to_numpy()),
                  close=J(cl.to_numpy()), volume=J(v.to_numpy()), rsi=J(rsi.to_numpy()), macd=J(macd.to_numpy()), mom=J(mom.to_numpy()),
                  ai_trades=[dict(date=d.strftime("%Y-%m-%d"), pnl_pct=100 * n, score=s) for d, n, s in zip(pk.dt, pk.net, pk.score)],
                  mom_days=[d.strftime("%Y-%m-%d") for d in hd.date], snapshot=snap))


@app.get("/api/research")
def research():
    rows = [
        ("5-minute intraday ML + meta-labelling + regime", "López de Prado 2018", "−20% · Sharpe −5.5", "Rejected", "Edge 0.6 bps per trade vs 6 bps costs"),
        ("15-minute / daily ML on NIFTY 50", "Gu, Kelly & Xiu 2020", "−13% to −26%", "Rejected", "Large caps too efficient for price-only ML"),
        ("FinBERT news sentiment", "Araci 2019", "−16%", "Research finding", "News already priced in before the open"),
        ("FinBERT + RSI + MA replication", "Yaqin et al. 2026", "−9.8% vs paper +123%", "Rejected", "Paper's exit rule hides losses"),
        ("ML stock ranker on 11 factors", "Gu, Kelly & Xiu 2020", "7.9%/yr · IC −0.02", "Rejected", "48 months is too little data"),
        ("Leveraged momentum (2x)", "-", "Sharpe 0.85 · DD 57%", "Rejected", "Risk grows faster than return"),
        ("Momentum + 200-day MA", "Jegadeesh & Titman 1993", "27%/yr · Sharpe 1.2", "KEPT", "Momentum sleeve"),
        ("Pre-market AI: LightGBM + MLP + LSTM + DQN", "Ke et al. 2017 · Hochreiter 1997 · Mnih 2015", "137%/yr · Sharpe 4.8", "KEPT", "AI intraday sleeve"),
        ("Statistical Jump Model regime", "Shu, Yu & Mulvey 2024", "input to RL agent", "KEPT", "Regime detector")]
    caveats = ["Survivorship bias: today's NIFTY 500 list is used for history",
               "Backtest assumes fills at the opening price plus modelled costs",
               "Highly sensitive to slippage: +20 bps per side removes most of the AI sleeve's edge",
               "Research reused 2022–2026 data; walk-forward reduces but cannot remove this bias",
               "Live paper trading only since November 2026"]
    return R(dict(rows=[dict(approach=a, paper=b, result=c, decision=d, lesson=e) for a, b, c, d, e in rows], caveats=caveats))


app.mount("/static", StaticFiles(directory=WEB), name="static")
