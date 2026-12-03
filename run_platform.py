"""Runs the full AstraQuant platform pipeline and writes everything the dashboard needs to outputs/.

  data -> features -> strategy engine (Momentum+MA200, AI gap-short LightGBM+DL+RL) -> risk -> backtest -> paper replay

Usage:  python run_platform.py [--alloc 0.5]
"""
import sys, json, time
import numpy as np
import pandas as pd
from astraquant import config as C, data, features as F
from astraquant.strategies import MomentumMA200, AIGapShort
from astraquant.backtest import metrics, yearly, monthly_table
from astraquant.paper import PaperBroker


def main():
    t0 = time.time()
    alloc = float(sys.argv[sys.argv.index("--alloc") + 1]) if "--alloc" in sys.argv else C.ALLOC_AI
    panel = data.load_daily()
    print(f"data: {panel['close'].shape[1]} stocks, {panel['close'].index[0].date()} -> {panel['close'].index[-1].date()}")

    mom = MomentumMA200()
    r_mom, turn = mom.run(panel)
    S = data.load_ai_scores()
    rl = data.load_rl_exposure()
    ai = AIGapShort()
    r_ai, P = ai.run(S, rl)
    ai1 = AIGapShort(use_rl=False); r_ai1, _ = ai1.run(S, rl)
    lgbm = AIGapShort(model="LightGBM", use_rl=False); r_lgb, _ = lgbm.run(S)

    days = r_ai.index[(r_ai.index >= "2023-01-02")]
    days = days[days.isin(panel["close"].index)]
    r_mom_d = r_mom.reindex(days).fillna(0); r_ai_d = r_ai.reindex(days).fillna(0)
    bh = F.returns(panel["close"]).mean(1).reindex(days).fillna(0)

    broker = PaperBroker(C.CAPITAL, alloc)
    W_held = mom.weights.shift(1).fillna(0.0).reindex(days)
    eq, blotter = broker.replay(days, r_ai_d, r_mom_d, P, W_held, panel["close"], panel["open"])
    r_tot = eq.total.pct_change().fillna(eq.total.iloc[0] / C.CAPITAL - 1)

    sleeves = {"PLATFORM (combined)": (r_tot, None),
               "AI intraday: LightGBM+DL+RL": (r_ai_d, P.net.to_numpy()),
               "AI intraday: LightGBM+DL (1x, no RL)": (r_ai1.reindex(days).fillna(0), None),
               "AI intraday: LightGBM only (1x)": (r_lgb.reindex(days).fillna(0), None),
               "Momentum + 200-day MA": (r_mom_d, None),
               "Benchmark: NIFTY 500 EW buy & hold": (bh, None)}
    summ = {k: metrics(r, t, C.CAPITAL) for k, (r, t) in sleeves.items()}
    yr = pd.DataFrame({k: yearly(r) for k, (r, _) in sleeves.items()})

    pd.DataFrame(summ).T.to_csv(C.OUT / "summary.csv")
    yr.to_csv(C.OUT / "yearly.csv")
    monthly_table(r_tot).to_csv(C.OUT / "monthly_platform.csv")
    pd.DataFrame({k: r for k, (r, _) in sleeves.items()}).assign(rl_exposure=ai.exposure.reindex(days),
                                                                 mom_regime=mom.regime_series.reindex(days)).to_parquet(C.OUT / "daily.parquet")
    eq.to_parquet(C.OUT / "equity.parquet")
    blotter.to_parquet(C.OUT / "blotter.parquet")
    P[["dt", "sym", "score", "gap", "LightGBM", "MLP", "LSTM", "r_v2", "net", "exposure", "weight"]].to_parquet(C.OUT / "ai_picks.parquet")
    Wl = W_held.stack(); Wl = Wl[Wl > 0].rename("w").reset_index(); Wl.columns = ["date", "sym", "w"]
    Wl.to_parquet(C.OUT / "mom_holdings.parquet")
    json.dump(dict(alloc_ai=alloc, capital=C.CAPITAL, start=str(days[0].date()), end=str(days[-1].date()),
                   runtime_sec=time.time() - t0, hybrid_weights=C.HYBRID_WEIGHTS),
              open(C.OUT / "meta.json", "w"), indent=1)
    pd.set_option("display.width", 250, "display.float_format", lambda x: f"{x:,.2f}")
    print(pd.DataFrame(summ).T[["ROI_%", "CAGR_%", "Sharpe", "Sortino", "MaxDD_%", "Volatility_%", "WinDays_%", "NetProfit_Rs"]].to_string())
    print(yr.round(1).to_string())
    print(f"blotter: {len(blotter):,} orders | final equity Rs {eq.total.iloc[-1]:,.0f} | {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
