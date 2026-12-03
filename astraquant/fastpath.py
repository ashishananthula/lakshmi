"""Low-latency inference engine (microseconds).

Same trained models as astraquant.live, re-implemented without Python/pandas/sklearn overhead:
  * LightGBM  -> trees flattened to arrays, traversed by a numba-compiled loop (bit-identical output)
  * MLP, LSTM, DQN -> raw NumPy matrix maths with the trained weights (float32)
  * imputer + scaler -> precomputed median / mean / scale vectors
  * rank + filter -> argsort / argpartition (no pandas)

Two latency paths:
  full_path(X, SEQ, gap, state)     all models + selection + sizing     (can run pre-market)
  auction_path(score, gap, state)   09:08 critical path: gap filter -> top 8 -> DQN exposure -> order qty
"""
import os, time
import numpy as np
from numba import njit, prange
from threadpoolctl import threadpool_limits
from . import config as C
from .live import LiveEngine


# ------------------------------------------------------------------ LightGBM -> flat arrays
def _flatten_lgb(booster):
    dump = booster.dump_model()
    feat, thr, left, right, defl, mtype, leaf = [], [], [], [], [], [], []
    roots = []
    MT = {"None": 0, "Zero": 1, "NaN": 2}

    def add(node):
        if "leaf_value" in node and "split_index" not in node:
            leaf.append(node["leaf_value"])
            return -len(leaf)                          # leaf k encoded as -(k+1)
        i = len(feat)
        feat.append(node["split_feature"]); thr.append(node["threshold"])
        defl.append(1 if node.get("default_left", True) else 0); mtype.append(MT.get(node.get("missing_type", "None"), 0))
        left.append(0); right.append(0)
        left[i] = add(node["left_child"]); right[i] = add(node["right_child"])
        return i

    for t in dump["tree_info"]:
        roots.append(add(t["tree_structure"]))
    return (np.array(roots, np.int64), np.array(feat, np.int64), np.array(thr, np.float64), np.array(left, np.int64),
            np.array(right, np.int64), np.array(defl, np.int8), np.array(mtype, np.int8), np.array(leaf, np.float64))


@njit(cache=True, parallel=True, fastmath=False)
def _forest(X, roots, feat, thr, left, right, defl, mtype, leaf):
    n = X.shape[0]
    out = np.zeros(n)
    for i in prange(n):
        s = 0.0
        for t in range(roots.shape[0]):
            node = roots[t]
            while node >= 0:
                x = X[i, feat[node]]
                mt = mtype[node]
                if np.isnan(x):
                    if mt == 2 or mt == 1:
                        go = defl[node] == 1
                    else:
                        go = 0.0 <= thr[node]
                elif mt == 1 and abs(x) <= 1e-35:
                    go = defl[node] == 1
                else:
                    go = x <= thr[node]
                node = left[node] if go else right[node]
            s += leaf[-node - 1]
        out[i] = s
    return out


@njit(cache=True)
def _forest_serial(X, roots, feat, thr, left, right, defl, mtype, leaf):
    n = X.shape[0]
    out = np.zeros(n)
    for i in range(n):
        s = 0.0
        for t in range(roots.shape[0]):
            node = roots[t]
            while node >= 0:
                x = X[i, feat[node]]
                mt = mtype[node]
                if np.isnan(x):
                    if mt == 2 or mt == 1:
                        go = defl[node] == 1
                    else:
                        go = 0.0 <= thr[node]
                elif mt == 1 and abs(x) <= 1e-35:
                    go = defl[node] == 1
                else:
                    go = x <= thr[node]
                node = left[node] if go else right[node]
            s += leaf[-node - 1]
        out[i] = s
    return out


def _sig(x):
    return 1.0 / (1.0 + np.exp(-x))


@njit(cache=True)
def _pct_rank(v):
    """Percentile rank with ties averaged (same as pandas rank(pct=True))."""
    n = v.shape[0]
    o = np.argsort(v, kind="mergesort")
    r = np.empty(n)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and v[o[j + 1]] == v[o[i]]:
            j += 1
        avg = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            r[o[k]] = avg
        i = j + 1
    return r / n


class FastEngine:
    def __init__(self, eng: LiveEngine = None):
        self.eng = eng or LiveEngine()
        e = self.eng
        self._blas = threadpool_limits(limits=1, user_api="blas")   # tiny matrices: 1 BLAS thread is fastest
        self.npf = len(e.pf)
        self.trees = _flatten_lgb(e.lgb)
        self.med = e.imp.statistics_.astype(np.float32)
        self.mean = e.sc.mean_.astype(np.float32); self.scale = e.sc.scale_.astype(np.float32)
        sd = {k: v.detach().numpy().astype(np.float32) for k, v in e.mlp.state_dict().items()}
        self.mlp = [(sd["f.0.weight"].T.copy(), sd["f.0.bias"]), (sd["f.3.weight"].T.copy(), sd["f.3.bias"]),
                    (sd["f.5.weight"].T.copy(), sd["f.5.bias"])]
        ls = {k: v.detach().numpy().astype(np.float32) for k, v in e.lstm.state_dict().items()}
        self.Wih, self.Whh = ls["lstm.weight_ih_l0"].T.copy(), ls["lstm.weight_hh_l0"].T.copy()
        self.bl = ls["lstm.bias_ih_l0"] + ls["lstm.bias_hh_l0"]
        self.head = [(ls["head.0.weight"].T.copy(), ls["head.0.bias"]), (ls["head.3.weight"].T.copy(), ls["head.3.bias"])]
        self.smu = np.asarray(e.seq_mu, np.float32); self.ssd = np.asarray(e.seq_sd, np.float32)
        qd = {k: v.detach().numpy().astype(np.float32) for k, v in e.dqn.state_dict().items()}
        self.q = [(qd["0.weight"].T.copy(), qd["0.bias"]), (qd["2.weight"].T.copy(), qd["2.bias"])]
        self.q_mu = e.q_mu.to_numpy(np.float32); self.q_sd = e.q_sd.to_numpy(np.float32)
        self.state_keys = list(e.q_mu.index)
        self.actions = e.actions
        w = C.HYBRID_WEIGHTS
        self.w = np.array([w["LightGBM"], w["MLP"], w["LSTM"]])
        _forest_serial(np.zeros((2, len(e.feats))), *self.trees); _forest(np.zeros((32, len(e.feats))), *self.trees)  # JIT warm-up

    # -------------------------------------------------------------- models
    def lgb_predict(self, X64):
        """Parallel across stocks for a universe batch; serial for a handful of rows (no thread wake-up cost)."""
        if X64.shape[0] > 16 and os.environ.get("ASTRA_FOREST", "parallel") == "parallel":
            return _forest(X64, *self.trees)
        return _forest_serial(X64, *self.trees)

    def standardize(self, X):
        Xi = np.where(np.isnan(X), self.med, X)
        Z = np.clip((Xi - self.mean) / self.scale, -6, 6)
        return np.nan_to_num(Z).astype(np.float32)

    def mlp_predict(self, Z):
        h = np.maximum(Z @ self.mlp[0][0] + self.mlp[0][1], 0)
        h = np.maximum(h @ self.mlp[1][0] + self.mlp[1][1], 0)
        return (h @ self.mlp[2][0] + self.mlp[2][1])[:, 0]

    def lstm_predict(self, SQ, Zstatic):
        S = np.nan_to_num(np.clip((SQ - self.smu) / self.ssd, -6, 6)).astype(np.float32)
        n, T, _ = S.shape; H = self.Whh.shape[0]
        h = np.zeros((n, H), np.float32); c = np.zeros((n, H), np.float32)
        for t in range(T):
            g = S[:, t, :] @ self.Wih + h @ self.Whh + self.bl
            i, f, gg, o = _sig(g[:, :H]), _sig(g[:, H:2 * H]), np.tanh(g[:, 2 * H:3 * H]), _sig(g[:, 3 * H:])
            c = f * c + i * gg; h = o * np.tanh(c)
        z = np.maximum(np.concatenate([h, Zstatic], 1) @ self.head[0][0] + self.head[0][1], 0)
        return (z @ self.head[1][0] + self.head[1][1])[:, 0]

    def dqn_exposure(self, state_vec):
        s = np.clip((state_vec - self.q_mu) / self.q_sd, -5, 5).astype(np.float32)
        h = np.maximum(s @ self.q[0][0] + self.q[0][1], 0)
        return float(self.actions[int(np.argmax(h @ self.q[1][0] + self.q[1][1]))])

    # -------------------------------------------------------------- paths
    def score(self, X, SQ):
        Z = self.standardize(X)                      # NumPy work first ...
        p_m = self.mlp_predict(Z)
        p_s = self.lstm_predict(SQ, Z[:, self.npf:])
        p_l = self.lgb_predict(X.astype(np.float64))  # ... parallel numba trees last (their worker threads idle-spin afterwards)
        sc = self.w[0] * _pct_rank(p_l) + self.w[1] * _pct_rank(p_m.astype(np.float64)) + self.w[2] * _pct_rank(p_s.astype(np.float64))
        return sc, (p_l, p_m, p_s)

    def auction_path(self, score, gap, open_px, state_vec, capital):
        pool = np.argsort(-score, kind="stable")[:C.POOL]          # ties keep original order (= pandas nlargest)
        sel = pool[gap[pool] > 0][:C.N_PICKS]
        expo = self.dqn_exposure(state_vec)
        qty = np.floor(expo / C.N_PICKS * capital / open_px[sel]).astype(np.int64)
        return sel, expo, qty

    def full_path(self, X, SQ, gap, open_px, state_vec, capital):
        sc, _ = self.score(X, SQ)
        return self.auction_path(sc, gap, open_px, state_vec, capital)


def benchmark(fe: FastEngine, day, reps=1000):
    """Median / p99 latency in microseconds for each stage, on one real trading day's universe."""
    e = fe.eng
    m = (e.rows.date == day).to_numpy()
    R = e.rows[m]; X = e.X[m]; SQ = e.SEQ[m]
    gap = R.gap.to_numpy(); op = R.open.to_numpy().astype(np.float64)
    st = e.run_day(day)["state"][fe.state_keys].to_numpy(np.float32)
    cap = C.CAPITAL * C.ALLOC_AI
    X64 = X.astype(np.float64); Z = fe.standardize(X); sc, _ = fe.score(X, SQ)
    stages = {
        "LightGBM (numba)": lambda: fe.lgb_predict(X64),
        "Standardize": lambda: fe.standardize(X),
        "MLP (NumPy)": lambda: fe.mlp_predict(Z),
        "LSTM (NumPy)": lambda: fe.lstm_predict(SQ, Z[:, fe.npf:]),
        "DQN sizing (NumPy)": lambda: fe.dqn_exposure(st),
        "AUCTION critical path (filter+top8+DQN+qty)": lambda: fe.auction_path(sc, gap, op, st, cap),
        "FULL path (all models + selection + sizing)": lambda: fe.full_path(X, SQ, gap, op, st, cap),
        "Single stock: LightGBM": lambda: fe.lgb_predict(X64[:1]),
        "Single stock: all 3 models": lambda: fe.score(X[:2], SQ[:2]),
    }
    out = {}
    for k, f in stages.items():
        for _ in range(20):
            f()
        t = np.empty(reps)
        for i in range(reps):
            a = time.perf_counter_ns(); f(); t[i] = (time.perf_counter_ns() - a) / 1000
        out[k] = dict(median_us=float(np.median(t)), p99_us=float(np.percentile(t, 99)))
    out["_n_stocks"] = int(m.sum())
    return out
