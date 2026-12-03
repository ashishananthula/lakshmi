"""Turns model outputs into trading signals - exactly as the platform does each morning.

A. AI intraday sleeve, 30 unseen trading days of 2026 (saved production models, astraquant/live.py):
     09:00 features -> 09:05 LightGBM / MLP / LSTM scores -> 09:06 hybrid rank -> TRADE (top 8 after filters) / HOLD
     -> 09:07 DQN chooses exposure (25-100% of the sleeve) -> position size and quantity at the open price.
   Each signal carries: rank, hybrid score, the three model ranks, confidence (agreement of the three models),
   regime, exposure, capital, quantity and - after the close - the realised net return.
B. Momentum sleeve, every month 2023 -> Oct 2026 (from the backtest holdings):
     BUY (enters the top 20), SELL (leaves), HOLD (stays), REDUCE / ADD (weight cut / restored by the 200-day MA filter).
C. Signal quality: realised next-day outcome of TRADE vs HOLD candidates.

Outputs -> outputs/: ai_signals_2026.csv, ai_signal_summary.csv, momentum_signals.csv, momentum_signal_counts.csv,
                     signal_quality.json, signal_schema.json, fig_signals.png
Run:  python review2/04_trading_signal_generation/generate_signals.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, PAL, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from astraquant.live import LiveEngine  # noqa: E402

OUT = out_dir(__file__)
POOL = 30                                   # candidates shown per day (highest hybrid scores)
le = LiveEngine()
regime_series = le.integ.regime

# ------------------------------------------------------------------ A. AI sleeve, day by day
sig_rows, summ = [], []
for day in le.days():
    o = le.run_day(day)                                  # the production decision for that morning
    m = (le.rows.date == day).to_numpy()
    R = le.rows[m].copy()
    Xd = le.X[m]
    R["LightGBM"] = le.lgb.predict(Xd.astype(np.float64))
    import torch
    Z = np.nan_to_num(np.clip(le.sc.transform(le.imp.transform(pd.DataFrame(Xd, columns=le.feats))), -6, 6)).astype(np.float32)
    Sq = np.nan_to_num(np.clip((le.SEQ[m] - le.seq_mu) / le.seq_sd, -6, 6)).astype(np.float32)
    with torch.no_grad():
        R["MLP"] = le.mlp(torch.tensor(Z)).numpy()
        R["LSTM"] = le.lstm(torch.tensor(Sq), torch.tensor(Z[:, len(le.pf):])).numpy()
    rk = R[list(C.HYBRID_WEIGHTS)].rank(pct=True)
    R["score"] = sum(w * rk[k] for k, w in C.HYBRID_WEIGHTS.items())
    R = R.join(rk.add_prefix("rank_"))
    R["confidence"] = 1 - rk.std(axis=1) / 0.5           # 1 = the three models agree perfectly
    R = R.nlargest(POOL, "score").reset_index(drop=True)
    picks = o["picks"].set_index("sym")
    d = pd.Timestamp(str(day))
    reg = "stressed" if float(regime_series.get(d, 0)) >= 0.5 else "normal"
    for k, r in R.iterrows():
        trade = r.sym in picks.index
        sig_rows.append(dict(date=str(d.date()), sym=r.sym, signal="TRADE" if trade else "HOLD", rank=k + 1, hybrid_score=round(r.score, 4),
                             rank_lightgbm=round(r.rank_LightGBM, 3), rank_mlp=round(r.rank_MLP, 3), rank_lstm=round(r.rank_LSTM, 3),
                             confidence=round(r.confidence, 3), regime=reg, rl_exposure=o["exposure"] if trade else 0.0,
                             capital_rs=round(float(picks.capital_Rs[r.sym]), 0) if trade else 0.0,
                             qty=int(picks.qty[r.sym]) if trade else 0, open_price=round(r.open, 2),
                             realised_net_return_pct=round(100 * r.r_v2, 3),
                             model_version="lightgbm.txt+mlp.pt+lstm.pt+dqn_kelly_sizer.pt (trained to 2025-12-31)"))
    summ.append(dict(date=str(d.date()), trades=len(picks), rl_exposure=o["exposure"], regime=reg,
                     universe_avg_net_return_pct=round(100 * float(le.rows[m].r_v2.mean()), 3),
                     sleeve_return_pct=round(100 * o["realized"], 3)))
S = pd.DataFrame(sig_rows)
S.to_csv(OUT / "ai_signals_2026.csv", index=False)
SU = pd.DataFrame(summ)
SU.to_csv(OUT / "ai_signal_summary.csv", index=False)
print(f"[AI] {S.date.nunique()} days, {int((S.signal == 'TRADE').sum())} TRADE and {int((S.signal == 'HOLD').sum())} HOLD signals; "
      f"exposure mix {SU.rl_exposure.value_counts().to_dict()}")

# ------------------------------------------------------------------ B. momentum sleeve rebalances
H = pd.read_parquet(C.OUT / "mom_holdings.parquet")
W = H.pivot(index="date", columns="sym", values="w").fillna(0.0)
chg = W.diff().abs().sum(axis=1) > 1e-9
chg.iloc[0] = True
mrows = []
prev = pd.Series(0.0, index=W.columns)
for d in W.index[chg]:
    now = W.loc[d]
    for s in now.index[(now > 0) | (prev > 0)]:
        a, b = prev[s], now[s]
        sig = "BUY" if a == 0 and b > 0 else "SELL" if b == 0 else "REDUCE" if b < a - 1e-9 else "ADD" if b > a + 1e-9 else "HOLD"
        mrows.append(dict(date=str(d.date()), sym=s, signal=sig, weight_before=round(a, 4), weight_after=round(b, 4)))
    prev = now
M = pd.DataFrame(mrows)
M.to_csv(OUT / "momentum_signals.csv", index=False)
MC = M.groupby("signal").size().rename("count")
MC.to_csv(OUT / "momentum_signal_counts.csv")
print("[momentum]", M.date.nunique(), "rebalance dates;", MC.to_dict())

# ------------------------------------------------------------------ C. signal quality (realised outcome, unseen 2026 days)
q = S.groupby("signal").realised_net_return_pct.agg(["count", "mean", lambda x: (x > 0).mean() * 100])
q.columns = ["signals", "avg_net_return_pct", "share_positive_pct"]
m_all = le.rows.r_v2.dropna()
by_conf = S[S.signal == "TRADE"].assign(conf_bucket=lambda d: pd.qcut(d.confidence, 2, labels=["lower confidence", "higher confidence"]))
cq = by_conf.groupby("conf_bucket", observed=True).realised_net_return_pct.agg(["count", "mean"]).round(3)
q.loc["ALL STOCKS (universe average)"] = [int(m_all.size), float(100 * m_all.mean()), float(100 * (m_all > 0).mean())]
json.dump(dict(by_signal=q.round(3).to_dict(orient="index"), trade_by_confidence=cq.to_dict(orient="index"),
               days=int(S.date.nunique()), avg_daily_sleeve_return_pct=round(float(SU.sleeve_return_pct.mean()), 3),
               note="Unseen 2026 days. Returns are after costs. 30 days is a small sample - see folder 5 for 2023-2026."),
          open(OUT / "signal_quality.json", "w"), indent=2, default=str)
print(q.round(3))
json.dump({"signal": "TRADE | HOLD (AI sleeve)  or  BUY | SELL | HOLD | REDUCE | ADD (momentum sleeve)",
           "model": "hybrid of LightGBM + MLP + LSTM; size from DQN", "confidence": "1 - std of the three model ranks / 0.5",
           "regime": "normal | stressed (Jump Model)", "explanation": "top TreeSHAP features (platform: /api/inst/ai/explain)",
           "risk": "independent risk check: approve / resize / reject with reason (platform risk engine)",
           "timestamp_and_version": "decision time + model file versions"}, open(OUT / "signal_schema.json", "w"), indent=2)

fig, ax = plt.subplots(1, 2, figsize=(12, 3.8))
ax[0].bar(range(len(SU)), SU.rl_exposure * 100, color=PAL["sage"]); ax[0].set_title("DQN capital deployed each 2026 day (%)")
ax[0].set_xticks(range(0, len(SU), 5)); ax[0].set_xticklabels(SU.date[::5], rotation=30, fontsize=8)
ax[1].bar(MC.index, MC.values, color=[PAL["teal"], PAL["gold"], PAL["sage"], PAL["red"], PAL["light"]][:len(MC)])
ax[1].set_title("Momentum signals at monthly rebalances, 2023 → Oct 2026")
save(fig, OUT / "fig_signals.png")
