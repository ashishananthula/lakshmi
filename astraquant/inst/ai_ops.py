"""Module 3 - AI intelligence: explanations, confidence, out-of-distribution checks, drift, model registry.

Explanations are exact TreeSHAP values from LightGBM (Booster.predict(pred_contrib=True)) for the real feature
rows of the day - nothing is templated. Drift uses the training statistics stored with the MLP scaler (feature
mean / std of the training set) and the walk-forward prediction history in pretest/results/zoo/scores.parquet.
"""
import hashlib, json, shutil
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .. import config as C
from . import audit, core, db, governance
from .security import AuthError, Principal

MODEL_FILES = {"LightGBM": "lightgbm.txt", "MLP": "mlp.pt", "LSTM": "lstm.pt", "DQN sizer": "dqn_kelly_sizer.pt",
               "XGBoost": "xgboost.json", "Random Forest": "random_forest.joblib", "Logistic Regression": "logreg.joblib",
               "Feature schema": "features.json"}
INFERENCE_MODELS = ("LightGBM", "MLP", "LSTM", "DQN sizer", "Feature schema")
_reload_hook = {}


def set_reload_hook(fn):
    _reload_hook["fn"] = fn


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ registry
def _zoo_metrics(name):
    key = {"Random Forest": "RandomForest", "Logistic Regression": "LogReg"}.get(name, name)
    try:
        z = pd.read_csv(C.ZOO / "leaderboard.csv")
        r = z[z.model == key]
        if len(r):
            r = r.iloc[0]
            return {"accuracy": r.accuracy, "f1": r.f1, "auc": r.roc_auc, "sharpe": r.sharpe, "cagr_pct": r.cagr_pct,
                    "basis": "walk-forward 2023-2026 (pretest/models_zoo.py)"}
    except Exception:
        pass
    return {}


def register_models() -> list:
    out = []
    for name, fn in MODEL_FILES.items():
        p = C.MODELS / fn
        if not p.exists():
            continue
        sha = _sha(p)
        ex = db.q1("SELECT * FROM model_versions WHERE name=? AND sha256=?", (name, sha))
        if ex:
            out.append(ex); continue
        active = db.q1("SELECT * FROM model_versions WHERE name=? AND status='ACTIVE'", (name,))
        n = db.q1("SELECT COUNT(*) n FROM model_versions WHERE name=?", (name,))["n"]
        store = core.data_dir() / "model_store" / name.replace(" ", "_") / sha[:12]
        store.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, store / fn)
        status = "ACTIVE" if active is None else "CANDIDATE"
        vid = db.x("INSERT INTO model_versions(name,version,sha256,path,store_path,metrics,status,created_at,notes) VALUES(?,?,?,?,?,?,?,?,?)",
                   (name, f"v{n+1}", sha, str(p), str(store / fn), core.dumps(_zoo_metrics(name)), status, core.now_iso(),
                    "registered from model folder" if status == "ACTIVE" else "file changed on disk without approval"))
        if status == "CANDIDATE":
            drift_event(name, "unapproved_model_change", "sha256", None, None, "high",
                        {"active_sha": active["sha256"][:12], "file_sha": sha[:12]})
        audit.log("system", "model.register", "model_version", vid, {"name": name, "sha256": sha[:16], "status": status})
        out.append(db.q1("SELECT * FROM model_versions WHERE id=?", (vid,)))
    return out


def integrity() -> dict:
    """Files used for inference must match the ACTIVE registered version."""
    bad = []
    for name in INFERENCE_MODELS:
        p = C.MODELS / MODEL_FILES[name]
        act = db.q1("SELECT sha256, version FROM model_versions WHERE name=? AND status='ACTIVE'", (name,))
        if not p.exists() or not act:
            bad.append({"model": name, "problem": "missing file or no active version"}); continue
        if _sha(p) != act["sha256"]:
            bad.append({"model": name, "problem": "file differs from the approved ACTIVE version"})
    return {"ok": not bad, "problems": bad,
            "versions": {r["name"]: r["version"] for r in db.q("SELECT name, version FROM model_versions WHERE status='ACTIVE'")}}


def versions():
    rows = db.q("SELECT id,name,version,sha256,status,created_at,promoted_at,promoted_by,notes,metrics FROM model_versions ORDER BY name, id")
    for r in rows:
        r["metrics"] = json.loads(r["metrics"] or "{}")
        r["sha256"] = r["sha256"][:16]
    return rows


def request_promotion(version_id: int, by: Principal, note=""):
    v = db.q1("SELECT * FROM model_versions WHERE id=?", (version_id,))
    if not v:
        raise AuthError(404, "not_found", "No such model version")
    if v["status"] == "ACTIVE":
        raise AuthError(409, "already_active", "Version is already active")
    return governance.request("model_promotion", f"Activate {v['name']} {v['version']} ({v['sha256'][:10]})",
                              {"version_id": version_id, "name": v["name"], "version": v["version"], "note": note}, by)


@governance.handler("model_promotion")
def _promote(p, appr, by):
    v = db.q1("SELECT * FROM model_versions WHERE id=?", (p["version_id"],))
    src = Path(v["store_path"])
    if not src.exists() or _sha(src) != v["sha256"]:
        raise RuntimeError("stored model artifact missing or corrupted")
    dst = C.MODELS / MODEL_FILES[v["name"]]
    shutil.copy2(src, dst)
    with db.tx() as c:
        c.execute("UPDATE model_versions SET status='ARCHIVED' WHERE name=? AND status='ACTIVE'", (v["name"],))
        c.execute("UPDATE model_versions SET status='ACTIVE', promoted_at=?, promoted_by=? WHERE id=?",
                  (core.now_iso(), f"{appr['requested_by']} / {by.username}", v["id"]))
    if "fn" in _reload_hook:
        _reload_hook["fn"]()
    return {"active": {v["name"]: v["version"]}, "reloaded": "fn" in _reload_hook}


# ------------------------------------------------------------------ drift events
def drift_event(subject, kind, metric, value, threshold, severity, detail=None):
    day = core.now_iso()[:10]
    ex = db.q1("SELECT id FROM drift_events WHERE subject=? AND kind=? AND substr(ts,1,10)=?", (subject, kind, day))
    if ex:
        return ex["id"]
    return db.x("INSERT INTO drift_events(ts,subject,kind,metric,value,threshold,severity,detail) VALUES(?,?,?,?,?,?,?,?)",
                (core.now_iso(), subject, kind, metric, value, threshold, severity, core.dumps(detail or {})))


def drift_events(limit=200):
    rows = db.q("SELECT * FROM drift_events ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["detail"] = json.loads(r["detail"] or "{}")
    return rows


# ------------------------------------------------------------------ walk-forward history (scores.parquet)
@lru_cache(maxsize=1)
def scores() -> pd.DataFrame:
    S = pd.read_parquet(C.ZOO / "scores.parquet")
    S["dt"] = pd.to_datetime(S.date.astype(str))
    rk = S.groupby("date")[list(C.HYBRID_WEIGHTS)].rank(pct=True)
    S["Hybrid"] = sum(w * rk[m] for m, w in C.HYBRID_WEIGHTS.items())
    return S


@lru_cache(maxsize=16)
def daily_ic(model: str) -> pd.Series:
    S = scores()
    def ic(g):
        g = g[[model, "r_v2"]].dropna()
        return spearmanr(g[model], g["r_v2"]).statistic if len(g) > 20 else np.nan
    return S.groupby("dt").apply(ic).dropna()


@lru_cache(maxsize=16)
def evaluation(model: str = "Hybrid") -> dict:
    """Automated performance evaluation: monthly rank IC, AUC (score vs profitable trade) and top-8 hit rate."""
    from sklearn.metrics import roc_auc_score
    S = scores()
    ic = daily_ic(model)
    out = []
    for m, g in S.groupby(S.dt.dt.to_period("M")):
        g = g[[model, "r_v2", "date"]].dropna()
        if len(g) < 100:
            continue
        y = (g.r_v2 > 0).astype(int)
        auc = roc_auc_score(y, g[model]) if y.nunique() == 2 else np.nan
        top = g[g.groupby("date")[model].rank(ascending=False, method="first") <= C.N_PICKS]
        out.append({"month": str(m), "ic": float(ic[ic.index.to_period("M") == m].mean()), "auc": float(auc),
                    "top8_hit": float((top.r_v2 > 0).mean()), "top8_avg_bps": float(1e4 * top.r_v2.mean()), "n": int(len(g))})
    base = ic[ic.index < "2026-01-01"]
    return core.clean({"model": model, "monthly": out, "ic_baseline_mean": float(base.mean()), "ic_baseline_sd": float(base.std()),
                       "ic_last60": float(ic.iloc[-60:].mean()), "days": int(len(ic)),
                       "basis": "walk-forward out-of-sample predictions, 2023-01 to 2026-10"})


@lru_cache(maxsize=1)
def calibration() -> pd.DataFrame:
    """Historical win rate of the hybrid score by within-day score decile (2023-2025)."""
    S = scores()
    S = S[(S.dt < "2026-01-01") & S.Hybrid.notna()]
    S = S.assign(dec=S.groupby("date").Hybrid.rank(pct=True).mul(10).clip(upper=9.999).astype(int))
    return S.groupby("dec").agg(win=("r_v2", lambda x: float((x > 0).mean())), avg_bps=("r_v2", lambda x: float(1e4 * x.mean())),
                                n=("r_v2", "size"))


def concept_drift() -> list:
    """Rolling 60-day rank IC vs its 2023-2025 baseline for each model; alert when it falls 2 standard errors below."""
    out = []
    for m in ("Hybrid", "LightGBM", "MLP", "LSTM"):
        ic = daily_ic(m)
        base = ic[ic.index < "2026-01-01"]
        mu, sd = base.mean(), base.std()
        last = ic.iloc[-60:]
        se = sd / np.sqrt(len(last))
        thr = mu - 2 * se
        status = "ALERT" if (last.mean() < thr or last.mean() < 0) else "OK"
        roll = ic.rolling(60).mean().dropna()
        out.append(core.clean({"model": m, "baseline_ic": mu, "last60_ic": last.mean(), "threshold": thr, "status": status,
                               "rolling": {"x": [d.strftime("%Y-%m-%d") for d in roll.index[::5]], "y": roll.to_numpy()[::5]}}))
        if status == "ALERT":
            drift_event(m, "concept_drift", "rank_ic_60d", float(last.mean()), float(thr), "high" if last.mean() < 0 else "medium",
                        {"baseline": mu})
    return out


def prediction_drift(model="LightGBM") -> dict:
    """PSI of the model's daily score distribution: last 60 sessions vs calendar 2025."""
    S = scores()
    ref = S[(S.dt >= "2025-01-01") & (S.dt < "2026-01-01")][model].dropna().to_numpy()
    days = sorted(S.dt.unique())[-60:]
    cur = S[S.dt.isin(days)][model].dropna().to_numpy()
    edges = np.unique(np.percentile(ref, np.linspace(0, 100, 11)))
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(ref, edges)[0] / len(ref)
    b = np.histogram(cur, edges)[0] / max(len(cur), 1)
    a, b = np.clip(a, 1e-6, None), np.clip(b, 1e-6, None)
    psi = float(np.sum((b - a) * np.log(b / a)))
    st = "ALERT" if psi > 0.25 else ("WATCH" if psi > 0.10 else "OK")
    if st == "ALERT":
        drift_event(model, "prediction_drift", "psi", psi, 0.25, "medium")
    return {"model": model, "psi": psi, "status": st, "reference": "2025", "current": "last 60 sessions"}


# ------------------------------------------------------------------ engine-based analytics (need LiveEngine)
def _z(le, X):
    Xi = le.imp.transform(pd.DataFrame(X, columns=le.feats))
    return (Xi - le.sc.mean_) / le.sc.scale_


def feature_drift(le) -> dict:
    """Live window features vs training distribution: standardized mean difference and std ratio per feature."""
    Z = _z(le, le.X)
    smd = np.nanmean(Z, axis=0)
    sdr = np.nanstd(Z, axis=0)
    rows = []
    for f, m, s in zip(le.feats, smd, sdr):
        st = "ALERT" if (abs(m) > 0.5 or s > 2 or s < 0.5) else ("WATCH" if abs(m) > 0.25 else "OK")
        rows.append({"feature": f, "smd": float(m), "std_ratio": float(s), "status": st})
    n_alert = sum(r["status"] == "ALERT" for r in rows)
    if n_alert > 0.2 * len(rows):
        drift_event("features", "feature_drift", "share_alert", n_alert / len(rows), 0.2, "medium")
    return {"rows": sorted(rows, key=lambda r: -abs(r["smd"])), "n_alert": n_alert, "n": len(rows),
            "window": f"{le.rows.date.min()}-{le.rows.date.max()}", "reference": "training-set mean/std stored with the MLP scaler"}


def ood_scores(le, X) -> np.ndarray:
    Z = np.nan_to_num(_z(le, X))
    return np.mean(Z ** 2, axis=1)


def explain(le, day: int, syms=None, top_k=6) -> dict:
    """Exact TreeSHAP contributions of LightGBM for each stock of `day` (or the requested symbols)."""
    m = (le.rows.date == day).to_numpy()
    R = le.rows[m].reset_index(drop=True)
    X = le.X[m].astype(np.float64)
    if syms is not None:
        keep = R.sym.isin(list(syms)).to_numpy()
        R, X = R[keep].reset_index(drop=True), X[keep]
    contrib = le.lgb.predict(X, pred_contrib=True)
    raw = contrib.sum(1)
    out = {}
    Z = np.nan_to_num(_z(le, X))
    for i, s in enumerate(R.sym):
        c = contrib[i, :-1]
        order = np.argsort(-np.abs(c))[:top_k]
        feats = [{"feature": le.feats[j], "value": None if np.isnan(X[i, j]) else float(X[i, j]), "z": float(Z[i, j]),
                  "contribution": float(c[j])} for j in order]
        out[s] = {"base": float(contrib[i, -1]), "raw_score": float(raw[i]), "top": feats}
    return out


def explanation_text(e: dict) -> str:
    """LightGBM is a regression on the trade's net return, so contributions are expressed in basis points."""
    parts = []
    for f in e["top"][:3]:
        d = "raised" if f["contribution"] > 0 else "lowered"
        val = "missing" if f["value"] is None else f"value {f['value']:.3g}, {f['z']:+.1f} sd vs training"
        parts.append(f"{f['feature']} ({val}) {d} it by {abs(f['contribution']) * 1e4:.1f} bps")
    return (f"LightGBM expected net return {e['raw_score'] * 1e4:+.1f} bps = base {e['base'] * 1e4:+.1f} bps + feature "
            f"contributions (TreeSHAP); strongest: " + "; ".join(parts) + ".")


def confidence(ranks: dict, score_pct: float, ood: float) -> dict:
    """confidence = 0.5 * within-day hybrid percentile + 0.5 * model agreement, x0.5 if out-of-distribution.
    agreement = 1 - (max - min) of the three model percentiles. Historical win rate of the score decile is attached."""
    r = np.array(list(ranks.values()))
    agree = 1 - (r.max() - r.min())
    conf = 0.5 * score_pct + 0.5 * agree
    if ood > 4:
        conf *= 0.5
    cal = calibration()
    dec = min(9, int(score_pct * 10))
    return {"confidence": float(conf), "agreement": float(agree), "ood": float(ood), "ood_flag": bool(ood > 4),
            "hist_win_rate_decile": float(cal.loc[dec, "win"]) if dec in cal.index else None,
            "hist_avg_bps_decile": float(cal.loc[dec, "avg_bps"]) if dec in cal.index else None}


def check_all(le=None) -> dict:
    out = {"concept": concept_drift(), "prediction": prediction_drift()}
    if le is not None:
        out["features"] = feature_drift(le)
    return out
