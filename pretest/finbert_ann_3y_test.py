"""
Strict FinBERT + RSI + MA (Yaqin et al. 2026 rules) over 2022-2026 using NSE corporate
announcements (exact timestamps) as the news source, NIFTY 500 universe.

Strict timing (same as the 1-year "strict_no_lookahead" variant):
  announcement on calendar day d -> sentiment day = next trading day after d
  -> signal checked at that day's close -> entry at the following open.
"""
import os, sys, json, time
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from regimeguard_test import metrics  # noqa: E402
from finbert_rsi_ma_test import load, simulate, COST  # noqa: E402

ANN = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\news\nse_announcements.parquet"
D1 = r"C:\Users\sreeu\OneDrive\Desktop\kotakn\data\historical\fyers\nifty500_full\2021-10-29_to_2026-10-29\three_years\1D"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "finbert_ann_3y")
DROP = ["Loss of Share Certificates", "Trading Window", "Copy of Newspaper Publication",
        "Analysts/Institutional Investor Meet/Con. Call Updates", "Schedule of Analysts/Institutional Investor Meet/Con. Call",
        "Certificate under SEBI (Depositories and Participants) Regulations, 2018", "Shareholders meeting",
        "ESOP/ESOS/ESPS", "Investor Presentation", "Disclosure under SEBI Takeover Regulations",
        "Change in Director(s)", "Closure of Trading Window", "Record Date", "Book Closure",
        "Duplicate Share Certificate", "Change in Directors/ Key Managerial Personnel/ Auditor/ Compliance Officer/ Share Transfer Agent"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def score(texts):
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    tok = AutoTokenizer.from_pretrained("ProsusAI/finbert")
    mdl = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert").eval()
    lab = {v.lower(): k for k, v in mdl.config.id2label.items()}
    torch.set_num_threads(os.cpu_count() or 4)
    out = np.zeros((len(texts), 3), dtype=np.float32)
    with torch.no_grad():
        for i in range(0, len(texts), 64):
            enc = tok(texts[i:i + 64], padding=True, truncation=True, max_length=96, return_tensors="pt")
            out[i:i + 64] = torch.softmax(mdl(**enc).logits, -1).numpy()
            if i % 6400 == 0:
                log(f"  scored {i:,}/{len(texts):,}")
    return pd.DataFrame({"tmpl": texts, "p_pos": out[:, lab["positive"]],
                         "p_neg": out[:, lab["negative"]], "p_neu": out[:, lab["neutral"]]})


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    uni = set(f.split("_1D_")[0] for f in os.listdir(D1))
    a = pd.read_parquet(ANN, columns=["symbol", "ts", "desc", "text", "company"])
    a = a[a["symbol"].isin(uni) & ~a["desc"].isin(DROP)].copy()
    a["tmpl"] = [(str(t).replace(str(c), "").replace("has informed the Exchange about", "")
                  .replace("has informed the Exchange regarding", "").strip())[:400]
                 for t, c in zip(a["text"], a["company"])]
    a["tmpl"] = (a["desc"].astype(str) + ": " + a["tmpl"]).str.slice(0, 400)
    log(f"announcements kept: {len(a):,}, unique texts {a['tmpl'].nunique():,}")
    cache = os.path.join(OUT, "ann_scores.parquet")
    if os.path.exists(cache):
        sc = pd.read_parquet(cache)
    else:
        sc = score(a["tmpl"].drop_duplicates().tolist())
        sc.to_parquet(cache)
    a = a.merge(sc, on="tmpl", how="left")
    a["lab"] = np.array(["pos", "neg", "neu"])[np.argmax(a[["p_pos", "p_neg", "p_neu"]].to_numpy(), 1)]
    log(f"labels: {a['lab'].value_counts(normalize=True).round(3).to_dict()}")

    px = {s: load(s) for s in a["symbol"].unique()}
    px = {s: d for s, d in px.items() if d is not None}
    cal = pd.DatetimeIndex(sorted(set().union(*[d.index for d in px.values()])))
    # strict: announcement calendar day d -> first trading day strictly after d
    d0 = a["ts"].dt.normalize() + pd.Timedelta(days=1)
    pos = cal.searchsorted(pd.DatetimeIndex(d0))
    ok = pos < len(cal)
    a = a[ok].copy(); a["date"] = cal[pos[ok]]
    cnt = a.groupby(["symbol", "date", "lab"]).size().unstack(fill_value=0)
    for c in ["pos", "neg", "neu"]:
        if c not in cnt:
            cnt[c] = 0
    posday = cnt[(cnt["pos"] > cnt["neg"]) & (cnt["pos"] > cnt["neu"])].reset_index()

    start = pd.Timestamp("2022-03-01")
    sig, tech_sig = {}, {}
    for s, d in px.items():
        dd = pd.DatetimeIndex(sorted(posday.loc[posday["symbol"] == s, "date"]))
        dd = dd[dd >= start]
        keep = dd[d["tech"].reindex(dd).fillna(False).to_numpy()]
        if len(keep):
            sig[s] = keep
        tech_sig[s] = d.index[d["tech"] & (d.index >= start)]
    days = cal[(cal >= start) & (cal <= "2026-10-29")]
    out, yearly = {}, {}
    for k, sg in [("finbert_ann_strict", sig), ("rsi_ma_only", tech_sig)]:
        daily, tr = simulate(px, sg)
        tr.to_csv(os.path.join(OUT, f"trades_{k}.csv"), index=False)
        m = metrics(daily, tr.rename(columns={"ret": "net"}).assign(gross=tr["ret"] + 2 * COST), days)
        m["avg_hold_days"] = float(tr["days"].mean())
        m["open_losers_at_end"] = int(tr["forced_end"].sum())
        out[k] = m
        r = daily.reindex(days).fillna(0)
        yearly[k] = r.groupby(r.index.year).apply(lambda x: (1 + x).prod() - 1)
        last3 = r[r.index >= "2023-11-01"]
        out[k]["last3y_total"] = float((1 + last3).prod() - 1)
        out[k]["last3y_sharpe"] = float(last3.mean() / last3.std() * np.sqrt(252))
        out[k]["trades_per_year"] = len(tr) / (len(days) / 252)
    allc = pd.concat({s: d["close"] for s, d in px.items()}, axis=1)
    bh = allc.pct_change(fill_method=None).mean(1).reindex(days).fillna(0)
    out["buy_and_hold_ew"] = metrics(bh, None, days)
    yearly["buy_and_hold_ew"] = bh.groupby(bh.index.year).apply(lambda x: (1 + x).prod() - 1)
    l3 = bh[bh.index >= "2023-11-01"]
    out["buy_and_hold_ew"]["last3y_total"] = float((1 + l3).prod() - 1)
    out["buy_and_hold_ew"]["last3y_sharpe"] = float(l3.mean() / l3.std() * np.sqrt(252))
    Y = pd.DataFrame(yearly)
    json.dump(dict(strategies=out, yearly=Y.to_dict()), open(os.path.join(OUT, "summary.json"), "w"),
              indent=2, default=float)
    pd.set_option("display.width", 250)
    T = pd.DataFrame(out).T
    print(T[[c for c in ["total_return", "cagr", "sharpe", "max_drawdown", "trades", "trades_per_year", "win_rate",
                         "profit_factor", "avg_hold_days", "open_losers_at_end", "last3y_total", "last3y_sharpe"]
             if c in T]].round(3).to_string())
    print((Y * 100).round(1).to_string())
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
