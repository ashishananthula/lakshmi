"""Live inference: loads the saved trained models and produces the morning's signals for one day.

Pipeline per day (timed): LightGBM -> MLP -> LSTM -> hybrid rank -> gap filter -> top 8 SELL -> DQN exposure.
The models were trained on data up to 31 Dec 2025, so any 2026 day here is genuinely unseen.
"""
import json, time
import numpy as np
import pandas as pd
import torch, torch.nn as nn
import lightgbm as lgb
from . import config as C, data


class MLP(nn.Module):
    def __init__(s, d):
        super().__init__()
        s.f = nn.Sequential(nn.Linear(d, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1))

    def forward(s, x):
        return s.f(x).squeeze(-1)


class LSTMNet(nn.Module):
    def __init__(s, d_seq, d_static):
        super().__init__()
        s.lstm = nn.LSTM(d_seq, 32, batch_first=True)
        s.head = nn.Sequential(nn.Linear(32 + d_static, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 1))

    def forward(s, xs, xt):
        _, (h, _) = s.lstm(xs)
        return s.head(torch.cat([h[-1], xt], 1)).squeeze(-1)


class LiveEngine:
    def __init__(self):
        meta = json.load(open(C.MODELS / "features.json"))
        self.feats, self.pf = meta["features"], meta["price_features"]
        self.lgb = lgb.Booster(model_file=str(C.MODELS / "lightgbm.txt"))
        m = torch.load(C.MODELS / "mlp.pt", weights_only=False)
        self.imp, self.sc = m["imp"], m["sc"]
        self.mlp = MLP(len(self.feats)); self.mlp.load_state_dict(m["state"]); self.mlp.eval()
        l = torch.load(C.MODELS / "lstm.pt", weights_only=False)
        self.seq_mu, self.seq_sd = l["seq_norm"]
        self.lstm = LSTMNet(len(self.pf), len(self.feats) - len(self.pf)); self.lstm.load_state_dict(l["state"]); self.lstm.eval()
        q = torch.load(C.MODELS / "dqn_kelly_sizer.pt", weights_only=False)
        self.q_mu, self.q_sd, self.actions = pd.Series(q["mu"]), pd.Series(q["sd"]), np.array(q["actions"])
        self.dqn = nn.Sequential(nn.Linear(len(self.q_mu), 32), nn.ReLU(), nn.Linear(32, len(self.actions)))
        self.dqn.load_state_dict(q["state"]); self.dqn.eval()
        self.rows, self.X, self.SEQ, _, _ = data.load_live_features()
        self.integ = pd.read_csv(C.INTEG / "daily.csv", index_col=0, parse_dates=True)

    def days(self):
        return sorted(self.rows.date.unique())

    def run_day(self, day: int) -> dict:
        m = (self.rows.date == day).to_numpy()
        R = self.rows[m].copy(); X = self.X[m]; SQ = self.SEQ[m]
        t = {}
        a = time.perf_counter()
        R["LightGBM"] = self.lgb.predict(X.astype(np.float64)); t["LightGBM"] = time.perf_counter() - a
        a = time.perf_counter()
        Xd = np.nan_to_num(np.clip(self.sc.transform(self.imp.transform(pd.DataFrame(X, columns=self.feats))), -6, 6)).astype(np.float32)
        with torch.no_grad():
            R["MLP"] = self.mlp(torch.tensor(Xd)).numpy()
        t["MLP"] = time.perf_counter() - a
        a = time.perf_counter()
        Sq = np.nan_to_num(np.clip((SQ - self.seq_mu) / self.seq_sd, -6, 6)).astype(np.float32)
        with torch.no_grad():
            R["LSTM"] = self.lstm(torch.tensor(Sq), torch.tensor(Xd[:, len(self.pf):])).numpy()
        t["LSTM"] = time.perf_counter() - a
        a = time.perf_counter()
        rk = R[list(C.HYBRID_WEIGHTS)].rank(pct=True)
        R["score"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())
        pool = R.nlargest(C.POOL, "score")
        picks = pool[pool.gap > 0].nlargest(C.N_PICKS, "score").copy()
        t["Rank + filter"] = time.perf_counter() - a
        # RL exposure from the morning state
        a = time.perf_counter()
        d = pd.Timestamp(str(day))
        hist = self.integ.hybrid_1x[self.integ.index < d]
        state = pd.Series({"m_gap": R.gap.mean(), "m_disp": R.gap.std(), "m_sig": R.sigma.mean(),
                           "r1": hist.iloc[-1] if len(hist) else 0.0, "r5": hist.iloc[-5:].sum(),
                           "v20": hist.iloc[-20:].std(), "regime": float(self.integ.regime.get(d, 0.0))})
        s = ((state[self.q_mu.index] - self.q_mu) / self.q_sd).clip(-5, 5).to_numpy(np.float32)
        with torch.no_grad():
            expo = float(self.actions[int(self.dqn(torch.tensor(s)).argmax())])
        t["DQN sizing"] = time.perf_counter() - a
        picks["side"] = "SELL (short at 09:15)"
        picks["weight"] = expo / C.N_PICKS
        picks["capital_Rs"] = picks.weight * C.CAPITAL * C.ALLOC_AI
        picks["qty"] = (picks.capital_Rs // picks.open).astype(int)
        return dict(picks=picks, exposure=expo, timings_ms={k: 1000 * v for k, v in t.items()},
                    n_universe=len(R), realized=float((picks.r_v2 * picks.weight).sum()), state=state)
