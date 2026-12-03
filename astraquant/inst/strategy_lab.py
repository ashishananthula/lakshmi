"""Module 8 - strategy research lab: registry + versions, profiles, walk-forward / out-of-sample tables, parameter
sensitivity, Monte Carlo robustness, decay detection, shadow trading records, live(paper)-vs-backtest, journal."""
import json
from functools import lru_cache

import numpy as np
import pandas as pd

from .. import config as C
from . import audit, core, db, governance
from .security import AuthError, Principal

SEED = {
    "ai_intraday": ("AI intraday sleeve", "Pre-market ranking with LightGBM 50% + MLP 25% + LSTM 25%, DQN exposure sizing, intraday positions",
                    {"model": "Hybrid", "weights": C.HYBRID_WEIGHTS, "pool": C.POOL, "n_picks": C.N_PICKS, "use_rl": True}, "PAPER"),
    "momentum_ma200": ("Momentum + 200-day MA", "Monthly top-N volatility-adjusted 6-12 month momentum, 50% cash when the market is below its 200-day MA",
                       {"top_n": C.MOM_TOP_N, "regime": "ma200", "bad_scale": C.MOM_BAD_REGIME_SCALE, "cost_bps": C.DELIVERY_COST_BPS}, "PAPER"),
}
COL = {"ai_intraday": "AI intraday: LightGBM+DL+RL", "momentum_ma200": "Momentum + 200-day MA"}


def seed():
    for k, (n, d, p, st) in SEED.items():
        if not db.q1("SELECT id FROM strategies WHERE key=?", (k,)):
            sid = db.x("INSERT INTO strategies(key,name,description,status,created_at) VALUES(?,?,?,?,?)", (k, n, d, st, core.now_iso()))
            vid = db.x("INSERT INTO strategy_versions(strategy_id,version,params,note,created_at,created_by) VALUES(?,?,?,?,?,?)",
                       (sid, 1, core.dumps(p), "initial version from astraquant/config.py", core.now_iso(), "system"))
            db.x("UPDATE strategies SET active_version=? WHERE id=?", (1, sid))
            audit.log("system", "strategy.seed", "strategy", k, {"params": p})


def _daily():
    return pd.read_parquet(C.OUT / "daily.parquet")


def _metrics(r: pd.Series) -> dict:
    x = r.fillna(0).to_numpy()
    if len(x) < 5:
        return {}
    e = np.cumprod(1 + x); pk = np.maximum.accumulate(e)
    sd = x.std(ddof=1); dn = x[x < 0].std(ddof=1) if (x < 0).sum() > 2 else np.nan
    cagr = e[-1] ** (252 / len(x)) - 1
    mdd = ((pk - e) / pk).max()
    return {"total_return_pct": 100 * (e[-1] - 1), "cagr_pct": 100 * cagr, "sharpe": x.mean() / sd * np.sqrt(252) if sd else np.nan,
            "sortino": x.mean() / dn * np.sqrt(252) if dn else np.nan, "maxdd_pct": 100 * mdd, "calmar": cagr / mdd if mdd else np.nan,
            "vol_pct": 100 * sd * np.sqrt(252), "win_days_pct": 100 * (x[x != 0] > 0).mean(), "days": len(x)}


@lru_cache(maxsize=1)
def _trades():
    b = pd.read_parquet(C.OUT / "blotter.parquet")
    p = pd.read_parquet(C.OUT / "ai_picks.parquet")
    h = pd.read_parquet(C.OUT / "mom_holdings.parquet")
    return b, p, h


def profile(key: str) -> dict:
    s = db.q1("SELECT * FROM strategies WHERE key=?", (key,))
    if not s:
        raise AuthError(404, "not_found", "No such strategy")
    d = _daily()
    r = d[COL[key]]
    m = _metrics(r)
    b, p, h = _trades()
    if key == "ai_intraday":
        t = p.net.to_numpy()
        m.update({"trades": int(len(t)), "win_rate_pct": 100 * float((t > 0).mean()),
                  "profit_factor": float(t[t > 0].sum() / -t[t < 0].sum()), "avg_trade_bps": 1e4 * float(t.mean()),
                  "avg_trade_duration": "same session (09:15 to 14:48)",
                  "transaction_costs": "inside each trade's net return (charges + modelled slippage)"})
    else:
        mb = b[b.sleeve == "Momentum"]
        hold = h.groupby("sym").date.agg(["min", "max", "count"])
        spells = []
        for sym, g in h.sort_values("date").groupby("sym"):
            dd = g.date.drop_duplicates().sort_values()
            gaps = (dd.diff().dt.days > 7).cumsum()
            spells += [len(x) for _, x in dd.groupby(gaps)]
        turn_cost = C.DELIVERY_COST_BPS / 1e4 * mb.value.sum()
        m.update({"trades": int(len(mb)), "avg_trade_duration": f"{np.mean(spells):.0f} trading days" if spells else None,
                  "transaction_costs": f"Rs {turn_cost:,.0f} at {C.DELIVERY_COST_BPS} bps per side on Rs 5 L sleeve trades",
                  "win_rate_pct": None, "profit_factor": None})
    m["risk_adjusted_return"] = m.get("calmar")
    vers = db.q("SELECT version, params, note, created_at, created_by FROM strategy_versions WHERE strategy_id=? ORDER BY version", (s["id"],))
    for v in vers:
        v["params"] = json.loads(v["params"])
    return core.clean({"key": key, "name": s["name"], "description": s["description"], "status": s["status"],
                       "active_version": s["active_version"], "versions": vers, "metrics": m, "basis": "BACKTEST (walk-forward, net of costs)",
                       "yearly": walk_forward(key), "decay": decay(key)})


def leaderboard() -> list:
    d = _daily()
    out = []
    for k, col in list(COL.items()) + [("benchmark", "Benchmark: NIFTY 500 EW buy & hold"), ("platform", "PLATFORM (combined)")]:
        row = {"key": k, "name": {"benchmark": "NIFTY 500 equal-weight buy & hold", "platform": "Full platform (50/50)"}.get(k)}
        s = db.q1("SELECT name, status FROM strategies WHERE key=?", (k,))
        if s:
            row.update(s)
        else:
            row["status"] = "REFERENCE"
        row.update(_metrics(d[col]))
        sh = db.q1("SELECT COUNT(*) n FROM orders WHERE mode='shadow' AND strategy=?", (k,))["n"]
        row["shadow_orders"] = sh
        out.append(row)
    return core.clean(sorted(out, key=lambda r: -(r.get("sharpe") or -9)))


def walk_forward(key: str) -> list:
    r = _daily()[COL[key]]
    rows = []
    for y, g in r.groupby(r.index.year):
        m = _metrics(g)
        rows.append({"year": int(y), "return_pct": m["total_return_pct"], "sharpe": m["sharpe"], "maxdd_pct": m["maxdd_pct"],
                     "out_of_sample": True})
    return rows


def decay(key: str, window: int = 63) -> dict:
    """Rolling Sharpe vs the strategy's own history; alert when it sits 2 standard errors below for 10+ days.
    SE of an annualised Sharpe over n days ~ sqrt((1 + S^2/2) / n) * sqrt(252)."""
    r = _daily()[COL[key]].fillna(0)
    full = r.mean() / r.std() * np.sqrt(252)
    roll = r.rolling(window).mean() / r.rolling(window).std() * np.sqrt(252)
    se = np.sqrt((1 + (full / np.sqrt(252)) ** 2 / 2) / window) * np.sqrt(252)
    thr = full - 2 * se
    below = (roll < thr).astype(int)
    streak = int(below[::-1].cumprod().sum())
    status = "DECAYING" if streak >= 10 else ("WATCH" if roll.iloc[-1] < full - se else "OK")
    if status == "DECAYING":
        from .ai_ops import drift_event
        drift_event(key, "strategy_decay", "rolling_sharpe_63d", float(roll.iloc[-1]), float(thr), "high", {"streak_days": streak})
    rr = roll.dropna()
    return core.clean({"expected_sharpe": full, "threshold": thr, "current": roll.iloc[-1], "streak_below": streak, "status": status,
                       "rolling": {"x": [d.strftime("%Y-%m-%d") for d in rr.index[::3]], "y": rr.to_numpy()[::3]}})


@lru_cache(maxsize=64)
def _mom_run(top_n, regime, cost):
    from ..strategies import MomentumMA200
    from . import dataquality
    r, _ = MomentumMA200(top_n=top_n, regime=regime, cost_bps=cost).run(dataquality.panel())
    return r


def sensitivity(top_ns=(10, 15, 20, 30, 40), regimes=("ma200", "none"), split="2025-01-01") -> dict:
    """Momentum parameter grid. In-sample = before `split`, out-of-sample = after; a robust choice keeps its rank."""
    rows = []
    for rg in regimes:
        for n in top_ns:
            r = _mom_run(int(n), rg, float(C.DELIVERY_COST_BPS))
            ins, oos = r[r.index < split], r[r.index >= split]
            a, b = _metrics(ins), _metrics(oos)
            rows.append({"top_n": n, "regime": rg, "is_sharpe": a["sharpe"], "is_cagr_pct": a["cagr_pct"], "oos_sharpe": b["sharpe"],
                         "oos_cagr_pct": b["cagr_pct"], "oos_maxdd_pct": b["maxdd_pct"]})
    df = pd.DataFrame(rows)
    rank_corr = float(df.is_sharpe.rank().corr(df.oos_sharpe.rank())) if len(df) > 2 else None
    return core.clean({"rows": rows, "split": split, "is_oos_rank_corr": rank_corr, "basis": "BACKTEST re-run per parameter set"})


def monte_carlo(key: str, n: int = 2000, seed: int = 3) -> dict:
    """Robustness: (a) bootstrap daily returns -> distribution of Sharpe / max drawdown; (b) probability Sharpe <= 0."""
    r = _daily()[COL[key]].fillna(0).to_numpy()
    rng = np.random.default_rng(seed)
    blk = 10
    nb = len(r) // blk + 1
    sh, dd, cg = [], [], []
    for _ in range(n):
        st = rng.integers(0, len(r) - blk, nb)
        x = np.concatenate([r[s:s + blk] for s in st])[:len(r)]
        e = np.cumprod(1 + x); pk = np.maximum.accumulate(e)
        sh.append(x.mean() / x.std() * np.sqrt(252)); dd.append(100 * ((pk - e) / pk).max()); cg.append(100 * (e[-1] ** (252 / len(x)) - 1))
    sh, dd, cg = map(np.array, (sh, dd, cg))
    return core.clean({"key": key, "n": n, "sharpe": {"p5": np.percentile(sh, 5), "p50": np.median(sh), "p95": np.percentile(sh, 95)},
                       "maxdd_pct": {"p50": np.median(dd), "p95": np.percentile(dd, 95)}, "cagr_pct": {"p5": np.percentile(cg, 5), "p50": np.median(cg)},
                       "prob_sharpe_le_0": float((sh <= 0).mean()), "hist_sharpe": np.histogram(sh, 40)[0].tolist(),
                       "hist_edges": np.histogram(sh, 40)[1].tolist(), "basis": "SIMULATED (block bootstrap of BACKTEST returns)"})


def new_version(key: str, params: dict, note: str, by: Principal) -> dict:
    if not by.can("research"):
        raise AuthError(403, "forbidden", "Needs 'research'")
    s = db.q1("SELECT * FROM strategies WHERE key=?", (key,))
    if not s:
        raise AuthError(404, "not_found", "No such strategy")
    v = db.q1("SELECT MAX(version) v FROM strategy_versions WHERE strategy_id=?", (s["id"],))["v"] + 1
    cur = json.loads(db.q1("SELECT params FROM strategy_versions WHERE strategy_id=? AND version=?", (s["id"], s["active_version"]))["params"])
    allowed = set(cur)
    bad = set(params) - allowed
    if bad:
        raise AuthError(400, "bad_params", f"Unknown parameters: {sorted(bad)}")
    newp = {**cur, **params}
    metrics = None
    if key == "momentum_ma200":
        r = _mom_run(int(newp["top_n"]), newp["regime"], float(newp["cost_bps"]))
        metrics = _metrics(r)
    db.x("INSERT INTO strategy_versions(strategy_id,version,params,note,metrics,created_at,created_by) VALUES(?,?,?,?,?,?,?)",
         (s["id"], v, core.dumps(newp), note, core.dumps(metrics), core.now_iso(), by.username))
    journal_add(by, key, "parameter_change", f"{s['name']} v{v} created", f"{note}\nChanged: {params}", {"version": v, "metrics": metrics})
    audit.log(by.username, "strategy.version", "strategy", key, {"version": v, "params": params})
    return {"version": v, "params": newp, "metrics": core.clean(metrics)}


def request_deploy(key: str, version: int, target: str, by: Principal):
    if target not in ("SHADOW", "PAPER", "RESEARCH", "RETIRED"):
        raise AuthError(400, "bad_target", "Target must be SHADOW, PAPER, RESEARCH or RETIRED (LIVE needs a broker adapter)")
    return governance.request("strategy_deployment", f"Set {key} v{version} -> {target}", {"key": key, "version": version, "target": target}, by)


@governance.handler("strategy_deployment")
def _deploy(p, appr, by):
    s = db.q1("SELECT id FROM strategies WHERE key=?", (p["key"],))
    if not db.q1("SELECT id FROM strategy_versions WHERE strategy_id=? AND version=?", (s["id"], p["version"])):
        raise RuntimeError("version not found")
    db.x("UPDATE strategies SET active_version=?, status=? WHERE id=?", (p["version"], p["target"], s["id"]))
    return {"strategy": p["key"], "active_version": p["version"], "status": p["target"]}


def journal_add(by: Principal, strategy, kind, title, body, ref=None):
    if not title:
        raise AuthError(400, "title_required", "Title required")
    jid = db.x("INSERT INTO journal(ts,author,strategy,kind,title,body,ref) VALUES(?,?,?,?,?,?,?)",
               (core.now_iso(), by.username, strategy, kind, title[:200], (body or "")[:10000], core.dumps(ref or {})))
    audit.log(by.username, "journal.add", "journal", jid, {"strategy": strategy, "kind": kind, "title": title})
    return jid


def journal(limit=200, strategy=None):
    w, a = ("WHERE strategy=?", [strategy]) if strategy else ("", [])
    rows = db.q(f"SELECT * FROM journal {w} ORDER BY id DESC LIMIT ?", a + [limit])
    for r in rows:
        r["ref"] = json.loads(r["ref"] or "{}")
    return rows


def live_vs_backtest(mode="paper") -> dict:
    """Compare simulated paper/shadow trade-cycle results with the backtest's recorded result for the same days."""
    cyc = db.q("SELECT trace_id, trade_date, mode, strategy, status, summary FROM trade_cycles WHERE mode=? AND status='COMPLETED' ORDER BY trade_date", (mode,))
    _, p, _ = _trades()
    rows = []
    for c in cyc:
        s = json.loads(c["summary"] or "{}")
        d = pd.Timestamp(str(c["trade_date"]))
        bt = p[p.dt == d]
        rows.append({"trade_date": c["trade_date"], "trace_id": c["trace_id"], "sim_return_pct": s.get("sleeve_return_pct"),
                     "backtest_return_pct": 100 * float((bt.net * bt.weight).sum()) if len(bt) else None,
                     "sim_pnl_rs": s.get("net_pnl_rs"), "orders": s.get("orders"), "same_picks": s.get("picks_match_backtest")})
    df = pd.DataFrame(rows)
    corr = float(df[["sim_return_pct", "backtest_return_pct"]].dropna().corr().iloc[0, 1]) if len(df.dropna()) > 2 else None
    return core.clean({"mode": mode, "rows": rows, "correlation": corr,
                       "note": "Paper/shadow cycles re-simulate entries and exits on real 1-minute bars with the platform's own cost and fill "
                               "models; the backtest used the research return model. Differences show model-vs-execution slippage."})
