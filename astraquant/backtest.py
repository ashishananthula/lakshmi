"""Backtester and performance metrics."""
import numpy as np
import pandas as pd
from .risk import turnover_cost


def backtest_weights(W: pd.DataFrame, R: pd.DataFrame, cost_bps: float):
    """W = weights decided at close of day t (held from t+1). Returns daily net returns and turnover."""
    Wl = W.shift(1).fillna(0.0)
    gross = (Wl * R.reindex_like(Wl).fillna(0)).sum(1)
    cost, turn = turnover_cost(Wl, cost_bps)
    return gross - cost, turn


def metrics(r: pd.Series, trade_returns=None, capital: float = 1_000_000) -> dict:
    r = pd.Series(r).fillna(0.0)
    x = r.to_numpy(); n = len(x)
    if n < 2:
        return {}
    e = np.cumprod(1 + x); pk = np.maximum.accumulate(np.r_[1, e])[1:]
    sd = x.std(ddof=1); dn = x[x < 0].std(ddof=1) if (x < 0).sum() > 1 else np.nan
    cagr = e[-1] ** (252 / n) - 1
    mdd = ((pk - e) / pk).max()
    out = {"ROI_%": 100 * (e[-1] - 1), "CAGR_%": 100 * cagr, "Volatility_%": 100 * sd * np.sqrt(252),
           "Sharpe": x.mean() / sd * np.sqrt(252) if sd > 0 else np.nan,
           "Sortino": x.mean() / dn * np.sqrt(252) if dn and dn > 0 else np.nan,
           "MaxDD_%": 100 * mdd, "Calmar": cagr / mdd if mdd > 0 else np.nan,
           "WinDays_%": 100 * (x[x != 0] > 0).mean(), "WorstDay_%": 100 * x.min(), "BestDay_%": 100 * x.max(),
           "NetProfit_Rs": capital * (e[-1] - 1), "Days": n}
    if trade_returns is not None and len(trade_returns):
        t = np.asarray(trade_returns)
        out.update({"Trades": len(t), "WinRate_%": 100 * (t > 0).mean(),
                    "ProfitFactor": t[t > 0].sum() / -t[t < 0].sum() if (t < 0).any() else np.nan,
                    "AvgTrade_%": 100 * t.mean()})
    return out


def yearly(r: pd.Series) -> pd.Series:
    return r.groupby(r.index.year).apply(lambda x: 100 * ((1 + x).prod() - 1))


def monthly_table(r: pd.Series) -> pd.DataFrame:
    m = r.groupby(r.index.to_period("M")).apply(lambda x: 100 * ((1 + x).prod() - 1))
    T = pd.DataFrame({"r": m}); T["Y"] = T.index.year; T["M"] = T.index.month
    P = T.pivot(index="Y", columns="M", values="r")
    P["Year"] = yearly(r)
    return P
