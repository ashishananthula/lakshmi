"""
AstraQuant X 2026 - PS16 dashboard: AI-Powered Algorithmic Trading Platform (NSE).
Run:  streamlit run app.py
Reads only result files produced by models_zoo.py / model_d_1x.py (pretest/results).
"""
import os, json, time
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
Z = os.path.join(HERE, "results", "zoo")
st.set_page_config(page_title="AstraQuant PS16", layout="wide")


@st.cache_data
def load():
    L = pd.read_csv(os.path.join(Z, "leaderboard.csv"))
    Y = pd.read_csv(os.path.join(Z, "yearly.csv"))
    D = pd.read_csv(os.path.join(Z, "daily_returns.csv"), index_col=0, parse_dates=True)
    RL = pd.read_csv(os.path.join(Z, "rl_exposure.csv"), index_col=0, parse_dates=True)
    RLt = pd.read_csv(os.path.join(Z, "rl_results.csv"))
    P = pd.read_csv(os.path.join(Z, "ensemble_picks.csv"))
    FI = pd.read_csv(os.path.join(Z, "lightgbm_feature_importance.csv"), index_col=0).iloc[:, 0]
    M = json.load(open(os.path.join(Z, "meta.json")))
    return L, Y, D, RL, RLt, P, FI, M


L, Y, D, RL, RLt, P, FI, M = load()
st.title("AstraQuant X 2026 — AI-Powered Algorithmic Trading Platform (PS16)")
st.caption("NSE gap-up short strategy (Model D) with ML / DL / RL model zoo. Walk-forward out-of-sample "
           f"{min(M['test_years'])}–{max(M['test_years'])}, 1x capital, transaction costs and stops included.")

cost_bps = st.sidebar.slider("Extra slippage per side (bps)", 0, 30, 0, 1,
                             help="Stress test: extra cost on top of the model's own costs (8 trades/day, 2 sides).")
models = [c for c in D.columns]
sel = st.sidebar.multiselect("Models on charts", models, default=[m for m in ["Ensemble", "ModelD_HGB", "LightGBM", "LSTM", "ModelD_v6_full"] if m in models])
Dc = D.copy()
gross_exposure = 1.0
Dc = Dc - 2 * cost_bps / 1e4 * gross_exposure * (Dc != 0)

tabs = st.tabs(["Leaderboard", "Equity & risk", "Paper-trading replay", "RL agent", "Latency", "Features", "Integrated model"])

IG = os.path.join(HERE, "results", "integrated")
if os.path.exists(os.path.join(IG, "summary.csv")):
    with tabs[6]:
        st.subheader("Integrated: LightGBM (50%) + MLP (25%) + LSTM (25%) score, DQN Kelly position sizing")
        st.dataframe(pd.read_csv(os.path.join(IG, "summary.csv")).round(2), hide_index=True, use_container_width=True)
        yi = pd.read_csv(os.path.join(IG, "yearly.csv"))
        st.dataframe(yi.pivot(index="model", columns="year", values="return_pct").round(1), use_container_width=True)
        di = pd.read_csv(os.path.join(IG, "daily.csv"), index_col=0, parse_dates=True)
        st.plotly_chart(px.line((1 + di[["integrated", "hybrid_1x", "lightgbm"]]).cumprod() * 10000, log_y=True,
                                title="Rs 10,000, log scale"), use_container_width=True)
        st.plotly_chart(px.line(di.exposure.rolling(10).mean(), title="RL exposure (10-day avg)"), use_container_width=True)
        st.dataframe(pd.read_csv(os.path.join(IG, "stress.csv")).round(2), hide_index=True, use_container_width=True)

with tabs[0]:
    st.subheader("Model leaderboard (out-of-sample)")
    cols = ["model", "family", "accuracy", "precision", "recall", "f1", "roc_auc", "pick_win_rate", "avg_pick_net_pct",
            "profit_factor", "cagr_pct", "sharpe", "max_dd_pct", "train_sec", "latency_us_median"]
    st.dataframe(L[[c for c in cols if c in L]].round(3), use_container_width=True, hide_index=True)
    st.subheader("Return by year (%)")
    st.dataframe(Y.pivot(index="model", columns="year", values="return_pct").round(1), use_container_width=True)

with tabs[1]:
    eq = (1 + Dc[sel]).cumprod() * 10000
    st.plotly_chart(px.line(eq, labels={"value": "Rs (start 10,000)", "index": ""}, log_y=True,
                            title="Equity curves (log scale)"), use_container_width=True)
    dd = 1 - eq / eq.cummax()
    st.plotly_chart(px.area(-100 * dd, title="Drawdown (%)"), use_container_width=True)
    rows = []
    for m in sel:
        r = Dc[m].to_numpy(); e = np.cumprod(1 + r); pk = np.maximum.accumulate(e)
        rows.append(dict(model=m, CAGR_pct=100 * (e[-1] ** (252 / len(r)) - 1), Sharpe=r.mean() / r.std() * np.sqrt(252),
                         MaxDD_pct=100 * ((pk - e) / pk).max(), Vol_pct=100 * r.std() * np.sqrt(252),
                         WinDays_pct=100 * (r[r != 0] > 0).mean()))
    st.dataframe(pd.DataFrame(rows).round(2), hide_index=True, use_container_width=True)

with tabs[2]:
    st.subheader("Paper-trading replay — Ensemble model picks")
    dates = sorted(P.date.unique())
    d = st.select_slider("Trading day", options=dates, value=dates[-1])
    day = P[P.date == d].sort_values("s", ascending=False)
    c1, c2, c3 = st.columns(3)
    c1.metric("Stocks shorted at 09:15", len(day))
    c2.metric("Day P&L (1x, % of capital)", f"{100 * day.r_v2.sum() / 8:.2f}%")
    c3.metric("Winning trades", f"{(day.r_v2 > 0).sum()}/{len(day)}")
    st.dataframe(day.assign(gap_pct=100 * day.gap, net_return_pct=100 * day.r_v2)[["sym", "s", "gap_pct", "net_return_pct"]]
                 .rename(columns={"s": "ensemble_score"}).round(3), hide_index=True, use_container_width=True)
    if st.button("Replay last 20 days"):
        ph = st.empty(); eqv = 10000.0
        for dd_ in dates[-20:]:
            pnl = P[P.date == dd_].r_v2.sum() / 8
            eqv *= 1 + pnl
            ph.metric(f"{dd_}", f"Rs {eqv:,.0f}", f"{100 * pnl:+.2f}%")
            time.sleep(0.25)

with tabs[3]:
    st.subheader("DQN exposure agent (trained 2023–24, tested 2025–26)")
    st.dataframe(RLt.round(3), hide_index=True, use_container_width=True)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=RL.index, y=RL.exposure.rolling(5).mean(), name="agent exposure (5d avg)"))
    fig.add_trace(go.Scatter(x=RL.index, y=RL.regime, name="Jump-model bad regime", opacity=0.4))
    st.plotly_chart(fig, use_container_width=True)

with tabs[4]:
    st.subheader("Inference latency (single stock, CPU)")
    lt = L.dropna(subset=["latency_us_median"])[["model", "latency_us_median", "latency_us_p99", "throughput_rows_s"]]
    st.plotly_chart(px.bar(lt, x="model", y="latency_us_median", log_y=True, title="Median latency (µs, log scale)"),
                    use_container_width=True)
    st.dataframe(lt.round(1), hide_index=True, use_container_width=True)
    st.caption(f"DQN agent decision latency: {M['rl_latency_us']:.0f} µs. Whole 200-stock universe is scored in "
               "milliseconds — well inside the 09:00–09:08 pre-open window.")

with tabs[5]:
    st.subheader("Top features (LightGBM gain)")
    st.plotly_chart(px.bar(FI.head(20)[::-1], orientation="h"), use_container_width=True)
