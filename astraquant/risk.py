"""Risk & portfolio layer: costs, volatility targeting, regime scaling, limits, stress tests."""
from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass
class RiskLimits:
    max_gross: float = 1.0          # no leverage
    max_weight: float = 0.10        # per stock in the momentum sleeve
    daily_loss_stop: float = -0.05  # flag days breaching -5% of capital


def turnover_cost(W: pd.DataFrame, bps: float) -> pd.Series:
    """Cost of trading from yesterday's weights to today's, bps per side of traded value."""
    turn = (W - W.shift(1)).abs().sum(1).fillna(0)
    return turn * bps / 1e4, turn


def vol_target_scale(r: pd.Series, target_ann: float = 0.15, lookback: int = 20, cap: float = 1.0) -> pd.Series:
    """Exposure multiplier from trailing realized vol (lagged one day -> no look-ahead)."""
    rv = r.rolling(lookback, min_periods=10).std().shift(1) * np.sqrt(252)
    return (target_ann / rv).clip(upper=cap).fillna(1.0)


def regime_scale(regime: pd.Series, bad_scale: float = 0.5) -> pd.Series:
    return regime.map({1: bad_scale, 0: 1.0}).fillna(1.0)


def apply_limits(W: pd.DataFrame, lim: RiskLimits) -> pd.DataFrame:
    W = W.clip(upper=lim.max_weight)
    g = W.abs().sum(1)
    return W.div(np.maximum(g / lim.max_gross, 1.0), axis=0)


def slippage_stress(r: pd.Series, trades_frac: pd.Series, bps: float) -> pd.Series:
    """Extra cost per side on the intraday sleeve: trades_frac = fraction of capital traded that day."""
    return r - 2 * bps / 1e4 * trades_frac.reindex(r.index).fillna(0)
