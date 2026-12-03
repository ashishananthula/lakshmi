"""Module 7 - portfolio intelligence: allocation across strategies, attribution, what-if simulation (digital twin).

Inputs are the strategies' daily net returns from the walk-forward platform backtest (outputs/daily.parquet) plus any
paper / shadow P&L recorded in the ledger. Simulations are block-bootstrap resamples of history: they show a range
of outcomes under stated assumptions and are never forecasts or guarantees.
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.covariance import LedoitWolf

from .. import config as C
from . import core, db

STRATS = {"AI intraday sleeve": "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA": "Momentum + 200-day MA"}
BENCH = "Benchmark: NIFTY 500 EW buy & hold"
DISCLAIMER = ("Simulated from resampled 2023-2026 backtest returns. Past and simulated results do not guarantee future returns; "
              "the backtest carries survivorship bias and assumes the modelled costs.")


def returns() -> pd.DataFrame:
    d = pd.read_parquet(C.OUT / "daily.parquet")
    R = pd.DataFrame({k: d[v] for k, v in STRATS.items()})
    R["Cash"] = 0.0
    return R


def _metrics(r: pd.Series) -> dict:
    x = r.to_numpy()
    e = np.cumprod(1 + x)
    pk = np.maximum.accumulate(e)
    sd = x.std(ddof=1)
    dn = x[x < 0].std(ddof=1) if (x < 0).sum() > 2 else np.nan
    return {"cagr_pct": 100 * (e[-1] ** (252 / len(x)) - 1), "vol_pct": 100 * sd * np.sqrt(252),
            "sharpe": x.mean() / sd * np.sqrt(252) if sd else np.nan, "sortino": x.mean() / dn * np.sqrt(252) if dn else np.nan,
            "maxdd_pct": 100 * ((pk - e) / pk).max(), "total_pct": 100 * (e[-1] - 1)}


def optimise(method: str = "risk_parity", strategies=None, lookback: int = 252, cash_floor: float = 0.0) -> dict:
    R = returns()
    cols = [s for s in (strategies or list(STRATS)) if s in R.columns and s != "Cash"]
    X = R[cols].iloc[-lookback:]
    cov = LedoitWolf().fit(X.to_numpy()).covariance_ * 252
    mu = X.mean().to_numpy() * 252
    mu_s = 0.5 * mu + 0.5 * mu.mean()                       # shrink means toward the grand mean
    n = len(cols)
    budget = 1 - cash_floor
    if method == "equal":
        w = np.ones(n) / n
    elif method == "inverse_vol":
        iv = 1 / np.sqrt(np.diag(cov)); w = iv / iv.sum()
    elif method in ("risk_parity", "min_variance", "max_sharpe"):
        def rc(w):
            p = w @ cov @ w; m = cov @ w
            return np.sum((w * m / p - 1 / n) ** 2)
        obj = {"risk_parity": rc, "min_variance": lambda w: w @ cov @ w,
               "max_sharpe": lambda w: -(w @ mu_s) / np.sqrt(w @ cov @ w)}[method]
        res = minimize(obj, np.ones(n) / n, bounds=[(0, 1)] * n, constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}], method="SLSQP")
        w = np.clip(res.x, 0, 1); w = w / w.sum()
    else:
        raise ValueError("method must be equal, inverse_vol, risk_parity, min_variance or max_sharpe")
    w = w * budget
    port = (R[cols] * w).sum(axis=1)
    rc_ = w * (cov @ w) / (w @ cov @ w)
    out = {"method": method, "lookback_days": lookback, "weights": dict(zip(cols, w)), "cash": 1 - w.sum(),
           "risk_contribution": dict(zip(cols, rc_ * w.sum())), "expected_return_shrunk_pct": float(100 * w @ mu_s),
           "expected_vol_pct": float(100 * np.sqrt(w @ cov @ w)), "corr": np.corrcoef(X.to_numpy().T).tolist(),
           "names": cols, "backtest": _metrics(port), "basis": "BACKTEST returns, Ledoit-Wolf covariance, shrunk means"}
    return core.clean(out)


def vol_target(r: pd.Series, target: float, lookback=20, cap=1.0) -> pd.Series:
    rv = r.rolling(lookback, min_periods=10).std().shift(1) * np.sqrt(252)
    return (target / rv).clip(upper=cap).fillna(cap)


def attribution(weights: dict = None) -> dict:
    R = returns()
    w = weights or {"AI intraday sleeve": C.ALLOC_AI, "Momentum + 200-day MA": 1 - C.ALLOC_AI}
    rows = []
    for y, g in R.groupby(R.index.year):
        port = sum(g[k] * v for k, v in w.items())
        tot = (1 + port).prod() - 1
        row = {"year": int(y), "portfolio_pct": 100 * tot}
        for k, v in w.items():                       # log-return attribution (adds up exactly in log space)
            row[k] = 100 * tot * (np.log1p(g[k] * v).sum() / np.log1p(port).sum()) if np.log1p(port).sum() else 0.0
        rows.append(row)
    return core.clean({"weights": w, "rows": rows, "basis": "BACKTEST"})


def utilisation() -> dict:
    d = pd.read_parquet(C.OUT / "daily.parquet")
    eq = pd.read_parquet(C.OUT / "equity.parquet")
    h = pd.read_parquet(C.OUT / "mom_holdings.parquet")
    mom_inv = h.groupby("date").w.sum().reindex(d.index).ffill().fillna(0)
    ai = d["rl_exposure"].fillna(0)
    used = C.ALLOC_AI * ai + (1 - C.ALLOC_AI) * mom_inv
    paper = db.q("SELECT mode, strategy, SUM(ABS(qty)*avg_price) gross FROM positions WHERE qty<>0 GROUP BY mode, strategy")
    return core.clean({"x": [x.strftime("%Y-%m-%d") for x in d.index], "ai": (100 * C.ALLOC_AI * ai).round(2).tolist(),
                       "momentum": (100 * (1 - C.ALLOC_AI) * mom_inv).round(2).tolist(), "total": (100 * used).round(2).tolist(),
                       "avg_utilisation_pct": float(100 * used.mean()), "latest_equity": float(eq.total.iloc[-1]),
                       "paper_books": paper, "basis": "BACKTEST capital use; paper_books = current simulated positions"})


def simulate(capital: float = C.CAPITAL, weights: dict = None, vol_target_pct: float = None, horizon_days: int = 252,
             n_paths: int = 2000, scenario: str = "base", crash_pct: float = -0.15, cost_bps_extra: float = 0.0,
             max_dd_stop_pct: float = None, seed: int = 11) -> dict:
    """What-if / digital twin. scenario: base | crash (one-day market shock on day 1, scaled by each strategy's beta)
    | stressed_regime (resample only days when the 200-day-MA regime was bearish) | high_vol (returns x1.5)."""
    R = returns()
    d = pd.read_parquet(C.OUT / "daily.parquet")
    w = weights or {"AI intraday sleeve": C.ALLOC_AI, "Momentum + 200-day MA": 1 - C.ALLOC_AI}
    w = {k: float(v) for k, v in w.items() if k in R.columns and v > 0}
    if sum(w.values()) > 1.0 + 1e-9:
        raise ValueError("weights add up to more than 100% (no leverage)")
    port = sum(R[k] * v for k, v in w.items())
    if cost_bps_extra:
        port = port - cost_bps_extra / 1e4 * C.ALLOC_AI * 2 * d["rl_exposure"].fillna(0) * (w.get("AI intraday sleeve", 0) / C.ALLOC_AI)
    if vol_target_pct:
        port = port * vol_target(port, vol_target_pct / 100)
    pool = port.to_numpy()
    assumptions = [f"Daily returns resampled in 10-day blocks from {len(pool)} backtest days (2023-01 to 2026-10)",
                   f"Weights: {', '.join(f'{k} {100*v:.0f}%' for k, v in w.items())}; cash {100*(1-sum(w.values())):.0f}%",
                   "Costs as in the backtest" + (f" plus {cost_bps_extra:g} bps per side on the AI sleeve" if cost_bps_extra else "")]
    if scenario == "stressed_regime":
        reg = d["mom_regime"].fillna(0).to_numpy() > 0
        if reg.sum() > 30:
            pool = pool[reg]
            assumptions.append(f"Only the {int(reg.sum())} days flagged as a stressed regime are resampled")
    if scenario == "high_vol":
        pool = pool * 1.5
        assumptions.append("All daily returns scaled by 1.5 (volatility +50%, same Sharpe)")
    rng = np.random.default_rng(seed)
    blk = 10
    nb = horizon_days // blk + 1
    starts = rng.integers(0, len(pool) - blk, size=(n_paths, nb))
    paths = np.stack([pool[s:s + blk] for s in starts.ravel()]).reshape(n_paths, -1)[:, :horizon_days]
    if scenario == "crash":
        mkt = d[BENCH].to_numpy()
        beta = sum(v * (np.cov(R[k], mkt)[0, 1] / mkt.var(ddof=1)) for k, v in w.items())
        paths[:, 0] = beta * crash_pct + paths[:, 0]
        assumptions.append(f"Day-1 market shock {100*crash_pct:.0f}% transmitted through portfolio beta {beta:.2f}")
    eq = capital * np.cumprod(1 + paths, axis=1)
    if max_dd_stop_pct:
        pk = np.maximum.accumulate(eq, axis=1)
        hit = (1 - eq / pk) >= max_dd_stop_pct / 100
        first = np.where(hit.any(1), hit.argmax(1), horizon_days)
        for i, f in enumerate(first):
            if f < horizon_days:
                eq[i, f:] = eq[i, f]
        assumptions.append(f"Drawdown circuit breaker moves to cash at -{max_dd_stop_pct:g}%")
    pk = np.maximum.accumulate(eq, axis=1)
    mdd = (1 - eq / pk).max(1)
    final = eq[:, -1]
    ret = final / capital - 1
    bands = {str(p): np.percentile(eq, p, axis=0)[::5].tolist() for p in (5, 25, 50, 75, 95)}
    out = {"capital": capital, "horizon_days": horizon_days, "n_paths": n_paths, "scenario": scenario, "assumptions": assumptions,
           "bands": bands, "t": list(range(0, horizon_days, 5)),
           "final": {"p5": float(np.percentile(final, 5)), "p50": float(np.median(final)), "p95": float(np.percentile(final, 95))},
           "return_pct": {"p5": 100 * float(np.percentile(ret, 5)), "p50": 100 * float(np.median(ret)), "p95": 100 * float(np.percentile(ret, 95))},
           "maxdd_pct": {"p50": 100 * float(np.median(mdd)), "p95": 100 * float(np.percentile(mdd, 95))},
           "prob_loss": float((ret < 0).mean()), "prob_dd_over_10": float((mdd > 0.10).mean()),
           "disclaimer": DISCLAIMER, "basis": "SIMULATED"}
    return core.clean(out)


def twin() -> dict:
    """Digital twin seed: current paper book + current allocation, simulated forward one quarter."""
    pos = db.q("SELECT mode, strategy, symbol, qty, avg_price FROM positions WHERE qty<>0")
    led = db.q("SELECT mode, SUM(amount) pnl FROM ledger GROUP BY mode")
    sim = simulate(horizon_days=63, n_paths=1000)
    return core.clean({"positions": pos, "pnl_by_mode": led, "projection": sim})


def save_allocation(res: dict, by):
    from . import audit, governance
    aid = db.x("INSERT INTO allocations(ts,method,weights,metrics,created_by,status) VALUES(?,?,?,?,?,?)",
               (core.now_iso(), res["method"], core.dumps(res["weights"]), core.dumps(res["backtest"]), by.username, "PROPOSED"))
    ap = governance.request("allocation_change", f"Apply {res['method']} allocation",
                            {"allocation_id": aid, "weights": res["weights"]}, by)
    audit.log(by.username, "portfolio.allocation_proposed", "allocation", aid, {"weights": res["weights"]})
    return {"allocation_id": aid, "approval": ap}


def _apply_alloc(p, appr, by):
    db.x("UPDATE allocations SET status='SUPERSEDED' WHERE status='ACTIVE'")
    db.x("UPDATE allocations SET status='ACTIVE' WHERE id=?", (p["allocation_id"],))
    return {"active_allocation": p["allocation_id"], "weights": p["weights"],
            "note": "recorded as the target allocation for paper trading; the historical backtest is unchanged"}


def active_allocation():
    r = db.q1("SELECT * FROM allocations WHERE status='ACTIVE' ORDER BY id DESC LIMIT 1")
    import json
    if r:
        r["weights"] = json.loads(r["weights"]); r["metrics"] = json.loads(r["metrics"] or "{}")
    return r


from . import governance as _g  # noqa: E402
_g.handler("allocation_change")(_apply_alloc)
