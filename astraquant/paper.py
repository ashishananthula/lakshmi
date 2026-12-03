"""Paper-trading broker: replays the market day by day, sizes orders in whole shares, keeps a blotter."""
import numpy as np
import pandas as pd


class PaperBroker:
    def __init__(self, capital: float, alloc_ai: float):
        self.cap_ai = capital * alloc_ai
        self.cap_mom = capital * (1 - alloc_ai)

    def replay(self, days, r_ai: pd.Series, r_mom: pd.Series, ai_picks: pd.DataFrame,
               mom_w_held: pd.DataFrame, close: pd.DataFrame, open_: pd.DataFrame):
        eq_ai, eq_mom = self.cap_ai, self.cap_mom
        rows, blotter = [], []
        prev_w = pd.Series(0.0, index=mom_w_held.columns)
        picks_by_day = {d: g for d, g in ai_picks.groupby("dt")}
        for d in days:
            # --- momentum sleeve: rebalance orders at today's close (weights held from tomorrow)
            w = mom_w_held.loc[d] if d in mom_w_held.index else prev_w
            chg = (w - prev_w)
            chg = chg[chg.abs() > 1e-9]
            px = close.loc[d] if d in close.index else None
            if px is not None and len(chg):
                for s, dw in chg.items():
                    p = px.get(s, np.nan)
                    if np.isfinite(p) and p > 0:
                        q = int(abs(dw) * eq_mom // p)
                        if q:
                            blotter.append(dict(date=d, sleeve="Momentum", sym=s, side="BUY" if dw > 0 else "SELL",
                                                qty=q, price=round(p, 2), value=round(q * p, 0), pnl=np.nan))
            prev_w = w
            # --- AI sleeve: short at the 09:15 open, buy back 14:48:30 (net return incl. costs and stop)
            g = picks_by_day.get(d)
            if g is not None:
                for r in g.itertuples():
                    p = open_.at[d, r.sym] if (d in open_.index and r.sym in open_.columns) else np.nan
                    if not np.isfinite(p) or p <= 0:
                        continue
                    q = int(r.weight * eq_ai // p)
                    if q:
                        exit_px = p * (1 - r.net)
                        blotter.append(dict(date=d, sleeve="AI intraday", sym=r.sym, side="SELL (short)", qty=q,
                                            price=round(p, 2), value=round(q * p, 0), pnl=round(q * (p - exit_px), 0),
                                            exit_price=round(exit_px, 2)))
            eq_ai *= 1 + r_ai.get(d, 0.0)
            eq_mom *= 1 + r_mom.get(d, 0.0)
            rows.append(dict(date=d, ai_equity=eq_ai, mom_equity=eq_mom, total=eq_ai + eq_mom))
        return pd.DataFrame(rows).set_index("date"), pd.DataFrame(blotter)


def holdings(mom_w_held: pd.DataFrame, close: pd.DataFrame, equity_mom: float, date) -> pd.DataFrame:
    w = mom_w_held.loc[date]
    w = w[w > 0]
    px = close.loc[date, w.index]
    q = (w * equity_mom // px).astype(int)
    return pd.DataFrame({"sym": w.index, "weight_%": 100 * w.values, "qty": q.values, "price": px.values,
                         "value_Rs": (q * px).values}).sort_values("value_Rs", ascending=False)
