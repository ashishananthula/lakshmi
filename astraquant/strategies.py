"""Strategy engine.

MomentumMA200  - portfolio model: monthly top-N vol-adjusted momentum, long only, 50% cash in bad regime.
AIGapShort     - intraday AI model (Model D setup): score = LightGBM 50% + MLP 25% + LSTM 25%;
                 pool 30 -> stocks gapping up at 09:15 -> SELL (short) top 8 at the open, buy back 14:48:30,
                 2-sigma/1-sigma stop; capital exposure 0.25-1x chosen each morning by the DQN agent.
Both emit signals in one format: date, sym, side (BUY/SELL/HOLD), weight, score.
"""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
from . import config as C, features as F, regime as RG
from .risk import RiskLimits, apply_limits, regime_scale
from .backtest import backtest_weights


@dataclass
class MomentumMA200:
    top_n: int = C.MOM_TOP_N
    regime: str = "ma200"            # 'ma200' | 'jump' | 'hmm' | 'none'
    bad_scale: float = C.MOM_BAD_REGIME_SCALE
    cost_bps: float = C.DELIVERY_COST_BPS
    limits: RiskLimits = field(default_factory=RiskLimits)

    def run(self, panel: dict, start="2022-11-16"):
        close, value = panel["close"], panel["value"]
        R = F.returns(close)
        mkt = R.mean(1)
        score = F.momentum_score(close, value)
        dates = close.index
        per = dates.to_period("M")
        rebal = dates[np.r_[True, per[1:] != per[:-1]]]
        W = pd.DataFrame(0.0, index=dates, columns=close.columns)
        cur = pd.Series(0.0, index=close.columns)
        for d in dates:
            if d in rebal and d >= pd.Timestamp(start) - pd.Timedelta(days=40):
                i = dates.get_loc(d)
                s = score.iloc[i - 1].dropna() if i > 0 else pd.Series(dtype=float)
                if len(s) >= self.top_n:
                    cur = pd.Series(0.0, index=close.columns); cur[s.nlargest(self.top_n).index] = 1.0 / self.top_n
            W.loc[d] = cur.values
        W = apply_limits(W, self.limits)
        if self.regime == "ma200":
            reg = RG.ma200_regime(mkt)
        elif self.regime == "jump":
            reg = RG.jump_regime(mkt, start)
        elif self.regime == "hmm":
            reg = RG.hmm_regime(mkt, start)
        else:
            reg = pd.Series(0, index=dates)
        W = W.mul(regime_scale(reg, self.bad_scale), axis=0)
        net, turn = backtest_weights(W, R, self.cost_bps)
        keep = dates >= pd.Timestamp(start)
        self.weights, self.regime_series, self.score = W, reg, score
        return net[keep], turn[keep]

    def signals(self, date) -> pd.DataFrame:
        """Target portfolio as of `date` with BUY/SELL/HOLD vs the previous day."""
        W = self.weights
        i = W.index.get_indexer([pd.Timestamp(date)], method="pad")[0]
        now, prev = W.iloc[i], W.iloc[i - 1] if i > 0 else W.iloc[i] * 0
        syms = now[(now > 0) | (prev > 0)].index
        side = np.where(now[syms] > prev[syms] + 1e-9, "BUY", np.where(now[syms] < prev[syms] - 1e-9, "SELL", "HOLD"))
        sc = self.score.iloc[max(i - 1, 0)].reindex(syms)
        return pd.DataFrame({"date": W.index[i].date(), "sym": syms, "side": side, "weight": now[syms].values,
                             "score": sc.values}).sort_values("weight", ascending=False)


@dataclass
class AIGapShort:
    model: str = "Hybrid"            # 'Hybrid' (LightGBM+MLP+LSTM) or any single model column
    use_rl: bool = True
    pool: int = C.POOL
    n: int = C.N_PICKS
    extra_slip_bps: float = 0.0

    def run(self, S: pd.DataFrame, rl_exposure: pd.Series = None):
        S = S.copy()
        if self.model == "Hybrid":
            rk = S.groupby("date")[list(C.HYBRID_WEIGHTS)].rank(pct=True)
            S["score"] = sum(w * rk[m] for m, w in C.HYBRID_WEIGHTS.items())
        else:
            S["score"] = S[self.model]
        S = S[S.date >= 20230101]
        D = S[np.isfinite(S.score)]
        D = D[D.groupby("date").score.rank(ascending=False, method="first") <= self.pool]
        D = D[D.gap > 0]
        P = D[D.groupby("date").score.rank(ascending=False, method="first") <= self.n].copy()
        days = pd.DatetimeIndex(sorted(S.dt.unique()))
        expo = rl_exposure.reindex(days).fillna(1.0) if (self.use_rl and rl_exposure is not None) else pd.Series(1.0, index=days)
        P["net"] = P.r_v2 - 2 * self.extra_slip_bps / 1e4
        P["exposure"] = P.dt.map(expo)
        P["weight"] = P.exposure / self.n
        P["side"] = "SELL"
        r = (P.net * P.weight).groupby(P.dt).sum().reindex(days).fillna(0.0)
        self.picks, self.exposure = P, expo
        return r, P

    def signals(self, date) -> pd.DataFrame:
        P = self.picks[self.picks.dt == pd.Timestamp(date)]
        return P[["dt", "sym", "side", "weight", "score", "gap"]].rename(columns={"dt": "date"}).sort_values("score", ascending=False)
