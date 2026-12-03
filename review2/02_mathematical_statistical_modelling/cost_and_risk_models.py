"""Transaction-cost model, risk measures and position-sizing maths, evaluated on real numbers.

1. Indian equity cost model (same parameters as the platform's execution engine, astraquant/inst/core.py):
     brokerage = min(Rs 20, 0.03% x value)        (intraday; 0 for delivery)
     STT       = 0.025% of sell value (intraday)  | 0.1% of buy and sell value (delivery)
     exchange  = 0.00297% x value,  SEBI fee = Rs 10 per crore,  stamp = 0.003% buy (intraday) | 0.015% buy (delivery)
     GST       = 18% x (brokerage + exchange + SEBI)
   plus slippage ~ half the bid-ask spread and square-root market impact:  impact = k * sigma * sqrt(Q / ADV), k = 0.7
2. Risk measures on the platform's daily returns: VaR and CVaR at 95% / 99% four ways
   (historical, normal, Student-t fitted by moments, Cornish-Fisher) + a 10,000-path bootstrap Monte Carlo of one year.
3. Kelly sizing: f* = mu / sigma^2 for log-growth, and the growth rate g(f) = f*mu - f^2*sigma^2 / 2 at 0.25 .. 1x.

Outputs -> outputs/: cost_breakdown.csv, var_cvar.csv, monte_carlo.json, kelly.csv, fig_var.png
Run:  python review2/02_mathematical_statistical_modelling/cost_and_risk_models.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import C, PAL, out_dir, plt, save  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

OUT = out_dir(__file__)
CM = {"brokerage_pct": 0.03, "brokerage_cap_rs": 20.0, "stt_intraday_sell_pct": 0.025, "stt_delivery_pct": 0.1,
      "exchange_pct": 0.00297, "sebi_per_crore": 10.0, "stamp_intraday_buy_pct": 0.003, "stamp_delivery_buy_pct": 0.015, "gst_pct": 18.0}


def charges(side, value, product):
    brk = min(CM["brokerage_cap_rs"], value * CM["brokerage_pct"] / 100) if product == "intraday" else 0.0
    if product == "intraday":
        stt = value * CM["stt_intraday_sell_pct"] / 100 if side == "SELL" else 0.0
        stamp = value * CM["stamp_intraday_buy_pct"] / 100 if side == "BUY" else 0.0
    else:
        stt = value * CM["stt_delivery_pct"] / 100
        stamp = value * CM["stamp_delivery_buy_pct"] / 100 if side == "BUY" else 0.0
    exch, sebi = value * CM["exchange_pct"] / 100, value * CM["sebi_per_crore"] / 1e7
    gst = (brk + exch + sebi) * CM["gst_pct"] / 100
    return dict(brokerage=brk, stt=stt, exchange=exch, sebi=sebi, stamp=stamp, gst=gst, total=brk + stt + stamp + exch + sebi + gst)


rows = []
for product in ["intraday", "delivery"]:
    for value in [62_500, 250_000, 1_000_000]:
        b, s = charges("BUY", value, product), charges("SELL", value, product)
        rt = {k: b[k] + s[k] for k in b}
        rows.append(dict(product=product, trade_value_rs=value, **{k + "_rs": round(v, 2) for k, v in rt.items()},
                         round_trip_bps=round(1e4 * rt["total"] / value, 2)))
CB = pd.DataFrame(rows)
CB.to_csv(OUT / "cost_breakdown.csv", index=False)
print(CB[["product", "trade_value_rs", "brokerage_rs", "stt_rs", "gst_rs", "total_rs", "round_trip_bps"]].to_string(index=False))

# ------------------------------------------------------------------ risk measures on real platform returns
r = pd.read_parquet(C.OUT / "daily.parquet")["PLATFORM (combined)"].dropna()
mu, sd = r.mean(), r.std()
sk, ku = stats.skew(r), stats.kurtosis(r)
nu = 4 + 6 / ku if ku > 0 else 30.0            # method-of-moments Student-t (keeps variance finite: nu > 4)
loc, sc = mu, sd * np.sqrt((nu - 2) / nu)
out = []
for a in [0.95, 0.99]:
    q = 1 - a
    hist_var = np.quantile(r, q); hist_cvar = r[r <= hist_var].mean()
    z = stats.norm.ppf(q)
    norm_var = mu + sd * z; norm_cvar = mu - sd * stats.norm.pdf(z) / q
    t_var = stats.t.ppf(q, nu, loc, sc)
    ts = stats.t.rvs(nu, loc, sc, size=400_000, random_state=0); t_cvar = ts[ts <= t_var].mean()
    zcf = z + (z ** 2 - 1) * sk / 6 + (z ** 3 - 3 * z) * ku / 24 - (2 * z ** 3 - 5 * z) * sk ** 2 / 36
    out.append(dict(confidence=a, historical_var_pct=100 * hist_var, historical_cvar_pct=100 * hist_cvar, normal_var_pct=100 * norm_var,
                    normal_cvar_pct=100 * norm_cvar, student_t_var_pct=100 * t_var, student_t_cvar_pct=100 * t_cvar,
                    cornish_fisher_var_pct=100 * (mu + sd * zcf)))
VR = pd.DataFrame(out).round(3)
VR.to_csv(OUT / "var_cvar.csv", index=False)
print(VR.to_string(index=False))

rng = np.random.default_rng(0)
paths = rng.choice(r.to_numpy(), size=(10_000, 252), replace=True)
eq = np.cumprod(1 + paths, axis=1)
mdd = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(axis=1)
mc = dict(paths=10_000, horizon_days=252, method="bootstrap of daily platform returns (iid)",
          annual_return_pct={f"p{p}": round(float(100 * (np.percentile(eq[:, -1], p) - 1)), 1) for p in (5, 25, 50, 75, 95)},
          max_drawdown_pct={f"p{p}": round(float(100 * np.percentile(mdd, p)), 2) for p in (5, 50, 95)},
          prob_loss_year=round(float((eq[:, -1] < 1).mean()), 4),
          caveat="iid resampling ignores volatility clustering; past backtest returns do not guarantee future results")
mc['student_t_nu'] = round(float(nu), 2)
json.dump(mc, open(OUT / "monte_carlo.json", "w"), indent=2)
print(mc)

f_star = mu / sd ** 2
K = pd.DataFrame([dict(fraction=f, growth_per_year_pct=round(100 * 252 * (f * mu - f ** 2 * sd ** 2 / 2), 2)) for f in [0.25, 0.5, 0.75, 1.0]])
K.to_csv(OUT / "kelly.csv", index=False)
json.dump(dict(kelly_fraction_full=round(float(f_star), 2), note="f* far above 1 means the leverage cap (1x) binds; "
               "the DQN therefore chooses between 0.25 and 1.0 using regime and recent P&L"), open(OUT / "kelly.json", "w"), indent=2)

fig, ax = plt.subplots(figsize=(10, 3.8))
ax.hist(100 * r, bins=80, color=PAL["sage"], alpha=0.8)
for v, lab, col in [(VR.historical_var_pct[1], "99% VaR (historical)", PAL["red"]), (VR.normal_var_pct[1], "99% VaR (normal)", PAL["gold"]),
                    (VR.historical_cvar_pct[1], "99% CVaR", PAL["teal"])]:
    ax.axvline(v, color=col, lw=2, label=f"{lab}: {v:.2f}%")
ax.set_xlabel("daily return (%)"); ax.set_title("Platform daily returns: tail risk measures"); ax.legend(frameon=False)
save(fig, OUT / "fig_var.png")
