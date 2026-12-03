"""AstraQuant X 2026 - AI-Powered Algorithmic Trading Platform (PS16).
Run:  streamlit run platform_app.py      (after: python run_platform.py)
"""
import json, time
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from astraquant import config as C, data, features as F
from astraquant.strategies import MomentumMA200, AIGapShort
from astraquant.backtest import metrics, yearly, monthly_table
from astraquant.paper import holdings

st.set_page_config(page_title="AstraQuant Platform", layout="wide", page_icon="📈")
O = C.OUT


@st.cache_data
def outputs():
    return dict(summary=pd.read_csv(O / "summary.csv", index_col=0), yearly=pd.read_csv(O / "yearly.csv", index_col=0),
                daily=pd.read_parquet(O / "daily.parquet"), equity=pd.read_parquet(O / "equity.parquet"),
                blotter=pd.read_parquet(O / "blotter.parquet"), picks=pd.read_parquet(O / "ai_picks.parquet"),
                hold=pd.read_parquet(O / "mom_holdings.parquet"), meta=json.load(open(O / "meta.json")))


@st.cache_resource
def panel():
    return data.load_daily()


@st.cache_resource
def scores():
    return data.load_ai_scores(), data.load_rl_exposure()


@st.cache_resource
def live_engine():
    from astraquant.live import LiveEngine
    return LiveEngine()


@st.cache_resource
def fast_engine():
    from astraquant.fastpath import FastEngine
    return FastEngine(live_engine())


def warm_us(f, reps=300):
    for _ in range(30):
        f()
    t = np.empty(reps)
    for i in range(reps):
        a = time.perf_counter_ns(); f(); t[i] = (time.perf_counter_ns() - a) / 1000
    return float(np.median(t)), float(np.percentile(t, 99))


D = outputs()
page = st.sidebar.radio("Platform", ["Overview", "Live AI signals", "Paper trading", "Backtest lab",
                                     "Model zoo (ML / DL / RL)", "Risk monitor", "Research log"])
st.sidebar.caption(f"Capital Rs {C.CAPITAL:,.0f} · AI sleeve {int(100 * D['meta']['alloc_ai'])}% · "
                   f"Momentum sleeve {int(100 * (1 - D['meta']['alloc_ai']))}% · no leverage")

# ------------------------------------------------------------------ Overview
if page == "Overview":
    st.title("AstraQuant — AI-Powered Algorithmic Trading Platform for NSE")
    st.caption(f"Walk-forward out-of-sample {D['meta']['start']} → {D['meta']['end']} · costs, stops, slippage model included")
    s = D["summary"].loc["PLATFORM (combined)"]
    c = st.columns(5)
    c[0].metric("CAGR", f"{s['CAGR_%']:.1f}%"); c[1].metric("Sharpe", f"{s['Sharpe']:.2f}")
    c[2].metric("Max drawdown", f"{s['MaxDD_%']:.1f}%"); c[3].metric("Win days", f"{s['WinDays_%']:.1f}%")
    c[4].metric("Rs 10 lakh became", f"Rs {D['equity'].total.iloc[-1] / 1e5:,.1f} L")
    st.markdown("""
**Architecture**  `NSE data (1-min / daily)` → `Features` → `Strategy engine` → `Risk & portfolio` → `Backtester` → `Paper trading + dashboard`

| Layer | What runs |
|---|---|
| Strategy engine | **AI intraday sleeve:** LightGBM 50% + MLP 25% + LSTM 25% score → short top-8 gap-ups at 09:15 · **Momentum sleeve:** vol-adjusted 6/12-month momentum, top 20, monthly |
| Regime | Statistical Jump Model / HMM / 200-day MA (calm vs volatile) |
| Risk | DQN (RL) exposure 0.25–1x · 2σ→1σ stops · regime de-risking · costs · no leverage |
""")
    eq = D["equity"]
    bh = (1 + D["daily"]["Benchmark: NIFTY 500 EW buy & hold"]).cumprod() * C.CAPITAL
    fig = go.Figure()
    for col, name in [("total", "Platform"), ("ai_equity", "AI sleeve"), ("mom_equity", "Momentum sleeve")]:
        fig.add_trace(go.Scatter(x=eq.index, y=eq[col], name=name))
    fig.add_trace(go.Scatter(x=bh.index, y=bh, name="NIFTY 500 buy & hold", line=dict(dash="dot")))
    fig.update_layout(yaxis_type="log", title="Equity (Rs, log scale)", height=420)
    st.plotly_chart(fig, use_container_width=True)
    st.subheader("Strategy leaderboard")
    st.dataframe(D["summary"][["ROI_%", "CAGR_%", "Sharpe", "Sortino", "MaxDD_%", "Volatility_%", "WinDays_%", "Calmar"]].round(2),
                 use_container_width=True)
    st.subheader("Return by year (%)")
    st.dataframe(D["yearly"].T.round(1), use_container_width=True)

# ------------------------------------------------------------------ Live signals
elif page == "Live AI signals":
    st.title("Live AI signals — saved models, run now")
    st.caption("Models trained on data up to 31 Dec 2025; every 2026 day below is unseen. "
               "Pipeline: LightGBM → MLP → LSTM → hybrid rank → gap-up filter → top 8 SELL → DQN exposure.")
    eng = live_engine()
    days = eng.days()
    day = st.selectbox("Trading day (pre-open 09:00 IST)", days[::-1], format_func=lambda d: f"{str(d)[:4]}-{str(d)[4:6]}-{str(d)[6:]}")
    if st.button("▶ Run models", type="primary") or True:
        o = eng.run_day(day)
        c = st.columns(4)
        c[0].metric("Universe scored", o["n_universe"])
        c[1].metric("RL exposure", f"{o['exposure']:.2f}x")
        c[2].metric("Total inference", f"{sum(o['timings_ms'].values()):.1f} ms")
        c[3].metric("Realized day P&L (AI sleeve)", f"{100 * o['realized']:+.2f}%")
        p = o["picks"].assign(gap_pct=lambda x: 100 * x.gap, realized_net_pct=lambda x: 100 * x.r_v2)
        st.dataframe(p[["sym", "side", "score", "LightGBM", "MLP", "LSTM", "gap_pct", "open", "qty", "capital_Rs", "realized_net_pct"]]
                     .round(4), hide_index=True, use_container_width=True)
        st.caption("RL state: " + ", ".join(f"{k}={v:.4f}" for k, v in o["state"].items()))

        st.subheader("⚡ Low-latency engine (microseconds)")
        fe = fast_engine()
        m = (eng.rows.date == day).to_numpy(); R = eng.rows[m]; X = eng.X[m]; SQ = eng.SEQ[m]
        gap = R.gap.to_numpy(); op = R.open.to_numpy().astype(float)
        stv = o["state"][fe.state_keys].to_numpy(np.float32); cap = C.CAPITAL * C.ALLOC_AI
        sc, _ = fe.score(X, SQ)
        sel, expo, qty = fe.auction_path(sc, gap, op, stv, cap)
        same = list(R.sym.to_numpy()[sel]) == list(o["picks"].sym) and expo == o["exposure"]
        X64 = X.astype(np.float64)
        rows = {
            "AUCTION critical path: gap filter → top 8 → DQN sizing → order qty": warm_us(lambda: fe.auction_path(sc, gap, op, stv, cap)),
            "Single stock: LightGBM (numba)": warm_us(lambda: fe.lgb_predict(X64[:1])),
            "Single stock: LightGBM + MLP + LSTM": warm_us(lambda: (fe.lgb_predict(X64[:1]), fe.mlp_predict(fe.standardize(X[:1])),
                                                                    fe.lstm_predict(SQ[:1], fe.standardize(X[:1])[:, fe.npf:]))),
            f"Whole universe ({len(R)} stocks): all models + selection + sizing": warm_us(lambda: fe.full_path(X, SQ, gap, op, stv, cap), reps=100),
        }
        L = pd.DataFrame(rows, index=["median_µs", "p99_µs"]).T
        old_us = 1000 * sum(o["timings_ms"].values())
        k = st.columns(3)
        k[0].metric("Auction decision latency", f"{L.iloc[0, 0]:.1f} µs")
        k[1].metric("Full universe (fast engine)", f"{L.iloc[3, 0] / 1000:.2f} ms", f"{old_us / L.iloc[3, 0]:.0f}x faster than {old_us / 1000:.0f} ms")
        k[2].metric("Same signals as original models", "✅ identical" if same else "⚠ differs")
        st.dataframe(L.round(1), use_container_width=True)
        st.caption("Heavy model scoring uses pre-open features (known by 08:30) and can run before the auction; "
                   "only the 09:08 critical path depends on the live indicative price. Warm-loop timings on this laptop CPU.")
        ref = C.OUT / "latency_fastpath.csv"
        if ref.exists():
            st.dataframe(pd.read_csv(ref), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ Paper trading
elif page == "Paper trading":
    st.title("Paper trading — day-by-day replay")
    eq, bl, pk, hd = D["equity"], D["blotter"], D["picks"], D["hold"]
    days = list(eq.index)
    if "pi" not in st.session_state:
        st.session_state.pi = len(days) - 1
    c1, c2, c3 = st.columns([6, 1, 1])
    st.session_state.pi = c1.slider("Day", 0, len(days) - 1, st.session_state.pi, format="%d")
    if c2.button("◀ Prev"):
        st.session_state.pi = max(0, st.session_state.pi - 1)
    if c3.button("Next ▶"):
        st.session_state.pi = min(len(days) - 1, st.session_state.pi + 1)
    d = days[st.session_state.pi]
    prev = eq.total.iloc[st.session_state.pi - 1] if st.session_state.pi > 0 else C.CAPITAL
    c = st.columns(4)
    c[0].metric("Date", str(d.date()))
    c[1].metric("Portfolio value", f"Rs {eq.total.loc[d]:,.0f}", f"{100 * (eq.total.loc[d] / prev - 1):+.2f}%")
    c[2].metric("AI sleeve", f"Rs {eq.ai_equity.loc[d]:,.0f}")
    c[3].metric("Momentum sleeve", f"Rs {eq.mom_equity.loc[d]:,.0f}")
    st.plotly_chart(px.line(eq.loc[:d, ["total", "ai_equity", "mom_equity"]], log_y=True, height=300), use_container_width=True)
    a, b = st.columns(2)
    with a:
        st.subheader("AI intraday shorts today")
        t = pk[pk.dt == d].assign(net_pct=lambda x: 100 * x.net)[["sym", "score", "gap", "exposure", "net_pct"]]
        st.dataframe(t.round(4), hide_index=True, use_container_width=True)
    with b:
        st.subheader("Momentum holdings")
        h = hd[hd.date == d]
        if len(h):
            st.dataframe(holdings(h.pivot(index="date", columns="sym", values="w").fillna(0), panel()["close"],
                                  eq.mom_equity.loc[d], d).round(2), hide_index=True, use_container_width=True)
        else:
            st.info("In cash")
    st.subheader("Order blotter (this day)")
    st.dataframe(bl[bl.date == d], hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ Backtest lab
elif page == "Backtest lab":
    st.title("Backtest lab — change the strategy and re-run")
    c = st.columns(3)
    alloc = c[0].slider("Capital to AI sleeve", 0.0, 1.0, D["meta"]["alloc_ai"], 0.1)
    model = c[1].selectbox("AI scoring model", ["Hybrid", "LightGBM", "MLP", "LSTM", "XGBoost", "RandomForest", "LogReg", "Ensemble", "ModelD_HGB"])
    use_rl = c[2].toggle("RL position sizing (DQN)", True)
    c = st.columns(3)
    slip = c[0].slider("Extra slippage per side, bps (AI sleeve)", 0, 30, 0)
    topn = c[1].slider("Momentum: stocks held", 10, 40, 20, 5)
    reg = c[2].selectbox("Momentum regime filter", ["ma200", "jump", "hmm", "none"])
    if st.button("Run backtest", type="primary"):
        with st.spinner("running..."):
            pnl = panel(); S, rl = scores()
            r_ai, P = AIGapShort(model=model, use_rl=use_rl, extra_slip_bps=slip).run(S, rl)
            r_m, _ = MomentumMA200(top_n=topn, regime=reg).run(pnl)
            days = r_ai.index[r_ai.index.isin(pnl["close"].index)]
            ea = (1 + r_ai.reindex(days).fillna(0)).cumprod() * alloc
            em = (1 + r_m.reindex(days).fillna(0)).cumprod() * (1 - alloc)
            tot = ea + em
            r = tot.pct_change().fillna(tot.iloc[0] - 1)
        m = metrics(r, None, C.CAPITAL)
        k = st.columns(5)
        k[0].metric("CAGR", f"{m['CAGR_%']:.1f}%"); k[1].metric("Sharpe", f"{m['Sharpe']:.2f}")
        k[2].metric("Max DD", f"{m['MaxDD_%']:.1f}%"); k[3].metric("Sortino", f"{m['Sortino']:.2f}")
        k[4].metric("Net profit", f"Rs {m['NetProfit_Rs'] / 1e5:,.1f} L")
        st.plotly_chart(px.line(pd.DataFrame({"Platform": tot, "AI sleeve": ea / max(alloc, 1e-9), "Momentum": em / max(1 - alloc, 1e-9)}) * C.CAPITAL,
                                log_y=True, title="Equity"), use_container_width=True)
        st.dataframe(monthly_table(r).round(1), use_container_width=True)
        st.dataframe(pd.DataFrame({"AI trades": [len(P)], "AI win rate %": [100 * (P.net > 0).mean()],
                                   "AI profit factor": [P.net[P.net > 0].sum() / -P.net[P.net < 0].sum()]}).round(2), hide_index=True)

# ------------------------------------------------------------------ Model zoo
elif page == "Model zoo (ML / DL / RL)":
    st.title("Model zoo — same features, same trades, walk-forward 2023–2026")
    L = pd.read_csv(C.ZOO / "leaderboard.csv")
    cols = ["model", "family", "accuracy", "precision", "recall", "f1", "roc_auc", "pick_win_rate", "cagr_pct", "sharpe",
            "max_dd_pct", "train_sec", "latency_us_median", "throughput_rows_s"]
    st.dataframe(L[[c for c in cols if c in L]].round(3), hide_index=True, use_container_width=True)
    st.subheader("Integrated model (LightGBM + DL + RL) — ablation")
    st.dataframe(pd.read_csv(C.INTEG / "summary.csv").round(2), hide_index=True, use_container_width=True)
    st.subheader("RL agent (DQN) exposure vs Jump-Model regime")
    di = pd.read_csv(C.INTEG / "daily.csv", index_col=0, parse_dates=True)
    st.plotly_chart(px.line(di[["exposure"]].rolling(10).mean().assign(bad_regime=di.regime), height=300), use_container_width=True)
    fi = pd.read_csv(C.ZOO / "lightgbm_feature_importance.csv", index_col=0).iloc[:20, 0]
    st.plotly_chart(px.bar(fi[::-1], orientation="h", title="LightGBM top-20 features (gain)", height=500), use_container_width=True)

# ------------------------------------------------------------------ Risk
elif page == "Risk monitor":
    st.title("Risk monitor")
    dl = D["daily"]
    r = dl["PLATFORM (combined)"]
    eq = (1 + r).cumprod()
    dd = 100 * (eq / eq.cummax() - 1)
    st.plotly_chart(px.area(dd, title="Platform drawdown (%)", height=280), use_container_width=True)
    rv = r.rolling(20).std() * np.sqrt(252) * 100
    st.plotly_chart(px.line(rv, title="20-day realized volatility (%)", height=280), use_container_width=True)
    c1, c2 = st.columns(2)
    c1.plotly_chart(px.line(dl.rl_exposure.rolling(10).mean(), title="AI sleeve exposure chosen by RL (10d avg)", height=280), use_container_width=True)
    c2.plotly_chart(px.line(dl.mom_regime, title="Momentum sleeve: bad regime (1 = 50% cash)", height=280), use_container_width=True)
    st.subheader("Slippage stress test (AI sleeve)")
    st.dataframe(pd.read_csv(C.INTEG / "stress.csv").round(2), hide_index=True, use_container_width=True)
    st.subheader("Worst 10 days")
    st.dataframe((100 * dl[["PLATFORM (combined)", "AI intraday: LightGBM+DL+RL", "Momentum + 200-day MA"]]).nsmallest(10, "PLATFORM (combined)").round(2),
                 use_container_width=True)
    st.caption("Daily-loss flag (−5% of capital) breaches: " + str(int((r < -0.05).sum())))

# ------------------------------------------------------------------ Research log
else:
    st.title("Research log — what we tested and why we chose this")
    st.markdown("""
| Approach (paper) | Out-of-sample result after costs | Decision |
|---|---|---|
| Intraday LightGBM + meta-labelling + regime, 5-min (López de Prado 2018) | −20%, Sharpe −5.5 (edge 0.6 bps vs 6 bps cost) | Rejected — costs dominate |
| Daily long-short ML ranker, NIFTY 50 | −26% | Rejected |
| FinBERT news sentiment (Araci 2019) | −16%; news already priced at the open (+39 bps gap) | Kept as research finding |
| FinBERT + RSI + MA (Yaqin et al. 2026) replication | −9.8% vs paper's +123% | Rejected — exit rule hides losses |
| Momentum + 200-day MA (Jegadeesh & Titman 1993) | CAGR ~27%, Sharpe 1.2 | **Kept: momentum sleeve** |
| ML stock ranker on 11 factors (Gu, Kelly & Xiu 2020) | 7.9%/yr, IC −0.02 | Rejected |
| Gap-up short + LightGBM / MLP / LSTM / DQN (this platform) | CAGR 137%, Sharpe 4.8, MaxDD 6.6% | **Kept: AI sleeve** |

**Caveats we state openly:** survivorship bias (today's NIFTY 500 list); intraday replay assumes fills at the opening auction price;
results are very sensitive to slippage (+20 bps/side removes the edge); live trading only since 9 Nov 2026.
""")
