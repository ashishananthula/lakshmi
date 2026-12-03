"""Market-regime detection: Statistical Jump Model (Shu, Yu & Mulvey 2024), Gaussian HMM, 200-day MA rule.
All detectors are causal: the state on day t uses data up to t only."""
import numpy as np
import pandas as pd


class JumpModel:
    """argmin_s  sum_t ||x_t - mu_{s_t}||^2 + lam * #switches   (k-means with a switching penalty)."""

    def __init__(self, K=2, lam=15.0, iters=10, seed=0):
        self.K, self.lam, self.iters, self.seed = K, lam, iters, seed

    def _loss(self, X):
        return ((X[:, None, :] - self.mu[None]) ** 2).sum(2)

    def _viterbi(self, X):
        Lo = self._loss(X); T_, K = Lo.shape
        V = Lo[0].copy(); B = np.zeros((T_, K), dtype=np.int64); ar = np.arange(K)
        for t in range(1, T_):
            m, am = V.min(), V.argmin()
            sw = (m + self.lam) < V
            B[t] = np.where(sw, am, ar)
            V = Lo[t] + np.where(sw, m + self.lam, V)
        s = np.empty(T_, dtype=np.int64); s[-1] = V.argmin()
        for t in range(T_ - 1, 0, -1):
            s[t - 1] = B[t, s[t]]
        return s

    def fit(self, X):
        rng = np.random.default_rng(self.seed)
        mu = [X[rng.integers(len(X))]]
        for _ in range(1, self.K):
            d2 = np.min([((X - m) ** 2).sum(1) for m in mu], axis=0)
            mu.append(X[rng.choice(len(X), p=d2 / d2.sum())])
        self.mu = np.array(mu)
        for _ in range(self.iters):
            s = self._viterbi(X)
            for k in range(self.K):
                if (s == k).any():
                    self.mu[k] = X[s == k].mean(0)
        return self

    def filter(self, X):
        Lo = self._loss(X); V = Lo[0].copy(); out = np.empty(len(X), dtype=np.int64); out[0] = V.argmin()
        for t in range(1, len(X)):
            V = Lo[t] + np.minimum(V, V.min() + self.lam)
            out[t] = V.argmin()
        return out


def regime_features(mkt_ret: pd.Series) -> np.ndarray:
    m = mkt_ret.fillna(0)
    return np.column_stack([m.ewm(halflife=5).mean(),
                            np.log(np.sqrt((m ** 2).ewm(halflife=10).mean()) + 1e-6),
                            m.ewm(halflife=20).mean()])


def jump_regime(mkt_ret: pd.Series, train_end, lam=15.0) -> pd.Series:
    """1 = bad (high-volatility) regime. Fitted on data before train_end, filtered causally on all days."""
    X = regime_features(mkt_ret)
    tr = np.asarray(mkt_ret.index < pd.Timestamp(train_end))
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Z = (X - mu) / sd
    jm = JumpModel(K=2, lam=lam).fit(Z[tr])
    st = jm.filter(Z)
    return pd.Series((st == int(np.argmax(jm.mu[:, 1]))).astype(int), index=mkt_ret.index)


def hmm_regime(mkt_ret: pd.Series, train_end) -> pd.Series:
    from hmmlearn.hmm import GaussianHMM
    X = regime_features(mkt_ret)
    tr = np.asarray(mkt_ret.index < pd.Timestamp(train_end))
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
    Z = (X - mu) / sd
    h = GaussianHMM(2, covariance_type="full", n_iter=50, random_state=0).fit(Z[tr])
    logB = h._compute_log_likelihood(Z); A = h.transmat_
    a = np.exp(np.log(h.startprob_ + 1e-12) + logB[0] - (np.log(h.startprob_ + 1e-12) + logB[0]).max()); a /= a.sum()
    out = np.empty(len(Z), dtype=int); out[0] = a.argmax()
    for t in range(1, len(Z)):
        b = np.exp(logB[t] - logB[t].max()); a = (a @ A) * b; a /= a.sum(); out[t] = a.argmax()
    return pd.Series((out == int(np.argmax(h.means_[:, 1]))).astype(int), index=mkt_ret.index)


def ma200_regime(mkt_ret: pd.Series) -> pd.Series:
    idx = (1 + mkt_ret.fillna(0)).cumprod()
    return (idx <= idx.rolling(200).mean()).astype(int)
