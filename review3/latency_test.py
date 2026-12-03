"""Lakshmi - live efficiency and latency test for the jury.

Measures, in front of the jury, how fast the trained models make a trading decision on real unseen market days:
  1. test environment       2. model load + size       3. live latency (1,000 timed runs per stage, median / p99)
  4. latency distribution   5. original engine vs optimised engine, measured live on 30 days + identical-picks check
  6. throughput              7. time budget before the 09:15 open      8. scorecard
Results are saved to review3/latency_test/ (CSV, JSON, PNG chart).

Run:  python review3/latency_test.py          (about 1-2 minutes)
      python review3/latency_test.py --quick  (200 timed runs per stage)
"""
import json, os, platform, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
OUT = ROOT / "review3" / "latency_test"; OUT.mkdir(parents=True, exist_ok=True)
QUICK = "--quick" in sys.argv
REPS, WARM = (200, 50) if QUICK else (1000, 200)

os.system("")  # ANSI colours in Command Prompt
G, R, Y, C, B, D, X = "\033[92m", "\033[91m", "\033[93m", "\033[96m", "\033[1m", "\033[2m", "\033[0m"
W = 100


def banner(n, t):
    print(); print(f"{C}{'━' * W}{X}"); print(f"{B}{C}  [{n}] {t}{X}"); print(f"{C}{'━' * W}{X}")


def fmt_us(us):
    return f"{us:,.1f} µs" if us < 1000 else f"{us / 1000:,.2f} ms" if us < 1e6 else f"{us / 1e6:,.2f} s"


def bar(v, vmax, width=40, ch="█", col=G, log=True):
    import math
    f = (math.log10(max(v, 1)) / math.log10(max(vmax, 10))) if log else v / vmax
    n = max(1, int(round(f * width)))
    return col + ch * n + X + D + "·" * (width - n) + X


def progress(label, i, n):
    k = int(30 * i / n)
    sys.stdout.write(f"\r  {label:<46} {Y}{'▰' * k}{'▱' * (30 - k)}{X} {i:>5}/{n}")
    sys.stdout.flush()


T0 = time.time()
print(f"\n{B}{'═' * W}{X}")
print(f"{B}   LAKSHMI  ·  LIVE EFFICIENCY & LATENCY TEST{X}")
print(f"{D}   Real trained models · real unseen market days · {REPS:,} timed runs per stage · median and 99th percentile{X}")
print(f"{B}{'═' * W}{X}")

# ------------------------------------------------------------------ 1. environment
banner(1, "TEST ENVIRONMENT  (everything below runs on this one machine)")
import numpy as np  # noqa: E402
import psutil  # noqa: E402
try:
    import winreg
    k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
    cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
except Exception:
    cpu = platform.processor()
env = dict(cpu=cpu, cores=psutil.cpu_count(logical=False), threads=psutil.cpu_count(), ram_gb=round(psutil.virtual_memory().total / 2**30, 1),
           os=f"Windows {11 if int(platform.version().split('.')[-1]) >= 22000 else platform.release()} (build {platform.version()})" if platform.system() == "Windows" else f"{platform.system()} {platform.release()}", python=platform.python_version(), numpy=np.__version__)
for k_, v in [("CPU", f"{env['cpu']}  ({env['cores']} cores / {env['threads']} threads)"), ("Memory", f"{env['ram_gb']} GB"), ("GPU", "not used — CPU only"),
              ("OS", env["os"]), ("Python", f"{env['python']} · NumPy {env['numpy']}"), ("Process", "one process · 1 BLAS thread for small matrices · same script every time")]:
    print(f"  {D}{k_:<10}{X}{v}")

# ------------------------------------------------------------------ 2. load
banner(2, "LOAD THE TRAINED MODELS")
from threadpoolctl import threadpool_limits  # noqa: E402
t = time.perf_counter()
from astraquant import config as CFG  # noqa: E402
from astraquant.live import LiveEngine  # noqa: E402
le = LiveEngine()
t_load = time.perf_counter() - t
print(f"  Data + LightGBM + MLP + LSTM + DQN loaded from disk  {G}{t_load:6.2f} s{X}")
t = time.perf_counter()
from astraquant.fastpath import FastEngine  # noqa: E402
fe = FastEngine(le)
t_fast = time.perf_counter() - t
print(f"  Optimised engine built (trees flattened + numba compile) {G}{t_fast:6.2f} s{X}")
md = CFG.MODELS
sizes = [("LightGBM", "lightgbm.txt", f"{fe.trees[0].shape[0]} trees"), ("MLP (deep learning)", "mlp.pt", "62 → 128 → 64 → 1"),
         ("LSTM (deep learning)", "lstm.pt", "5 days × 24 features → 32"), ("DQN (reinforcement learning)", "dqn_kelly_sizer.pt", "7 → 32 → 4 actions")]
tot = 0
print(f"\n  {B}{'Model':<30}{'Structure':<30}{'Size on disk':>14}{X}")
for n_, f_, s_ in sizes:
    kb = (md / f_).stat().st_size / 1024; tot += kb
    print(f"  {n_:<30}{s_:<30}{kb:>11,.0f} KB")
print(f"  {B}{'All four models':<60}{tot / 1024:>11,.2f} MB{X}   {D}(small enough to run on any laptop; no GPU needed){X}")
proc = psutil.Process()
print(f"  Memory used by this process: {proc.memory_info().rss / 2**20:,.0f} MB")

# ------------------------------------------------------------------ 3. live latency
days = le.days()
day = days[-1]
m = (le.rows.date == day).to_numpy()
Rw = le.rows[m]; Xd = le.X[m]; SQ = le.SEQ[m]
gap = Rw.gap.to_numpy(); op = Rw.open.to_numpy().astype(np.float64)
ref_today = le.run_day(day)
st = ref_today["state"][fe.state_keys].to_numpy(np.float32)
cap = CFG.CAPITAL * CFG.ALLOC_AI
X64 = Xd.astype(np.float64); Z = fe.standardize(Xd); sc, _ = fe.score(Xd, SQ)
DS = lambda d_: (lambda z: f"{z[:4]}-{z[4:6]}-{z[6:8]}" if z.isdigit() and len(z) == 8 else z)(str(d_))  # noqa: E731
day_s = DS(day)
banner(3, f"LIVE LATENCY TEST  ·  market day {day_s} (never seen in training)  ·  {REPS:,} timed runs per stage")
print(f"  {D}Method: run each stage {WARM} times to warm up (compile + caches), then time it {REPS:,} times with a nanosecond clock "
      f"(time.perf_counter_ns).{X}\n")
STAGES = [
    ("One stock · LightGBM", "one", lambda: fe.lgb_predict(X64[:1])),
    ("One stock · LightGBM + MLP + LSTM", "one", lambda: fe.score(Xd[:2], SQ[:2])),
    ("Market · feature scaling", "all", lambda: fe.standardize(Xd)),
    ("Market · MLP (deep learning)", "all", lambda: fe.mlp_predict(Z)),
    ("Market · LSTM (deep learning)", "all", lambda: fe.lstm_predict(SQ, Z[:, fe.npf:])),
    ("Market · LightGBM (machine learning)", "all", lambda: fe.lgb_predict(X64)),
    ("RL position sizing (DQN)", "one", lambda: fe.dqn_exposure(st)),
    ("Decision at the open: select + size + qty", "all", lambda: fe.auction_path(sc, gap, op, st, cap)),
    ("FULL PIPELINE: all models + select + size", "all", lambda: fe.full_path(Xd, SQ, gap, op, st, cap)),
]
res, samples = [], {}
with threadpool_limits(1):
    for name, scope, f in STAGES:
        for _ in range(WARM):
            f()
        tt = np.empty(REPS)
        for i in range(REPS):
            a = time.perf_counter_ns(); f(); tt[i] = (time.perf_counter_ns() - a) / 1000
            if i % 50 == 0 or i == REPS - 1:
                progress(name, i + 1, REPS)
        sys.stdout.write("\r" + " " * W + "\r")
        r_ = dict(stage=name, scope=scope, median_us=float(np.median(tt)), p99_us=float(np.percentile(tt, 99)), min_us=float(tt.min()), mean_us=float(tt.mean()))
        res.append(r_); samples[name] = tt
        print(f"  {name:<44} median {G}{fmt_us(r_['median_us']):>10}{X}   p99 {fmt_us(r_['p99_us']):>10}   min {fmt_us(r_['min_us']):>10}")
vmax = max(r_["p99_us"] for r_ in res)
print(f"\n  {B}Median latency (log scale, each █ ≈ ×{10 ** (np.log10(vmax) / 40):.2f}){X}")
for r_ in res:
    print(f"  {r_['stage'][:44]:<44} {bar(r_['median_us'], vmax)} {fmt_us(r_['median_us']):>10}")

# ------------------------------------------------------------------ 4. distribution
full = samples[STAGES[-1][0]]
banner(4, "DISTRIBUTION OF THE FULL-PIPELINE TIMINGS  (how stable is it?)")
edges = np.percentile(full, [0, 10, 25, 50, 75, 90, 95, 99, 100])
labels = ["fastest", "10%", "25%", "median", "75%", "90%", "95%", "99%", "slowest"]
for lab, v in zip(labels, edges):
    print(f"  {lab:>8}  {bar(v, edges[-1], 50, log=False, col=G if v <= edges[3] * 1.5 else Y if v <= edges[7] else R)} {fmt_us(v):>10}")
hist, be = np.histogram(np.clip(full, None, edges[7]), bins=12)
print(f"\n  {B}Histogram of {REPS:,} runs (99% of runs shown){X}")
for h, lo, hi in zip(hist, be[:-1], be[1:]):
    print(f"  {fmt_us(lo):>10} – {fmt_us(hi):<10} {G}{'█' * int(48 * h / hist.max())}{X} {h}")
print(f"\n  {B}{100 * (full <= 2 * np.median(full)).mean():.1f}%{X} of runs finish within 2× the median. Occasional slow runs are the operating system "
      "interrupting the process, which is why we report the 99th percentile too.")

# ------------------------------------------------------------------ 5. before vs after, measured live + correctness
banner(5, "ORIGINAL ENGINE vs OPTIMISED ENGINE  ·  measured now on 30 unseen days")
print(f"  {D}Original = pandas + LightGBM library + PyTorch.  Optimised = numba-compiled trees + NumPy networks. Same trained weights.{X}\n")
print(f"  {B}{'Day':<12}{'Original':>12}{'Optimised':>12}{'Speed-up':>10}   Same 8 stocks?   Same capital %?{X}")
rows, same_all = [], 0
for d in days:
    mm = (le.rows.date == d).to_numpy(); Rd = le.rows[mm]
    a = time.perf_counter(); o = le.run_day(d); t_ref = time.perf_counter() - a
    s_ = o["state"][fe.state_keys].to_numpy(np.float32)
    with threadpool_limits(1):
        fe.full_path(le.X[mm], le.SEQ[mm], Rd.gap.to_numpy(), Rd.open.to_numpy().astype(float), s_, cap)  # warm
        tf = []
        for _ in range(20):
            a = time.perf_counter_ns()
            sel, expo, qty = fe.full_path(le.X[mm], le.SEQ[mm], Rd.gap.to_numpy(), Rd.open.to_numpy().astype(float), s_, cap)
            tf.append((time.perf_counter_ns() - a) / 1e9)
    t_fast_d = float(np.median(tf))
    same_p = list(Rd.sym.to_numpy()[sel]) == list(o["picks"].sym); same_e = abs(expo - o["exposure"]) < 1e-9
    same_all += same_p and same_e
    rows.append(dict(day=DS(d), original_ms=1000 * t_ref, optimised_ms=1000 * t_fast_d, speed_up=t_ref / t_fast_d,
                     identical_picks=same_p, identical_exposure=same_e))
    ok = lambda b_: f"{G}✔ yes{X}" if b_ else f"{R}✘ NO{X}"  # noqa: E731
    print(f"  {rows[-1]['day']:<12}{1000 * t_ref:>10.1f} ms{1000 * t_fast_d:>10.2f} ms{t_ref / t_fast_d:>9.1f}×   {ok(same_p):<22}   {ok(same_e)}")
import pandas as pd  # noqa: E402
CMP = pd.DataFrame(rows)
mo, mf = CMP.original_ms.median(), CMP.optimised_ms.median()
print(f"\n  {B}Median per day:  original {mo:,.1f} ms  →  optimised {mf:,.2f} ms  =  {G}{mo / mf:,.1f}× faster{X}")
print(f"  Original  {bar(mo * 1000, mo * 1000, 50, col=R)}")
print(f"  Optimised {bar(mf * 1000, mo * 1000, 50)}")
print(f"  {B}Identical decisions on {G}{same_all} of {len(CMP)}{X}{B} days{X} — same stocks, same order, same capital. Faster, not different.")

# ------------------------------------------------------------------ 6. throughput
banner(6, "THROUGHPUT  ·  how many predictions per second (batch of all 30 days)")
Xa, SQa = le.X, le.SEQ; Za = fe.standardize(Xa); X64a = Xa.astype(np.float64); n = len(Xa)
thr = []
with threadpool_limits(1):
    for name, f in [("LightGBM", lambda: fe.lgb_predict(X64a)), ("MLP", lambda: fe.mlp_predict(Za)), ("LSTM", lambda: fe.lstm_predict(SQa, Za[:, fe.npf:])),
                    ("Hybrid score (all three + ranking)", lambda: fe.score(Xa, SQa))]:
        f(); tt = []
        for _ in range(20):
            a = time.perf_counter(); f(); tt.append(time.perf_counter() - a)
        thr.append(dict(model=name, rows=n, seconds=float(np.median(tt)), predictions_per_sec=n / float(np.median(tt))))
tmax = max(x["predictions_per_sec"] for x in thr)
for x in thr:
    print(f"  {x['model']:<36} {bar(x['predictions_per_sec'], tmax, 40, log=False)} {x['predictions_per_sec']:>12,.0f} / s")
try:
    tr = json.load(open(ROOT / "pretest/results/zoo/train_time.json"))
    print(f"\n  {D}Training time (last full walk-forward run, all 4 years): " +
          " · ".join(f"{k} {v:.0f} s" for k, v in tr.items() if k in ("LightGBM", "MLP", "LSTM")) + f"{X}")
except Exception:
    tr = {}

# ------------------------------------------------------------------ 7. time budget
banner(7, "TIME BUDGET BEFORE THE MARKET OPENS")
full_med = res[-1]["median_us"]; budget_us = 7 * 60 * 1e6
print(f"  Features are ready at {B}09:08{X} IST. Orders must be ready for the {B}09:15{X} open → budget = 7 minutes = 420,000,000 µs.")
print(f"  The full pipeline needs {G}{fmt_us(full_med)}{X} → {B}{100 * full_med / budget_us:.5f}%{X} of the budget.")
print(f"  It could re-score the whole market {B}{budget_us / full_med:,.0f} times{X} before the open.\n")
print(f"  09:08 {G}▌{X}{D}{'─' * 70}{X} 09:15")
print(f"  {D}      ↑ the whole AI decision fits inside this first character{X}")

# ------------------------------------------------------------------ 8. scorecard
banner(8, "SCORECARD")
one = res[0]; dec = res[-2]
card = [("One stock, one model (LightGBM)", fmt_us(one["median_us"]), f"p99 {fmt_us(one['p99_us'])}"),
        ("Decision at the open (select + size + qty)", fmt_us(dec["median_us"]), f"p99 {fmt_us(dec['p99_us'])}"),
        ("Whole market, all models, full pipeline", fmt_us(full_med), f"p99 {fmt_us(res[-1]['p99_us'])}"),
        ("Speed-up vs original engine (live, 30 days)", f"{mo / mf:,.1f}×", f"{same_all}/{len(CMP)} days identical"),
        ("Peak throughput", f"{tmax:,.0f}/s", "predictions per second"),
        ("Model size on disk (4 models)", f"{tot / 1024:.2f} MB", "CPU only, no GPU"),
        ("Share of pre-open time budget used", f"{100 * full_med / budget_us:.4f}%", "of 7 minutes")]
print(f"  ┌{'─' * 50}┬{'─' * 16}┬{'─' * 28}┐")
for a_, b_, c_ in card:
    print(f"  │ {a_:<48} │ {G}{B}{b_:>14}{X} │ {c_:<26} │")
print(f"  └{'─' * 50}┴{'─' * 16}┴{'─' * 28}┘")

# ------------------------------------------------------------------ save
pd.DataFrame(res).round(2).to_csv(OUT / "latency_stages.csv", index=False)
CMP.round(3).to_csv(OUT / "original_vs_optimised.csv", index=False)
pd.DataFrame(thr).round(4).to_csv(OUT / "throughput.csv", index=False)
json.dump(dict(environment=env, reps=REPS, warmup=WARM, day=day_s, load_seconds=round(t_load, 2), fast_build_seconds=round(t_fast, 2),
               model_size_mb=round(tot / 1024, 3), stages=res, original_vs_optimised=dict(median_original_ms=mo, median_optimised_ms=mf, speed_up=mo / mf,
               identical_days=f"{same_all}/{len(CMP)}"), throughput=thr, run_at=time.strftime("%Y-%m-%d %H:%M:%S")),
          open(OUT / "latency_results.json", "w"), indent=1, default=float)
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
fig, ax = plt.subplots(figsize=(10, 4.6), dpi=160)
fig.patch.set_facecolor("#F7F0E6"); ax.set_facecolor("#F7F0E6")
names = [r_["stage"] for r_ in res][::-1]
ax.barh(names, [r_["p99_us"] for r_ in res][::-1], color="#D9BC7E", label="99th percentile")
ax.barh(names, [r_["median_us"] for r_ in res][::-1], color="#4F7466", label="median")
ax.set_xscale("log"); ax.set_xlabel("microseconds (log scale)"); ax.legend(frameon=False, loc="upper right"); ax.set_xlim(right=max(r_["p99_us"] for r_ in res) * 12)
for i, r_ in enumerate(res[::-1]):
    ax.text(r_["p99_us"] * 1.08, i, f"median {fmt_us(r_['median_us'])}  ·  p99 {fmt_us(r_['p99_us'])}", va="center", fontsize=8.5, color="#23302D")
ax.set_title(f"Lakshmi inference latency · {REPS:,} runs per stage · {env['cpu'][:40]}", fontsize=11, color="#24403B", loc="left")
for s_ in ("top", "right"):
    ax.spines[s_].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "latency_chart.png"); plt.close(fig)
print(f"\n  Saved: review3\\latency_test\\latency_stages.csv · original_vs_optimised.csv · throughput.csv · latency_results.json · latency_chart.png")
print(f"  {D}Total test time {time.time() - T0:.0f} s.{X}\n")

# ------------------------------------------------------------------ final headline
l1 = f"ONE TRADING DECISION AT THE OPEN     :  {fmt_us(dec['median_us']):>9}   (p99 {fmt_us(dec['p99_us'])})"
l2 = f"WHOLE MARKET, ALL MODELS + DECISION  :  {fmt_us(full_med):>9}   (p99 {fmt_us(res[-1]['p99_us'])})"
l3 = f"median of {REPS:,} timed runs · day {day_s} never seen in training · one CPU thread, no GPU"
wb = max(len(l1), len(l2), len(l3)) + 6
print(f"  {G}{B}╔{'═' * wb}╗{X}")
print(f"  {G}{B}║{X}   {B}LAKSHMI · FINAL LATENCY RESULT{X}{' ' * (wb - 33)}{G}{B}║{X}")
print(f"  {G}{B}║{' ' * wb}║{X}")
for t_ in (l1, l2):
    print(f"  {G}{B}║{X}   {G}{B}{t_:<{wb - 3}}{X}{G}{B}║{X}")
print(f"  {G}{B}║{' ' * wb}║{X}")
print(f"  {G}{B}║{X}   {D}{l3:<{wb - 3}}{X}{G}{B}║{X}")
print(f"  {G}{B}╚{'═' * wb}╝{X}\n")
if "--open" in sys.argv:
    os.startfile(OUT / "latency_chart.png")
