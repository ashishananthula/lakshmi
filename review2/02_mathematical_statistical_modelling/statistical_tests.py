"""Review 2 - mathematical & statistical modelling: stationarity, return-distribution and volatility tests.

Data (read-only): NSE NIFTY 500 daily OHLCV (data_cache/daily_ohlcv.parquet, built from the kotakn folder),
a random 20-stock sample of the 1-minute bars, the platform's daily returns and the AI model's per-trade labels.

Outputs -> outputs/: summary.json, per_stock.csv, test_table.csv, intraday_profile.csv and figures (*.png).
Run:  python review2/02_mathematical_statistical_modelling/statistical_tests.py   (~5.5 min: 450+ stocks x GARCH)
"""
import glob, json, random, sys, time, warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from statsmodels.tsa.stattools import adfuller, kpss
from arch import arch_model
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astraquant import config as C, data  # noqa: E402

warnings.filterwarnings("ignore")
sys.stdout.reconfigure(encoding="utf-8")
OUT = Path(__file__).resolve().parent / "outputs"
OUT.mkdir(parents=True, exist_ok=True)
MIN_DIR = C.KOTAK / "data/historical/fyers/nifty500_full/2021-10-29_to_2026-10-29/three_years/1"
PAL = dict(bg="#F7F0E6", ink="#23302D", teal="#24403B", sage="#4F7466", gold="#A8823F", red="#B0553F", grid="#DCCDB3")
plt.rcParams.update({"figure.facecolor": PAL["bg"], "axes.facecolor": PAL["bg"], "axes.edgecolor": PAL["grid"], "axes.labelcolor": PAL["ink"],
                     "xtick.color": PAL["ink"], "ytick.color": PAL["ink"], "axes.grid": True, "grid.color": PAL["grid"], "grid.linewidth": 0.6,
                     "font.size": 11, "axes.titleweight": "bold", "axes.titlecolor": PAL["teal"], "axes.spines.top": False, "axes.spines.right": False})
t0 = time.time()
S = {}


def adf_kpss(x):
    x = pd.Series(x).dropna()
    a = adfuller(x, autolag="AIC")
    k = kpss(x, regression="c", nlags="auto")
    return dict(adf_stat=a[0], adf_p=a[1], kpss_stat=k[0], kpss_p=k[1], stationary=bool(a[1] < 0.05 and k[1] > 0.05))


def dist(r):
    r = pd.Series(r).dropna()
    z = (r - r.mean()) / r.std()
    jb = stats.jarque_bera(r)
    df_t, loc, sc = stats.t.fit(r)
    return dict(n=len(r), mean_pct=100 * r.mean(), std_pct=100 * r.std(), skew=stats.skew(r), excess_kurtosis=stats.kurtosis(r),
                jb_stat=jb.statistic, jb_p=jb.pvalue, t_df=df_t, tail_3sigma_pct=100 * (z.abs() > 3).mean(),
                normal_3sigma_pct=100 * 2 * stats.norm.sf(3), var99_emp_pct=100 * r.quantile(0.01),
                var99_normal_pct=100 * (r.mean() + r.std() * stats.norm.ppf(0.01)))


def vol_tests(r, lags=10):
    r = pd.Series(r).dropna()
    lb_r = acorr_ljungbox(r, lags=[lags], return_df=True).iloc[0]
    lb_r2 = acorr_ljungbox(r ** 2, lags=[lags], return_df=True).iloc[0]
    lm = het_arch(r - r.mean(), nlags=lags)
    return dict(lb_ret_stat=lb_r.lb_stat, lb_ret_p=lb_r.lb_pvalue, lb_sq_stat=lb_r2.lb_stat, lb_sq_p=lb_r2.lb_pvalue,
                arch_lm_stat=lm[0], arch_lm_p=lm[1])


def garch(r):
    m = arch_model(100 * pd.Series(r).dropna(), mean="Constant", vol="GARCH", p=1, q=1, dist="t")
    f = m.fit(disp="off")
    p = f.params
    pers = p["alpha[1]"] + p["beta[1]"]
    return dict(omega=p["omega"], alpha=p["alpha[1]"], beta=p["beta[1]"], nu=p["nu"], persistence=pers,
                half_life_days=np.log(0.5) / np.log(pers) if 0 < pers < 1 else np.inf, loglik=f.loglikelihood), f


def hurst(r, min_n=8):
    r = np.asarray(pd.Series(r).dropna())
    ns = np.unique(np.logspace(np.log10(min_n), np.log10(len(r) // 4), 12).astype(int))
    rs = []
    for n in ns:
        k = len(r) // n
        seg = r[: k * n].reshape(k, n)
        y = np.cumsum(seg - seg.mean(1, keepdims=True), 1)
        R = y.max(1) - y.min(1); Sd = seg.std(1)
        rs.append(np.mean(R[Sd > 0] / Sd[Sd > 0]))
    return float(np.polyfit(np.log(ns), np.log(rs), 1)[0])


def variance_ratio(r, q=5):
    r = np.asarray(pd.Series(r).dropna()); n = len(r); mu = r.mean()
    v1 = np.sum((r - mu) ** 2) / (n - 1)
    rq = np.convolve(r, np.ones(q), "valid")
    vq = np.sum((rq - q * mu) ** 2) / (q * (n - q + 1) * (1 - q / n))
    vr = vq / v1
    phi = 2 * (2 * q - 1) * (q - 1) / (3 * q * n)            # homoskedastic asymptotic variance
    z = (vr - 1) / np.sqrt(phi)
    return dict(vr=vr, z=z, p=2 * stats.norm.sf(abs(z)))


# =========================================================== 1. market index (NIFTY 500 equal-weight)
P = data.load_daily()
close = P["close"]
# preprocessing: drop stray "sessions" where only a handful of stocks have a bar (e.g. weekend/holiday records)
cnt = close.notna().sum(axis=1)
stray = cnt < 0.5 * cnt.median()
S["preprocessing"] = dict(raw_days=int(len(close)), stray_days_removed=int(stray.sum()),
                          stray_dates=[str(d.date()) for d in close.index[stray]][:20], kept_days=int((~stray).sum()))
close = close[~stray]
lr = np.log(close).diff()
mkt_r = lr.mean(axis=1, skipna=True).iloc[1:]                    # equal-weight daily log return
mkt_lvl = mkt_r.cumsum()                                         # log index level
print(f"[data] {close.shape[1]} stocks, {len(close)} days ({close.index[0].date()} -> {close.index[-1].date()})")

S["index"] = dict(level=adf_kpss(mkt_lvl), returns=adf_kpss(mkt_r), dist=dist(mkt_r), vol=vol_tests(mkt_r),
                  hurst=hurst(mkt_r), variance_ratio_5d=variance_ratio(mkt_r, 5))
g, gfit = garch(mkt_r)
S["index"]["garch"] = g
print("[index] done", round(time.time() - t0, 1), "s")

# =========================================================== 2. every stock
rows = []
for sym in close.columns:
    px = close[sym].dropna()
    if len(px) < 500:
        continue
    r = np.log(px).diff().dropna()
    r = r[r.abs() < 0.5]                                          # drop split/bonus jumps (|log ret| > 50%) before testing
    row = dict(sym=sym, n=len(r))
    try:
        a_l, a_r = adf_kpss(np.log(px)), adf_kpss(r)
        row.update(level_adf_p=a_l["adf_p"], level_kpss_p=a_l["kpss_p"], level_stationary=a_l["stationary"],
                   ret_adf_p=a_r["adf_p"], ret_kpss_p=a_r["kpss_p"], ret_stationary=a_r["stationary"])
        d = dist(r); row.update(skew=d["skew"], excess_kurtosis=d["excess_kurtosis"], jb_p=d["jb_p"], t_df=d["t_df"],
                               tail_3sigma_pct=d["tail_3sigma_pct"], ann_vol_pct=d["std_pct"] * np.sqrt(252))
        v = vol_tests(r); row.update(lb_ret_p=v["lb_ret_p"], lb_sq_p=v["lb_sq_p"], arch_lm_p=v["arch_lm_p"])
        gg, _ = garch(r); row.update(garch_alpha=gg["alpha"], garch_beta=gg["beta"], garch_persistence=gg["persistence"])
        row["hurst"] = hurst(r)
    except Exception as e:                                        # keep going; record the failure
        row["error"] = str(e)[:80]
    rows.append(row)
ps = pd.DataFrame(rows).set_index("sym")
ps.to_csv(OUT / "per_stock.csv")
ok = ps.dropna(subset=["ret_adf_p"])
S["cross_section"] = dict(
    n_stocks=len(ok),
    pct_price_level_nonstationary=100 * (~ok.level_stationary.astype(bool)).mean(),
    pct_level_adf_fails_to_reject=100 * (ok.level_adf_p > 0.05).mean(),
    pct_returns_stationary=100 * ok.ret_stationary.astype(bool).mean(),
    pct_returns_adf_reject=100 * (ok.ret_adf_p < 0.05).mean(),
    pct_jb_reject_normality=100 * (ok.jb_p < 0.05).mean(),
    median_excess_kurtosis=ok.excess_kurtosis.median(), median_skew=ok["skew"].median(), median_t_df=ok.t_df.median(),
    pct_arch_effects=100 * (ok.arch_lm_p < 0.05).mean(), pct_lb_sq_reject=100 * (ok.lb_sq_p < 0.05).mean(),
    pct_lb_returns_reject=100 * (ok.lb_ret_p < 0.05).mean(),
    median_garch_persistence=ok.garch_persistence.median(), median_hurst=ok.hurst.median(),
    median_ann_vol_pct=ok.ann_vol_pct.median(), n_errors=int(ps.get("error", pd.Series(dtype=str)).notna().sum()))
print("[stocks] done", round(time.time() - t0, 1), "s")

# =========================================================== 3. volatility regimes (200-day MA of the index) and by year
lvl = np.exp(mkt_lvl)
bull = (lvl > lvl.rolling(200).mean()).shift(1)
rv20 = mkt_r.rolling(20).std() * np.sqrt(252)
reg = pd.DataFrame({"r": mkt_r, "bull": bull}).dropna()
reg["bull"] = reg["bull"].astype(bool)
S["regimes"] = {("above_200dma" if k else "below_200dma"): dict(days=int(len(v)), ann_vol_pct=100 * v.r.std() * np.sqrt(252),
                                                                 ann_ret_pct=100 * v.r.mean() * 252) for k, v in reg.groupby("bull")}
lev = stats.levene(reg.r[reg.bull], reg.r[~reg.bull])
S["regimes"]["levene_equal_variance_p"] = lev.pvalue
S["by_year"] = {str(y): dict(ann_vol_pct=100 * v.std() * np.sqrt(252), ann_ret_pct=100 * v.sum(), kurt=stats.kurtosis(v))
                for y, v in mkt_r.groupby(mkt_r.index.year)}

# =========================================================== 4. intraday 1-minute sample
random.seed(7)
files = random.sample(sorted(glob.glob(str(MIN_DIR / "*.csv.gz"))), 20)
mins, ac1, kurts, prof = [], [], [], []
for f in files:
    d = pd.read_csv(f, usecols=[1, 4, 5, 6])
    d.columns = ["ts", "low", "close", "volume"]
    d["day"] = d.ts.str[:10]; d["hm"] = d.ts.str[11:16]
    d["r"] = np.log(d.close).groupby(d.day).diff()               # within-session returns only
    d = d.dropna(subset=["r"])
    d = d[d.r.abs() < 0.2]
    mins.append(d[["hm", "r", "volume"]])
    ac1.append(d.r.autocorr(1)); kurts.append(stats.kurtosis(d.r))
M = pd.concat(mins)
ud = M.groupby("hm").agg(abs_ret_bps=("r", lambda x: 1e4 * x.abs().mean()), volume=("volume", "mean"))
ud = ud[(ud.index >= "09:16") & (ud.index <= "15:29")]
ud.to_csv(OUT / "intraday_profile.csv")
first30 = ud.abs_ret_bps.iloc[:30].mean(); mid = ud.abs_ret_bps.iloc[120:240].mean(); last30 = ud.abs_ret_bps.iloc[-30:].mean()
S["intraday_1min"] = dict(n_stocks=len(files), n_bars=int(len(M)), median_lag1_autocorr=float(np.median(ac1)),
                          median_excess_kurtosis=float(np.median(kurts)), open30_vs_midday_vol_ratio=first30 / mid,
                          close30_vs_midday_vol_ratio=last30 / mid, open30_abs_ret_bps=first30, midday_abs_ret_bps=mid)
print("[intraday] done", round(time.time() - t0, 1), "s")

# =========================================================== 5. strategy returns and model labels
dl = pd.read_parquet(C.OUT / "daily.parquet")
pr = dl["PLATFORM (combined)"].dropna()
S["platform_returns"] = dict(dist=dist(pr), vol=vol_tests(pr), stationarity=adf_kpss(pr))
sc = data.load_ai_scores()
lab = sc.r_v2.dropna()
S["labels"] = dict(n=int(len(lab)), positive_share_pct=100 * (lab > 0).mean(), dist=dist(lab),
                   by_year={str(y): int(n) for y, n in sc.groupby(sc.dt.dt.year).size().items()})

# =========================================================== 6. figures
z = (mkt_r - mkt_r.mean()) / mkt_r.std()
fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
qq = stats.probplot(z, dist="norm")
ax[0].scatter(qq[0][0], qq[0][1], s=6, color=PAL["sage"]); ax[0].plot(qq[0][0], qq[0][0], color=PAL["gold"], lw=1.5)
ax[0].set_title("Q-Q plot vs normal (NIFTY 500 EW daily)"); ax[0].set_xlabel("normal quantile"); ax[0].set_ylabel("observed z")
xs = np.linspace(-6, 6, 400)
ax[1].hist(z.clip(-6, 6), bins=80, density=True, color=PAL["sage"], alpha=0.75, label="observed")
ax[1].plot(xs, stats.norm.pdf(xs), color=PAL["gold"], lw=2, label="normal")
tdf, tloc, tsc = stats.t.fit(z)
ax[1].plot(xs, stats.t.pdf(xs, tdf, tloc, tsc), color=PAL["red"], lw=1.5, ls="--", label=f"Student-t fit (ν={tdf:.1f})")
ax[1].set_yscale("log"); ax[1].set_ylim(1e-4, 1); ax[1].set_title("Return distribution (log scale): fat tails"); ax[1].legend(frameon=False)
fig.tight_layout(); fig.savefig(OUT / "fig_distribution.png", dpi=170); plt.close(fig)

fig, ax = plt.subplots(2, 1, figsize=(12, 5.2), sharex=True)
ax[0].plot(mkt_r.index, 100 * mkt_r, color=PAL["sage"], lw=0.7); ax[0].set_title("Daily returns cluster in calm and turbulent spells"); ax[0].set_ylabel("%")
cv = pd.Series(gfit.conditional_volatility * np.sqrt(252), index=mkt_r.index)
ax[1].plot(rv20.index, 100 * rv20, color=PAL["gold"], lw=1.2, label="20-day realised vol")
ax[1].plot(cv.index, cv, color=PAL["teal"], lw=1.2, label="GARCH(1,1) conditional vol")
ax[1].set_ylabel("annualised %"); ax[1].legend(frameon=False, loc="upper right")
fig.tight_layout(); fig.savefig(OUT / "fig_volatility.png", dpi=170); plt.close(fig)

fig, ax = plt.subplots(figsize=(12, 3.8))
ax.plot(range(len(ud)), ud.abs_ret_bps, color=PAL["teal"], lw=1.6)
tk = [i for i, h in enumerate(ud.index) if h.endswith(":00") or h == "09:16"]
ax.set_xticks(tk); ax.set_xticklabels([ud.index[i] for i in tk])
ax.set_ylabel("mean |1-min return| (bps)"); ax.set_title("Intraday volatility is U-shaped: highest at the open")
fig.tight_layout(); fig.savefig(OUT / "fig_intraday.png", dpi=170); plt.close(fig)

fig, ax = plt.subplots(figsize=(6.5, 4))
lags = range(1, 21)
ax.bar([l - 0.2 for l in lags], [mkt_r.autocorr(l) for l in lags], 0.4, color=PAL["sage"], label="returns")
ax.bar([l + 0.2 for l in lags], [(mkt_r ** 2).autocorr(l) for l in lags], 0.4, color=PAL["gold"], label="squared returns")
ax.axhline(1.96 / np.sqrt(len(mkt_r)), color=PAL["red"], ls="--", lw=1); ax.axhline(-1.96 / np.sqrt(len(mkt_r)), color=PAL["red"], ls="--", lw=1)
ax.set_xlabel("lag (days)"); ax.set_title("Autocorrelation: returns vs squared returns"); ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(OUT / "fig_acf.png", dpi=170); plt.close(fig)

# =========================================================== 7. save
def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else round(float(o), 6)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


S["meta"] = dict(runtime_s=round(time.time() - t0, 1), start=str(close.index[0].date()), end=str(close.index[-1].date()),
                 note="Universe = current NIFTY 500 list (survivorship bias). Split/bonus jumps (|log return| > 50%) removed per stock.")
json.dump(clean(S), open(OUT / "summary.json", "w"), indent=2)

tbl = pd.DataFrame([
    ["Stationarity", "ADF + KPSS on log price (index)", f"ADF p={S['index']['level']['adf_p']:.2f}, KPSS p={S['index']['level']['kpss_p']:.3f}", "Non-stationary"],
    ["Stationarity", "ADF + KPSS on log returns (index)", f"ADF p={S['index']['returns']['adf_p']:.1e}, KPSS p={S['index']['returns']['kpss_p']:.2f}", "Stationary"],
    ["Stationarity", "Stocks with stationary returns", f"{S['cross_section']['pct_returns_stationary']:.1f}% of {S['cross_section']['n_stocks']}", "Model returns, not prices"],
    ["Distribution", "Jarque-Bera (index)", f"JB={S['index']['dist']['jb_stat']:.0f}, p={S['index']['dist']['jb_p']:.1e}", "Not normal"],
    ["Distribution", "Excess kurtosis / skew (index)", f"{S['index']['dist']['excess_kurtosis']:.2f} / {S['index']['dist']['skew']:.2f}", "Fat tails"],
    ["Distribution", "Stocks rejecting normality", f"{S['cross_section']['pct_jb_reject_normality']:.1f}%", "Use Student-t / ranks"],
    ["Volatility", "ARCH-LM (index, 10 lags)", f"p={S['index']['vol']['arch_lm_p']:.1e}", "Volatility clusters"],
    ["Volatility", "GARCH(1,1) persistence α+β (index)", f"{S['index']['garch']['persistence']:.3f} (half-life {S['index']['garch']['half_life_days']:.0f} d)", "Shocks persist"],
    ["Volatility", "Stocks with ARCH effects", f"{S['cross_section']['pct_arch_effects']:.1f}%", "Vol-targeting justified"],
    ["Predictability", "Ljung-Box on returns (index)", f"p={S['index']['vol']['lb_ret_p']:.3f}", "Weak linear memory"],
    ["Predictability", "Hurst exponent (index)", f"{S['index']['hurst']:.2f}", "≈0.5 random-walk-like"],
], columns=["Area", "Test", "Result", "Conclusion"])
tbl.to_csv(OUT / "test_table.csv", index=False)
print(tbl.to_string(index=False))
print(json.dumps(clean({k: S[k] for k in ["cross_section", "regimes", "intraday_1min"]}), indent=1))
print("total", round(time.time() - t0, 1), "s")
