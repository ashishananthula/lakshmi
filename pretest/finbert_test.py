"""
FinBERT news-sentiment trading test (Araci 2019, ProsusAI/finbert).

Data (read-only, kotakn): Google News headlines Nov 2025 - Oct 2026 (477 NIFTY 500 stocks)
and NIFTY 500 daily OHLC. Point-in-time rule: a date-only headline dated d can be used
from the next trading day after d; a timed headline published before 09:15 IST on d can
be used on d, otherwise from the next trading day.

Trade: on day D, open -> close (intraday, MIS), long positive / short negative news.
Also a 5-day swing variant (delivery costs). Benchmarks: lexicon sentiment, buy & hold.
"""
import os, sys, json, time, warnings
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import metrics  # noqa: E402

warnings.filterwarnings("ignore")
NEWS = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\news\gnews_headlines.parquet"
D1 = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers\nifty500_full\2021-10-29_to_2026-10-29\three_years\1D"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "finbert")
COST_INTRA = 0.0003   # per side, intraday
COST_DELIV = 0.0012   # per side, delivery (STT 0.1% + charges + slippage)
TAU = 0.5
MAX_W = 0.10


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def score_titles(titles):
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    tok = AutoTokenizer.from_pretrained("ProsusAI/finbert")
    mdl = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert").eval()
    lab = {v.lower(): k for k, v in mdl.config.id2label.items()}
    torch.set_num_threads(os.cpu_count() or 4)
    out = np.zeros((len(titles), 3), dtype=np.float32)
    t0 = time.time()
    with torch.no_grad():
        for i in range(0, len(titles), 64):
            enc = tok(titles[i:i + 64], padding=True, truncation=True, max_length=64, return_tensors="pt")
            out[i:i + 64] = torch.softmax(mdl(**enc).logits, -1).numpy()
            if i % 6400 == 0:
                log(f"  scored {i:,}/{len(titles):,}")
    batch_sec = time.time() - t0
    # single-headline latency
    lat = []
    with torch.no_grad():
        for t in titles[:200]:
            a = time.perf_counter()
            mdl(**tok([t], truncation=True, max_length=64, return_tensors="pt"))
            lat.append((time.perf_counter() - a) * 1000)
    df = pd.DataFrame({"title": titles, "p_pos": out[:, lab["positive"]],
                       "p_neg": out[:, lab["negative"]], "p_neu": out[:, lab["neutral"]]})
    perf = dict(headlines=len(titles), batch_throughput_per_sec=len(titles) / batch_sec,
                single_latency_ms_median=float(np.median(lat)), single_latency_ms_p99=float(np.percentile(lat, 99)))
    return df, perf


def load_daily(sym):
    f = os.path.join(D1, f"{sym}_1D_2021-10-29_to_2026-10-29.csv.gz")
    if not os.path.exists(f):
        return None
    d = pd.read_csv(f, usecols=[1, 2, 5])
    d.columns = ["ts", "open", "close"]
    d["date"] = pd.to_datetime(d["ts"].str.slice(0, 10))
    return d.drop_duplicates("date").set_index("date")[["open", "close"]]


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    g = pd.read_parquet(NEWS)
    g = g[g["title"].notna() & (g["title"].str.len() > 10)]
    log(f"headlines: {len(g):,}, symbols: {g.sym.nunique()}")

    cache = os.path.join(OUT, "finbert_scores.parquet")
    uniq = g["title"].drop_duplicates().tolist()
    if os.path.exists(cache):
        sc = pd.read_parquet(cache); perf = json.load(open(os.path.join(OUT, "finbert_perf.json")))
    else:
        log(f"scoring {len(uniq):,} unique headlines with FinBERT ...")
        sc, perf = score_titles(uniq)
        sc.to_parquet(cache); json.dump(perf, open(os.path.join(OUT, "finbert_perf.json"), "w"), indent=1)
    g = g.merge(sc, on="title", how="left")
    g["fb"] = g["p_pos"] - g["p_neg"]
    log(f"FinBERT done: pos {(g.fb > TAU).mean():.1%}, neg {(g.fb < -TAU).mean():.1%}")

    # prices
    P = {}
    for s in g["sym"].unique():
        d = load_daily(s)
        if d is not None:
            P[s] = d
    px = pd.concat(P, names=["sym", "date"]).reset_index()
    px = px[px["date"] >= "2025-10-01"].sort_values(["sym", "date"])
    px["oc"] = px["close"] / px["open"] - 1
    px["gap"] = px["open"] / px.groupby("sym")["close"].shift(1) - 1
    px["fwd5"] = px.groupby("sym")["close"].shift(-4) / px["open"] - 1
    cal = pd.DatetimeIndex(sorted(px["date"].unique()))
    log(f"prices: {len(P)} symbols, {len(cal)} trading days")

    # point-in-time mapping to first tradable day
    ist = g["published_utc"].dt.tz_convert("Asia/Kolkata")
    d0 = ist.dt.tz_localize(None).dt.normalize()
    pre_open = (~g["time_is_date_only"]) & ((ist.dt.hour * 60 + ist.dt.minute) < 555)
    avail = np.where(pre_open, d0, d0 + pd.Timedelta(days=1))
    pos = cal.searchsorted(pd.DatetimeIndex(avail))
    ok = pos < len(cal)
    g = g[ok].copy(); g["date"] = cal[pos[ok]]

    def agg(sub):
        return sub.groupby(["sym", "date"]).agg(fb=("fb", "mean"), lex=("sent_lex", "mean"),
                                                n=("fb", "size")).reset_index()

    variants_src = {"all": g, "relevant": g[g["name_in_title"] & ~g["is_price_recap"]]}
    panels = {k: agg(v).merge(px, on=["sym", "date"], how="inner") for k, v in variants_src.items()}

    # ---- event study
    ev = panels["all"].copy()
    ev["bucket"] = pd.cut(ev["fb"], [-1.01, -0.5, -0.1, 0.1, 0.5, 1.01],
                          labels=["strong neg", "neg", "neutral", "pos", "strong pos"])
    es = ev.groupby("bucket").agg(n=("oc", "size"), oc_bps=("oc", lambda x: x.mean() * 1e4),
                                  oc_t=("oc", lambda x: x.mean() / x.std() * np.sqrt(len(x))),
                                  gap_bps=("gap", lambda x: x.mean() * 1e4),
                                  fwd5_bps=("fwd5", lambda x: x.mean() * 1e4))
    log("event study (all headlines):\n" + es.round(2).to_string())

    days = cal[(cal >= "2025-11-17") & (cal <= "2026-10-29")]

    def strat(panel, col, ret, cost, long_only=False):
        p = panel.dropna(subset=[ret, col]).copy()
        p["dir"] = np.where(p[col] >= TAU, 1, np.where(p[col] <= -TAU, -1, 0))
        if long_only:
            p["dir"] = p["dir"].clip(lower=0)
        p = p[p["dir"] != 0]
        nday = p.groupby("date")["dir"].transform("size")
        p["w"] = np.minimum(MAX_W, 1.0 / nday)
        p["gross"] = p["dir"] * p[ret]
        p["net"] = p["gross"] - 2 * cost
        daily = (p["w"] * p["net"]).groupby(p["date"]).sum()
        if ret == "fwd5":   # 5-day hold: spread each trade's P&L over its holding (approx: /5, overlapping books)
            daily = daily / 5
        m = metrics(daily, p, days)
        m["longs"] = int((p["dir"] > 0).sum()); m["shorts"] = int((p["dir"] < 0).sum())
        return m

    res = {
        "finbert_all_intraday": strat(panels["all"], "fb", "oc", COST_INTRA),
        "finbert_relevant_intraday": strat(panels["relevant"], "fb", "oc", COST_INTRA),
        "finbert_relevant_longonly": strat(panels["relevant"], "fb", "oc", COST_INTRA, True),
        "lexicon_relevant_intraday": strat(panels["relevant"], "lex", "oc", COST_INTRA),
        "finbert_relevant_5day_swing": strat(panels["relevant"], "fb", "fwd5", COST_DELIV),
        "finbert_relevant_intraday_0cost": strat(panels["relevant"], "fb", "oc", 0.0),
    }
    bh = px[px["date"].isin(days)].groupby("date")["close"].size()
    ew = px.copy(); ew["cc"] = ew.groupby("sym")["close"].pct_change()
    res["buy_and_hold_nifty500_ew"] = metrics(ew.groupby("date")["cc"].mean(), None, days)

    # prediction metrics (FinBERT sign vs open->close sign)
    from sklearn.metrics import precision_recall_fscore_support, accuracy_score
    pr = panels["relevant"].dropna(subset=["oc"])
    pr = pr[(pr["fb"].abs() >= TAU) & (pr["oc"] != 0)]
    yt, yp = np.sign(pr["oc"]), np.sign(pr["fb"])
    p_, r_, f_, _ = precision_recall_fscore_support(yt, yp, average="binary", pos_label=1)
    pred = dict(n=len(pr), direction_accuracy=float(accuracy_score(yt, yp)), precision=float(p_),
                recall=float(r_), f1=float(f_),
                spearman_fb_vs_oc=float(panels["relevant"][["fb", "oc"]].corr("spearman").iloc[0, 1]),
                spearman_fb_vs_gap=float(panels["relevant"][["fb", "gap"]].corr("spearman").iloc[0, 1]),
                spearman_lex_vs_oc=float(panels["relevant"][["lex", "oc"]].corr("spearman").iloc[0, 1]))

    summary = dict(strategies=res, event_study=es.reset_index().astype({"bucket": str}).to_dict("records"),
                   prediction=pred, finbert_perf=perf, runtime_sec=time.time() - t0)
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=2, default=float)
    pd.DataFrame(res).T.to_csv(os.path.join(OUT, "strategies.csv"))
    pd.set_option("display.width", 230)
    print(pd.DataFrame(res).T.round(4).to_string())
    print(json.dumps(pred, indent=1)); print(json.dumps(perf, indent=1))
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
