/* Lakshmi AI layer: AI suggestion strips on every page and the AI-first pages
   (Live AI Signals, AI Intelligence, Strategy Overview, Portfolio Analytics, Paper Trading simulator, Backtest Lab).
   Every number comes from /api/advisor/* and the existing model / risk APIs. */
const dfmt = d => String(d).replace(/(\d{4})(\d{2})(\d{2})/, "$3-$2-$1");
const AIK = { action: "ais-act", warn: "ais-warn", good: "ais-good", info: "ais-info" };
const AICON = { action: "➜", warn: "!", good: "✓", info: "✦" };
const ACTC = { EXIT: "r", TRIM: "a", REVIEW: "a", ADD: "g", HOLD: "b", DIVERSIFY: "a", HEDGE: "r", CONSIDER: "g" };
const actChip = a => `<span class="achip ac-${ACTC[a] || "b"}">${esc(a)}</span>`;
const pctTop = p => p == null ? "–" : `Top ${Math.max(1, Math.round(100 - p))}%`;

/* ---------------- AI suggestion strip (shown on every main page) ---------------- */
async function aiStrip(page, after) {
  const box = document.createElement("div"); box.className = "aistrip";
  box.innerHTML = `<div class="ais-h"><span><span class="ai-dot">✦</span> Lakshmi AI</span><span class="muted small">analysing…</span></div>`;
  if (after && after.parentNode) after.after(box); else view.prepend(box);
  try {
    const r = await api(`/api/advisor/insights?page=${page}`);
    if (!r.cards.length) { box.remove(); return; }
    box.innerHTML = `<div class="ais-h"><span><span class="ai-dot">✦</span> Lakshmi AI suggests</span><span class="muted small">${esc(r.note)}</span></div>
      <div class="ais-cards">${r.cards.map(c => `<div class="ais-c ${AIK[c.kind] || "ais-info"}"><div class="ais-t"><i>${AICON[c.kind] || "✦"}</i><span>${esc(c.title)}</span></div>
        <div class="ais-x">${esc(c.text)}</div>${c.href ? `<a class="ais-l" href="${esc(c.href)}">${esc(c.cta || "Open")} →</a>` : ""}</div>`).join("")}</div>`;
  } catch (e) { box.remove(); }
}
function tabbed(key, tabs, cur) {
  const bar = document.createElement("div"); bar.className = "tabs";
  bar.innerHTML = tabs.map(([k, l]) => `<button data-tb="${k}" class="${k === cur ? "on" : ""}">${l}</button>`).join("");
  view.prepend(bar);
  bar.querySelectorAll("[data-tb]").forEach(b => b.onclick = () => { sessionStorage["tab_" + key] = b.dataset.tb; route(); });
}
function gauge(id, value, title, opt = {}) {
  const rg = opt.range || [0, 100];
  plot(id, [{ type: "indicator", mode: "gauge+number", value, number: { suffix: opt.suffix || "", prefix: opt.prefix || "", font: { size: 24, color: "#0f1b33" }, valueformat: opt.fmt || ".0f" },
    title: { text: title, font: { size: 12, color: "#64748b" } },
    gauge: { axis: { range: rg, ticksuffix: opt.suffix || "", tickfont: { size: 9 } }, bar: { color: opt.color || (isTeal() ? C.teal : "#2563eb"), thickness: .3 }, bgcolor: "#f1f5f9", borderwidth: 0,
      steps: opt.steps || [{ range: [rg[0], rg[0] + .35 * (rg[1] - rg[0])], color: "rgba(34,197,94,.22)" }, { range: [rg[0] + .35 * (rg[1] - rg[0]), rg[0] + .6 * (rg[1] - rg[0])], color: "rgba(245,158,11,.22)" }, { range: [rg[0] + .6 * (rg[1] - rg[0]), rg[1]], color: "rgba(239,68,68,.22)" }] } }],
    { margin: { l: 22, r: 22, t: 46, b: 6 } });
}
const meter = (name, m) => `<div class="mtr"><div class="mtr-h"><b>${esc(name)}</b><span>${esc(m.value)}</span></div>
  <div class="mtr-b"><i style="left:${Math.max(0, Math.min(100, m.score)).toFixed(0)}%"></i></div><div class="muted small">${esc(m.help)} · <b>${m.score.toFixed(0)}</b>/100</div></div>`;

/* ================================================================= PER-SYMBOL AI SIGNAL (drawer + Live page) */
async function aiRender(box, sym, day, onDay) {
  box.innerHTML = `<div class="loader">Running LightGBM, MLP and LSTM for ${esc(sym)}…</div>`;
  let r;
  try { r = await api(`/api/ai/symbol?sym=${encodeURIComponent(sym)}${day ? `&day=${day}` : ""}`); }
  catch (e) { box.innerHTML = `<div class="neg">${esc(e.message)}</div>`; return null; }
  const sigCls = { INTRADAY: "sig-buy", SELL: "sig-sell", WATCH: "sig-watch", HOLD: "sig-hold", "NO SIGNAL": "sig-hold" }[r.signal] || "sig-hold";
  const sigTxt = { INTRADAY: "AI TRADE TODAY", WATCH: "ON WATCH", HOLD: "HOLD · NO TRADE", "NO SIGNAL": "NOT COVERED" }[r.signal] || r.signal;
  const days = (WL.days || []).slice().reverse();
  const pid = "aih-" + Math.random().toString(36).slice(2, 8);
  let say;
  if (!r.covered) say = `${sym} is not scored by the AI for this session, so there is no signal. ${r.last_covered_day ? `It was last scored on ${dfmt(r.last_covered_day)}.` : ""}`;
  else {
    const c = r.confidence, top = Math.max(1, Math.round(100 * (1 - r.score_pct))), win = c.hist_win_rate_decile == null ? null : (100 * c.hist_win_rate_decile).toFixed(0);
    say = r.signal === "INTRADAY" ? `${sym} is in today's AI intraday trade list: top ${top}% score with ${(100 * c.confidence).toFixed(0)}% confidence${win ? `; this score band was profitable ${win}% of the time` : ""}. Trade only the risk-approved quantity and exit the same day.`
      : r.signal === "WATCH" ? `${sym} scores well (top ${top}%) but did not make today's final selection. Keep it on watch; the AI does not trade it today.`
      : `${sym} sits in the middle of today's ranking (top ${top}%). The AI sees no edge today - no trade.`;
    if (r.regime.stressed) say += " Market regime is stressed, so the AI uses less capital.";
  }
  let html = `<div class="row" style="justify-content:space-between"><span class="sigbadge ${sigCls}">${esc(sigTxt)}</span>
      <select class="aisel">${days.map(x => `<option value="${x}" ${x === r.trade_date ? "selected" : ""}>${dfmt(x)}</option>`).join("")}</select></div>
    <div class="ai-say"><span class="ai-dot">✦</span> ${esc(say)}</div>
    <div class="muted small" style="margin-top:6px">Session ${dfmt(r.trade_date)} · ${esc(r.model)}</div>`;
  if (!r.covered) html += `<div class="callout" style="margin-top:12px">${esc(r.reason)}</div>`;
  else {
    const c = r.confidence;
    html += `<div class="aip-kpis">
        <div><span class="l">Confidence</span><b>${(100 * c.confidence).toFixed(0)}%</b><span class="muted small">models agree ${(100 * c.agreement).toFixed(0)}%</span></div>
        <div><span class="l">AI score</span><b>Top ${Math.max(1, Math.round(100 * (1 - r.score_pct)))}%</b><span class="muted small">of today's scored stocks</span></div>
        <div><span class="l">Hist. win rate</span><b>${c.hist_win_rate_decile == null ? "–" : (100 * c.hist_win_rate_decile).toFixed(1) + "%"}</b><span class="muted small">for this score band</span></div>
        <div><span class="l">Market regime</span><b>${esc(r.regime.label)}</b><span class="muted small">RL capital ${(100 * r.regime.rl_exposure).toFixed(0)}%</span></div></div>
      ${c.ood_flag ? `<div class="callout bad">Unusual inputs today (out of the training distribution) - confidence halved.</div>` : ""}
      <h4>Model votes</h4>${Object.entries(r.models).map(([k, v]) => `<div class="mv"><span>${esc(k)}</span><div class="bar"><i style="width:${(100 * v.percentile).toFixed(0)}%;background:#2563eb"></i></div><b>${(100 * v.percentile).toFixed(0)}</b></div>`).join("")}
      <h4>Why (TreeSHAP drivers)</h4>${r.top_features.map(f => { const w = Math.min(100, Math.abs(f.contribution) * 1e4 * 2); return `<div class="shap-r"><code>${esc(f.feature)}</code><div class="bar"><i style="width:${w}%;background:${f.contribution > 0 ? "#16a34a" : "#dc2626"}"></i></div><span>${(f.contribution * 1e4).toFixed(1)} bps</span></div>`; }).join("")}
      <div class="small" style="margin-top:8px">${esc(r.explanation)}</div>
      ${r.risk ? `<h4>Risk check</h4><div class="row">${stat(r.risk.decision)} <span class="small">${r.risk.approved_qty} of ${r.risk.requested_qty} shares approved</span></div>` : ""}`;
  }
  html += `<h4>Last ${r.history.length} sessions</h4><div id="${pid}" style="height:150px"></div>
    <div class="muted small">Bar = AI score percentile that morning; dot = the AI traded it (green/red = result after costs).</div>
    <div class="muted small" style="margin-top:10px">${esc(r.basis)} · versions ${esc(Object.entries(r.model_versions).filter(([k]) => ["LightGBM", "MLP", "LSTM", "DQN sizer"].includes(k)).map(([k, v]) => k + " " + v).join(", "))}</div>
    <div class="row" style="margin-top:12px"><button class="btn" data-chartsym="${esc(sym)}">Open chart</button>${bsBtns(sym)}</div>`;
  box.innerHTML = html;
  box.querySelector(".aisel").onchange = e => onDay(+e.target.value);
  box.querySelector("[data-chartsym]").onclick = () => openChart(sym);
  const H = r.history;
  if (H.length) plot(pid, [{ type: "bar", x: H.map(h => String(h.date)), y: H.map(h => 100 * h.score_pct), marker: { color: H.map(h => h.date === r.trade_date ? "#2563eb" : "#c3d6fb") }, name: "score pct" },
    { type: "scatter", mode: "markers", x: H.filter(h => h.selected).map(h => String(h.date)), y: H.filter(h => h.selected).map(() => 104), marker: { size: 9, color: H.filter(h => h.selected).map(h => h.ai_trade_net_pct >= 0 ? "#16a34a" : "#dc2626") },
      text: H.filter(h => h.selected).map(h => `AI trade ${h.ai_trade_net_pct >= 0 ? "+" : ""}${h.ai_trade_net_pct.toFixed(2)}%`), hoverinfo: "text+x", name: "AI traded" }],
    { margin: { l: 30, r: 6, t: 6, b: 30 }, xaxis: { type: "category", showticklabels: false }, yaxis: { range: [0, 110] }, showlegend: false, hovermode: "closest" });
  return r;
}
function aiPanel(sym, day) {
  let d = $("#aip");
  if (!d) { d = document.createElement("aside"); d.id = "aip"; document.body.appendChild(d); }
  d.hidden = false;
  d.innerHTML = `<div class="aip-h"><div class="row">${symLogo(sym, 30)}<div><b>${esc(sym)}</b><div class="muted small"><span class="ai-dot">✦</span> Lakshmi AI signal</div></div></div><button class="btn ghost" id="aip-x" type="button">✕</button></div><div class="aip-b"></div>`;
  $("#aip-x").onclick = () => d.hidden = true;
  aiRender($("#aip .aip-b"), sym, day, x => aiPanel(sym, x));
}

/* ================================================================= LIVE AI SIGNALS */
async function livePage() {
  const cur = sessionStorage.tab_live || "sig";
  if (cur === "pipe") { await live(); tabbed("live", [["sig", "✦ Symbol signal"], ["pipe", "Pipeline & picks"]], cur); aiStrip("live", $(".tabs")); return; }
  const days = (await api("/api/exec/days")).slice().reverse();
  if (!WL.days.length) WL.days = days.slice().reverse();
  const sym0 = sessionStorage.liveSym || "SAIL";
  view.innerHTML = `
  <div class="card lv-search"><h3><span><span class="ai-dot">✦</span> AI signal for any NSE stock</span><span class="muted small">models trained to Dec 2025 · sessions are unseen</span></h3>
    <div class="lv-row"><div class="lvq">${symLogo(sym0, 30).replace('class="slogo"', 'class="slogo" id="lvlogo"')}<input id="lvq" type="text" placeholder="Search symbol or company - e.g. RELIANCE, Tata Steel" value="${esc(sym0)}" autocomplete="off"><div id="lvres" class="lvres" hidden></div></div>
      <select id="lvday">${days.map(x => `<option value="${x}">${dfmt(x)}</option>`).join("")}</select><button class="btn ai-btn big" id="lvgo">✦ Get AI signal</button></div></div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><h3 id="lvtitle">Signal</h3><div id="lvout" class="lvout"></div></div>
    <div class="card"><h3><span>Top AI-ranked stocks</span><span class="muted small" id="lvtd"></span></h3><div id="lvtop"><div class="loader">Ranking…</div></div></div></div>`;
  const run = async (s, day) => {
    s = (s || $("#lvq").value).trim().toUpperCase(); if (!s) return;
    sessionStorage.liveSym = s; $("#lvq").value = s; $("#lvres").hidden = true;
    $("#lvlogo").outerHTML = symLogo(s, 30).replace('class="slogo"', 'class="slogo" id="lvlogo"');
    $("#lvtitle").innerHTML = `<span class="row">${symCell(s, "NSE")}</span>`;
    const r = await aiRender($("#lvout"), s, day || +$("#lvday").value, d => { $("#lvday").value = d; run(s, d); top(); });
    if (r && r.trade_date) $("#lvday").value = r.trade_date;
  };
  const top = async () => {
    try {
      const t = await api(`/api/ai/top?day=${$("#lvday").value}&n=15`);
      $("#lvtd").textContent = dfmt(t.day);
      $("#lvtop").innerHTML = t.rows.map((x, i) => `<div class="tprow" data-ts="${esc(x.symbol)}"><span class="muted small">${i + 1}</span>${symCell(x.symbol, x.sector)}
        <div class="bar" style="width:70px"><i style="width:${(100 * x.score_pct).toFixed(0)}%;background:#2563eb"></i></div>${x.selected ? `<span class="achip ac-g">AI TRADE</span>` : `<span class="achip ac-b">WATCH</span>`}</div>`).join("") +
        `<div class="hint">Ranked by the hybrid AI score that morning. Click a stock for its full signal.</div>`;
      $$("#lvtop [data-ts]").forEach(r => r.onclick = () => run(r.dataset.ts));
    } catch (e) { $("#lvtop").innerHTML = `<div class="muted">${esc(e.message)}</div>`; }
  };
  let sT2 = null;
  $("#lvq").oninput = () => { clearTimeout(sT2); sT2 = setTimeout(async () => {
    const q = $("#lvq").value.trim(); if (q.length < 1) { $("#lvres").hidden = true; return; }
    const r = await api(`/api/mkt/search?q=${encodeURIComponent(q)}`);
    $("#lvres").innerHTML = r.length ? r.map((x, k) => `<div class="wr ${k ? "" : "sel"}" data-s="${esc(x.symbol)}">${symCell(x.symbol, x.company)}<span class="muted small">${esc(x.sector)}</span></div>`).join("") : `<div class="hint" style="padding:10px">No match</div>`;
    $("#lvres").hidden = false;
    $$("#lvres .wr").forEach(w => w.onclick = () => run(w.dataset.s));
  }, 140); };
  $("#lvq").onkeydown = e => {
    const items = $$("#lvres .wr"); let i = items.findIndex(x => x.classList.contains("sel"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); i = Math.max(0, Math.min(items.length - 1, i + (e.key === "ArrowDown" ? 1 : -1))); items.forEach((x, k) => x.classList.toggle("sel", k === i)); }
    if (e.key === "Enter") { e.preventDefault(); run(items.length && !$("#lvres").hidden ? items[Math.max(i, 0)].dataset.s : null); }
    if (e.key === "Escape") $("#lvres").hidden = true;
  };
  $("#lvq").onfocus = () => $("#lvq").select();
  $("#lvgo").onclick = () => run();
  $("#lvday").onchange = () => { run(); top(); };
  tabbed("live", [["sig", "✦ Symbol signal"], ["pipe", "Pipeline & picks"]], cur);
  aiStrip("live", $(".tabs"));
  run(sym0); top();
}

/* ================================================================= AI INTELLIGENCE (portfolio risk, projection, next steps) */
async function aiIntelPage() {
  const cur = sessionStorage.tab_ai || "pf";
  if (cur === "models") { await aiPage(); tabbed("ai", [["pf", "✦ Portfolio AI"], ["models", "Model monitoring"]], cur); return; }
  view.innerHTML = `<div class="loader">Lakshmi AI is analysing your holdings, risk and outcomes…</div>`;
  const b = await api("/api/advisor/portfolio"), rk = b.risk;
  view.innerHTML = `
  <div class="card ai-hero"><div class="hero-g">
    <div id="ig-g" class="chart sm"></div>
    <div><div class="ai-hero-t"><span class="ai-dot">✦</span> Lakshmi AI verdict <span class="muted small">holdings as of ${esc(b.asof)}</span></div>
      <p class="ai-verdict">${esc(b.verdict)}</p>
      <div class="pills">
        <div><span>Portfolio value</span><b>${inr2(b.value)}</b></div>
        <div><span>Total P&amp;L</span><b class="${cls(b.pnl)}">${inr2(b.pnl)} <small>${fmt.spct(b.pnl_pct)}</small></b></div>
        <div><span>Day's P&amp;L</span><b class="${cls(b.day_pnl)}">${inr2(b.day_pnl)}</b></div>
        <div><span>Beta to NIFTY 500</span><b>${rk.beta.toFixed(2)}</b></div>
        <div><span>1-day VaR 95%</span><b class="neg">${inr2(-rk.var95_rs)}</b></div>
        <div><span>Effective stocks</span><b>${rk.effective_n.toFixed(1)}</b></div></div></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Risk exposure</h3><div class="mtrs">${Object.entries(b.meters).map(([k, m]) => meter(k, m)).join("")}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Sector exposure</h3><div id="ig-sec" class="chart sm"></div></div>
    <div class="card"><h3>Risk share vs weight per stock</h3><div id="ig-rc" class="chart sm"></div><div class="hint">A risk bar longer than its weight dot means the stock adds more risk than its size.</div></div></div>
  <div class="card" style="margin-top:16px"><h3><span>Future projection ${basis("SIMULATED")}</span><div class="seg sm" id="ig-hz">${[["21", "1 month"], ["63", "3 months"], ["126", "6 months"], ["252", "1 year"]].map(([k, l]) => `<button data-v="${k}" class="${k === "63" ? "on" : ""}">${l}</button>`).join("")}</div></h3>
    <div class="grid g32"><div id="ig-fan" class="chart"></div><div id="ig-pst"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3><span><span class="ai-dot">✦</span> What to do next</span><span class="muted small">${Object.entries(b.actions).map(([k, v]) => `${v} ${k.toLowerCase()}`).join(" · ")}</span></h3>
      <div class="steps">${b.steps.length ? b.steps.map((s, i) => `<div class="step"><span class="sn">${i + 1}</span>${actChip(s.action)}<div>${s.symbol ? `<a href="#/charts?${esc(s.symbol)}"><b>${esc(s.symbol)}</b></a> · ` : ""}${esc(s.text)}</div></div>`).join("") : `<div class="muted">Nothing to change today - every position passes the AI checks.</div>`}</div></div>
    <div class="card"><h3>Candidates to add <span class="muted small">strong momentum, not held</span></h3>
      ${b.candidates.map(c => `<div class="cand">${symCell(c.symbol, c.sector)}<div class="small"><b class="pos">${fmt.spct(c.ret_3m_pct, 1)}</b> 3m · momentum ${c.momentum_pct.toFixed(0)}/100${c.ai_pct != null ? ` · AI ${pctTop(c.ai_pct)}` : ""}</div>
        <span class="act" style="display:inline-flex"><button class="b-ic ai-btn" data-ai="${esc(c.symbol)}">✦</button><button class="b-buy" data-buy="${esc(c.symbol)}">B</button></span></div>`).join("")}</div></div>
  <div class="card" style="margin-top:16px"><h3>Holdings · AI action per stock</h3>${table([["Stock", r => symCell(r.symbol, r.sector)], ["Weight", r => fmt.pct(r.weight_pct)], ["Risk share", r => fmt.pct(r.risk_pct)],
    ["P&L", r => `<span class="${cls(r.pnl)}">${inr2(r.pnl)}</span> <span class="small ${cls(r.pnl_pct)}">${fmt.spct(r.pnl_pct, 1)}</span>`], ["1 month", r => `<span class="${cls(r.ret_1m_pct)}">${fmt.spct(r.ret_1m_pct, 1)}</span>`],
    ["Momentum", r => r.momentum_pct == null ? "–" : `${r.momentum_pct.toFixed(0)}/100`], ["Trend", r => `${r.above_50dma ? "▲" : "▼"}50 ${r.above_200dma ? "▲" : "▼"}200`],
    ["AI action", r => actChip(r.action)], ["Why", r => `<span class="small wrapc">${esc(r.why)}</span>`], ["", r => `<span class="act" style="display:inline-flex"><button class="b-ic ai-btn" data-ai="${esc(r.symbol)}">✦</button></span>${bsBtns(r.symbol)}`]], b.rows, { h: 560 })}
    <div class="hint">${esc(b.method)} ${esc(b.basis)}. ${esc(b.note)}</div></div>`;
  gauge("ig-g", b.overall.score, `Overall risk · ${b.overall.level}`);
  const sk = Object.keys(b.sectors);
  plot("ig-sec", [{ type: "pie", hole: .58, labels: sk, values: sk.map(k => b.sectors[k]), textinfo: "label+percent", textposition: "outside", marker: { colors: sk.map((_, i) => LOGO_BG[i % LOGO_BG.length]) } }],
    { showlegend: false, margin: { l: 30, r: 30, t: 20, b: 20 } });
  const rows = b.rows.slice().sort((x, y) => x.risk_pct - y.risk_pct);
  plot("ig-rc", [{ type: "bar", orientation: "h", y: rows.map(r => r.symbol), x: rows.map(r => r.risk_pct), name: "Risk share", marker: { color: rows.map(r => r.risk_pct > 1.5 * r.weight_pct ? C.red : C.teal) } },
    { type: "scatter", mode: "markers", y: rows.map(r => r.symbol), x: rows.map(r => r.weight_pct), name: "Weight", marker: { color: TH().strong, size: 7, symbol: "diamond" } }],
    { margin: { l: 96, r: 10, t: 24, b: 30 }, xaxis: { ticksuffix: "%" }, hovermode: "y unified", legend: { orientation: "h", y: 1.1 } });
  const fan = hz => {
    const p = b.projection[hz], t = p.t, B = p.bands;
    plot("ig-fan", [{ x: t, y: B["95"], line: { width: 0 }, showlegend: false, hoverinfo: "skip" }, { x: t, y: B["5"], fill: "tonexty", fillcolor: "#2563eb16", line: { width: 0 }, name: "5–95%" },
      { x: t, y: B["75"], line: { width: 0 }, showlegend: false, hoverinfo: "skip" }, { x: t, y: B["25"], fill: "tonexty", fillcolor: "#2563eb33", line: { width: 0 }, name: "25–75%" },
      { x: t, y: B["50"], name: "Middle outcome", line: { color: C.teal, width: 3 } }, { x: [t[0], t[t.length - 1]], y: [b.value, b.value], name: "Today", line: { color: "#94a3b8", dash: "dot" } }],
      { xaxis: { title: "trading days ahead" }, yaxis: { tickprefix: "₹" } });
    $("#ig-pst").innerHTML = `<div class="grid g2">${kpi("Middle outcome", inr2(p.p50), `<span class="${cls(p.exp_ret_pct)}">${fmt.spct(p.exp_ret_pct, 1)}</span>`, true)}${kpi("Chance of a loss", fmt.pct(100 * p.prob_loss, 0), `P(fall ≥10% from peak) ${fmt.pct(100 * p.prob_dd10, 0)}`)}
      ${kpi("Bad case (5%)", `<span class="neg">${inr2(p.p5)}</span>`, fmt.spct(100 * (p.p5 / b.value - 1), 1))}${kpi("Good case (95%)", `<span class="pos">${inr2(p.p95)}</span>`, fmt.spct(100 * (p.p95 / b.value - 1), 1))}</div>
      <h4 class="sub">If the market falls</h4>${Object.entries(rk.shock).map(([k, v]) => `<div class="shk"><span>${esc(k)}</span><b class="neg">${inr2(v.rs)}</b><span class="muted small">${fmt.spct(v.pct, 1)}</span></div>`).join("")}`;
  };
  $$("#ig-hz button").forEach(x => x.onclick = () => { $$("#ig-hz button").forEach(y => y.classList.toggle("on", y === x)); fan(x.dataset.v); });
  fan("63");
  tabbed("ai", [["pf", "✦ Portfolio AI"], ["models", "Model monitoring"]], cur);
}

/* ================================================================= STRATEGY OVERVIEW (dynamic allocation + equity) */
async function overviewPage() {
  const P = JSON.parse(sessionStorage.ovp || '{"lookback":63,"rebalance":5,"stress_cash":0.15}');
  const [d, o] = await Promise.all([api(`/api/advisor/allocation?lookback=${P.lookback}&rebalance=${P.rebalance}&stress_cash=${P.stress_cash}`), api("/api/overview")]);
  const m = d.metrics, N = d.x.length;
  view.innerHTML = `
  <div class="grid g6">${kpi("CAGR · dynamic", fmt.pct(m.dynamic["CAGR_%"]), `static 50/50 ${fmt.pct(m.static["CAGR_%"])}`, true)}${kpi("Sharpe", m.dynamic.Sharpe.toFixed(2), `static ${m.static.Sharpe.toFixed(2)} · NIFTY ${m.bench.Sharpe.toFixed(2)}`)}
    ${kpi("Max drawdown", fmt.pct(m.dynamic["MaxDD_%"]), `static ${fmt.pct(m.static["MaxDD_%"])}`)}${kpi("₹10 L became", fmt.inr(d.equity.dynamic[N - 1]), `static ${fmt.inr(d.equity.static[N - 1])}`)}
    ${kpi("Allocation now", `${(100 * d.now.ai).toFixed(0)} / ${(100 * d.now.mom).toFixed(0)}${d.now.cash ? ` / ${(100 * d.now.cash).toFixed(0)}` : ""}`, "AI / momentum" + (d.now.cash ? " / cash" : "") + " %")}
    ${kpi("Winning days", fmt.pct(m.dynamic["WinDays_%"]), `volatility ${fmt.pct(m.dynamic["Volatility_%"])}`)}</div>
  <div class="card" style="margin-top:16px"><h3><span>Dynamic capital allocation ${basis("BACKTEST")}</span><span class="row">
      <label class="small muted">Look-back <select id="ov-lb">${[21, 42, 63, 126, 252].map(v => `<option ${v === P.lookback ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="small muted">Rebalance every <select id="ov-rb">${[[1, "day"], [5, "week"], [10, "2 weeks"], [21, "month"]].map(([v, l]) => `<option value="${v}" ${v === P.rebalance ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <label class="small muted">Cash in stress <select id="ov-sc">${[0, 0.1, 0.15, 0.25, 0.4].map(v => `<option value="${v}" ${v === P.stress_cash ? "selected" : ""}>${(100 * v).toFixed(0)}%</option>`).join("")}</select></label></span></h3>
    <div class="grid g32"><div><div id="ov-al" class="chart"></div><input type="range" id="ov-sl" min="0" max="${N - 1}" value="${N - 1}" style="width:100%"></div>
      <div><div class="ov-date" id="ov-dt"></div><div id="ov-pie" class="chart sm"></div><div class="callout"><span class="ai-dot">✦</span> ${esc(d.why)}</div></div></div>
    <div class="hint">${esc(d.method)}</div></div>
  <div class="card" style="margin-top:16px"><h3><span>Equity curve · ₹10 lakh start</span><span class="row"><button class="btn" id="ov-play">▶ Replay</button><button class="btn" id="ov-log">Log scale</button></span></h3>
    <div id="ov-eq" class="chart lg"></div><div id="ov-dd" class="chart xs"></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Return by year</h3><div id="ov-yr" class="chart"></div></div>
    <div class="card"><h3>Strategy leaderboard</h3>${table([["Strategy", r => `<b>${esc(r.name)}</b>`], ["CAGR", r => fmt.pct(r["CAGR_%"])], ["Sharpe", r => n(r.Sharpe)], ["Sortino", r => n(r.Sortino)], ["Max DD", r => `<span class="neg">${fmt.pct(r["MaxDD_%"])}</span>`], ["Win days", r => fmt.pct(r["WinDays_%"])]],
      [{ name: "✦ Dynamic risk parity", ...m.dynamic }].concat(o.table))}</div></div>`;
  const reload = () => { sessionStorage.ovp = JSON.stringify({ lookback: +$("#ov-lb").value, rebalance: +$("#ov-rb").value, stress_cash: +$("#ov-sc").value }); route(); };
  ["ov-lb", "ov-rb", "ov-sc"].forEach(id => $("#" + id).onchange = reload);
  plot("ov-al", [{ x: d.x, y: d.w_ai, name: "AI intraday", stackgroup: "a", line: { color: C.teal, width: .5 }, fillcolor: "#2563eb99" },
    { x: d.x, y: d.w_mom, name: "Momentum", stackgroup: "a", line: { color: C.amber, width: .5 }, fillcolor: "#d9770699" },
    { x: d.x, y: d.w_cash, name: "Cash", stackgroup: "a", line: { color: C.grey, width: .5 }, fillcolor: "#94a3b866" }],
    { yaxis: { ticksuffix: "%", range: [0, 100] }, shapes: [] });
  const at = i => {
    $("#ov-dt").innerHTML = `<b>${d.x[i]}</b> <span class="muted small">equity ${fmt.inr(d.equity.dynamic[i])}</span>`;
    plot("ov-pie", [{ type: "pie", hole: .6, sort: false, values: [d.w_ai[i], d.w_mom[i], d.w_cash[i]], labels: ["AI intraday", "Momentum", "Cash"], marker: { colors: [C.teal, C.amber, C.grey] }, textinfo: "label+percent" }],
      { showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 }, annotations: [{ text: fmt.inr(d.equity.dynamic[i]), showarrow: false, font: { size: 15, color: "#0f1b33" } }] });
    Plotly.relayout("ov-al", { shapes: [{ type: "line", xref: "x", yref: "paper", x0: d.x[i], x1: d.x[i], y0: 0, y1: 1, line: { color: TH().strong, width: 1.5, dash: "dot" } }] });
  };
  $("#ov-sl").oninput = e => at(+e.target.value); at(N - 1);
  let log = true, k = N;
  const E = d.equity;
  const drawEq = upto => {
    const s = (a) => a.slice(0, upto), xs = d.x.slice(0, upto);
    plot("ov-eq", [candleTrace(xs, s(E.dynamic), "✦ Dynamic allocation"), { x: xs, y: s(E.static), name: "Static 50 / 50", line: { color: C.violet, width: 2 } },
      { x: xs, y: s(E.ai), name: "AI sleeve", line: { color: C.blue, width: 1, dash: "dot" } }, { x: xs, y: s(E.mom), name: "Momentum sleeve", line: { color: C.amber, width: 1, dash: "dot" } },
      { x: xs, y: s(E.bench), name: "NIFTY 500 buy & hold", line: { color: C.grey, width: 2, dash: "dash" } }],
      { yaxis: { type: log ? "log" : "linear", tickprefix: "₹" }, xaxis: { range: [d.x[0], d.x[N - 1]] }, datarevision: upto });
    plot("ov-dd", [{ x: xs, y: d.dd_dynamic.slice(0, upto), fill: "tozeroy", fillcolor: "#dc262622", line: { color: C.red, width: 1 }, name: "Drawdown" }],
      { yaxis: { ticksuffix: "%" }, xaxis: { range: [d.x[0], d.x[N - 1]] }, showlegend: false, margin: { l: 50, r: 16, t: 4, b: 24 } });
  };
  drawEq(N);
  $("#ov-log").onclick = () => { log = !log; $("#ov-log").textContent = log ? "Log scale" : "Linear scale"; drawEq(k); };
  let anim = null;
  $("#ov-play").onclick = () => {
    if (anim) { cancelAnimationFrame(anim); anim = null; $("#ov-play").textContent = "▶ Replay"; return; }
    k = 2; $("#ov-play").textContent = "⏸ Stop";
    const step = () => { k = Math.min(N, k + Math.ceil(N / 160)); drawEq(k); $("#ov-sl").value = k - 1; at(k - 1); if (k < N && $("#ov-eq")) anim = requestAnimationFrame(step); else { anim = null; if ($("#ov-play")) $("#ov-play").textContent = "▶ Replay"; } };
    anim = requestAnimationFrame(step);
  };
  cleanup = () => { if (anim) cancelAnimationFrame(anim); };
  const ys = o.yearly.series, keys = ["Full platform", "AI intraday sleeve (LightGBM + DL + RL)", "Momentum + 200-day MA", "NIFTY 500 buy & hold"], cols = [C.teal, C.blue, C.amber, C.grey];
  plot("ov-yr", keys.filter(k2 => ys[k2]).map((nm, i) => ({ type: "bar", name: nm.replace(" (LightGBM + DL + RL)", ""), x: o.yearly.years.map(y => y === "2026" ? "2026 (Jan–Oct)" : y), y: ys[nm], marker: { color: cols[i] },
    text: ys[nm].map(v => v.toFixed(0) + "%"), textposition: "auto", textfont: { size: 10 } })), { barmode: "group", yaxis: { ticksuffix: "%" }, hovermode: "closest", uniformtext: { minsize: 8, mode: "hide" } });
  aiStrip("overview");
}

/* ================================================================= PORTFOLIO ANALYTICS */
async function portfolioMain() {
  const [b, d, pf] = await Promise.all([api("/api/advisor/portfolio"), api("/api/advisor/allocation"), api("/api/portfolio/overview")]);
  const m = d.metrics, N = d.x.length, u = pf.utilisation, uNow = u.total[u.total.length - 1];
  const ddNow = -d.dd_dynamic[N - 1], ddMax = -Math.min(...d.dd_dynamic);
  const best = b.rows.slice().sort((x, y) => y.pnl - x.pnl);
  view.innerHTML = `
  <div class="grid g5">
    <div class="card"><div id="pg1" class="chart gs"></div></div><div class="card"><div id="pg2" class="chart gs"></div></div><div class="card"><div id="pg3" class="chart gs"></div></div>
    <div class="card"><div id="pg4" class="chart gs"></div></div><div class="card"><div id="pg5" class="chart gs"></div></div></div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card pnl"><h3>Profit &amp; loss · holdings ${basis("PAPER")}</h3><div class="big2 ${cls(b.pnl)}">${inr2(b.pnl)} <small>${fmt.spct(b.pnl_pct)}</small></div>
      <div class="pnlrow"><span>Invested</span><b>${inr2(b.invested)}</b></div><div class="pnlrow"><span>Current value</span><b>${inr2(b.value)}</b></div>
      <div class="pnlrow"><span>Day's P&amp;L</span><b class="${cls(b.day_pnl)}">${inr2(b.day_pnl)}</b></div>
      <div class="pnlrow"><span>Profitable stocks</span><b>${b.rows.filter(r => r.pnl > 0).length} / ${b.rows.length}</b></div></div>
    <div class="card"><h3>Top gainers</h3>${best.slice(0, 4).map(r => `<div class="mini">${symCell(r.symbol)}<span class="pos">${inr2(r.pnl)}</span><span class="small pos">${fmt.spct(r.pnl_pct, 1)}</span></div>`).join("")}</div>
    <div class="card"><h3>Top losers</h3>${best.slice(-4).reverse().map(r => `<div class="mini">${symCell(r.symbol)}<span class="${cls(r.pnl)}">${inr2(r.pnl)}</span><span class="small ${cls(r.pnl_pct)}">${fmt.spct(r.pnl_pct, 1)}</span></div>`).join("")}</div></div>
  <div class="card" style="margin-top:16px"><h3>Strategy metrics · current ${basis("BACKTEST")}</h3>${table([["Strategy", r => `<b>${esc(r[0])}</b>`], ["CAGR", r => fmt.pct(r[1]["CAGR_%"])], ["Sharpe", r => n(r[1].Sharpe)], ["Sortino", r => n(r[1].Sortino)],
      ["Max DD", r => `<span class="neg">${fmt.pct(r[1]["MaxDD_%"])}</span>`], ["Calmar", r => n(r[1].Calmar, 1)], ["Volatility", r => fmt.pct(r[1]["Volatility_%"])], ["Win days", r => fmt.pct(r[1]["WinDays_%"])], ["₹10 L →", r => fmt.inr(1e6 + r[1].NetProfit_Rs)]],
      [["✦ Dynamic risk parity (live allocation)", m.dynamic], ["Static 50 / 50", m.static], ["AI intraday sleeve", m.ai], ["Momentum sleeve", m.mom], ["NIFTY 500 buy & hold", m.bench]])}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Equity &amp; drawdown · dynamic allocation</h3><div id="pc-eq" class="chart"></div></div>
    <div class="card"><h3>Capital utilisation <span class="muted small">now ${fmt.pct(uNow)} · avg ${fmt.pct(u.avg_utilisation_pct)}</span></h3><div id="pc-ut" class="chart"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Risk-parity weights over time</h3><div id="pc-w" class="chart sm"></div></div>
    <div class="card"><h3>Risk parity now · capital vs risk share</h3><div id="pc-rp" class="chart sm"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Allocation parameters <a class="btn" href="#/overview">Change in Strategy Overview</a></h3>
    <div class="params">${[["Method", "Risk parity (equal risk contribution)"], ["Look-back window", d.params.lookback + " sessions"], ["Rebalance", `every ${d.params.rebalance} session(s)`],
      ["AI share limits", `${(100 * d.params.floor).toFixed(0)}% – ${(100 - 100 * d.params.floor).toFixed(0)}%`], ["Cash in stressed regime", (100 * d.params.stress_cash).toFixed(0) + "%"],
      ["AI sleeve volatility", fmt.pct(100 * d.now.vol_ai)], ["Momentum volatility", fmt.pct(100 * d.now.vol_mom)], ["Weights now", `AI ${(100 * d.now.ai).toFixed(1)}% · Mom ${(100 * d.now.mom).toFixed(1)}% · Cash ${(100 * d.now.cash).toFixed(1)}%`],
      ["Risk share now", `AI ${(100 * d.now.risk_share_ai).toFixed(0)}% · Mom ${(100 * d.now.risk_share_mom).toFixed(0)}%`], ["As of", d.now.asof]].map(([k, v]) => `<div><span>${k}</span><b>${esc(v)}</b></div>`).join("")}</div>
    <div class="callout" style="margin-top:10px"><span class="ai-dot">✦</span> ${esc(d.why)}</div></div>`;
  gauge("pg1", b.overall.score, `Portfolio risk · ${b.overall.level}`);
  gauge("pg2", ddNow, "Drawdown now", { range: [0, Math.max(10, Math.ceil(ddMax))], suffix: "%", fmt: ".1f" });
  gauge("pg3", b.meters["Drawdown risk"].score, "Drawdown risk · 3 months");
  gauge("pg4", uNow, "Capital utilisation", { suffix: "%", steps: [{ range: [0, 50], color: "rgba(245,158,11,.22)" }, { range: [50, 90], color: "rgba(34,197,94,.22)" }, { range: [90, 100], color: "rgba(239,68,68,.22)" }] });
  gauge("pg5", b.pnl_pct || 0, "Holdings P&L", { range: [-50, 50], suffix: "%", fmt: ".1f", color: (b.pnl_pct || 0) >= 0 ? C.green : C.red, steps: [{ range: [-50, 0], color: "rgba(239,68,68,.22)" }, { range: [0, 50], color: "rgba(34,197,94,.22)" }] });
  plot("pc-eq", [candleTrace(d.x, d.equity.dynamic, "Equity", { yaxis: "y" }, { width: 2.5 }),
    { x: d.x, y: d.dd_dynamic, name: "Drawdown", fill: "tozeroy", fillcolor: "#dc262622", line: { color: C.red, width: 1 }, yaxis: "y2" }],
    { grid: { rows: 2, columns: 1, roworder: "top to bottom" }, yaxis: { domain: [0.35, 1], tickprefix: "₹", type: "log" }, yaxis2: { domain: [0, 0.28], ticksuffix: "%" }, showlegend: false });
  plot("pc-ut", [{ x: u.x, y: u.ai, name: "AI sleeve", stackgroup: "a", line: { color: C.teal, width: .5 } }, { x: u.x, y: u.momentum, name: "Momentum", stackgroup: "a", line: { color: C.amber, width: .5 } }],
    { yaxis: { ticksuffix: "%", range: [0, 100] } });
  plot("pc-w", [line({ x: d.x, y: d.w_ai }, "AI intraday", C.teal), line({ x: d.x, y: d.w_mom }, "Momentum", C.amber), line({ x: d.x, y: d.w_cash }, "Cash", C.grey, { line: { color: C.grey, shape: "hv", width: 1.5 } })], { yaxis: { ticksuffix: "%" } });
  plot("pc-rp", [{ type: "bar", name: "Capital", x: ["AI intraday", "Momentum", "Cash"], y: [100 * d.now.ai, 100 * d.now.mom, 100 * d.now.cash], marker: { color: "#93c5fd" }, text: [d.now.ai, d.now.mom, d.now.cash].map(v => (100 * v).toFixed(0) + "%"), textposition: "outside" },
    { type: "bar", name: "Risk share", x: ["AI intraday", "Momentum", "Cash"], y: [100 * d.now.risk_share_ai, 100 * d.now.risk_share_mom, 0], marker: { color: C.teal }, text: [d.now.risk_share_ai, d.now.risk_share_mom, 0].map(v => (100 * v).toFixed(0) + "%"), textposition: "outside" }],
    { barmode: "group", yaxis: { ticksuffix: "%", range: [0, 80] }, hovermode: "closest" });
}
async function portfolioPage2() {
  const cur = sessionStorage.tab_portfolio || "main";
  if (cur === "opt") await portfolioPage(); else await portfolioMain();
  tabbed("portfolio", [["main", "Overview"], ["opt", "Optimiser & what-if"]], cur);
  aiStrip("portfolio");
}

/* ================================================================= PAPER TRADING: SIMULATOR */
const SIMDEF = { capital: 1000000, start: "2025-10-29", end: "2026-10-29", ai_pct: 50, mom_pct: 50, model: "Hybrid", picks: 8, universe: "all", sectors: [], symbols: [], top_n: 20, regime: "ma200", use_rl: true, slip_bps: 0, stop_dd_pct: null };
const MODELS = [["Hybrid", "Hybrid · LightGBM + MLP + LSTM"], ["LightGBM", "LightGBM"], ["MLP", "MLP (deep learning)"], ["LSTM", "LSTM (deep learning)"], ["XGBoost", "XGBoost"], ["RandomForest", "Random Forest"], ["LogReg", "Logistic Regression"]];
async function paperPage() {
  const cur = sessionStorage.tab_paper || "sim";
  if (cur === "replay") { await paper(); tabbed("paper", [["sim", "✦ Simulator"], ["replay", "Replay"]], cur); return; }
  const S = Object.assign({}, SIMDEF, JSON.parse(sessionStorage.simcfg || "{}"));
  const secs = await api("/api/advisor/sectors");
  const per = { "3M": 63, "6M": 126, "1Y": 252, "2Y": 504, All: 0 };
  view.innerHTML = `
  <div class="card sim"><h3><span>Paper trading simulator</span><span class="muted small">historical simulation · walk-forward AI scores · real NSE prices · modelled costs</span></h3>
    <div class="simgrid">
      <div class="simsec"><div class="simt"><i>1</i> Capital &amp; time frame</div>
        <div class="ctl"><label>Starting capital <b id="sv-cap"></b></label><input type="range" id="s-cap" min="1" max="100" step="1" value="${Math.round(S.capital / 1e5)}"></div>
        <div class="seg sm" id="s-per">${Object.keys(per).map(k => `<button data-v="${k}">${k}</button>`).join("")}</div>
        <div class="row" style="margin-top:8px"><input type="date" id="s-from" min="2023-01-02" max="2026-10-29" value="${S.start}"><span class="muted">→</span><input type="date" id="s-to" min="2023-01-02" max="2026-10-29" value="${S.end}"></div></div>
      <div class="simsec"><div class="simt"><i>2</i> Capital allocation</div>
        <div class="ctl"><label>AI intraday sleeve <b id="sv-ai"></b></label><input type="range" id="s-ai" min="0" max="100" step="5" value="${S.ai_pct}"></div>
        <div class="ctl"><label>Momentum sleeve <b id="sv-mo"></b></label><input type="range" id="s-mo" min="0" max="100" step="5" value="${S.mom_pct}"></div>
        <div class="abar" id="s-abar"></div></div>
      <div class="simsec"><div class="simt"><i>3</i> Symbols</div>
        <div class="seg sm" id="s-uni"><button data-v="all">All NIFTY 500</button><button data-v="sector">Sectors</button><button data-v="custom">My stocks</button></div>
        <div id="s-secs" class="secbox" hidden>${secs.map(s => `<label class="chk"><input type="checkbox" value="${esc(s.sector)}" ${S.sectors.includes(s.sector) ? "checked" : ""}> ${esc(s.sector)} <span class="muted">${s.n}</span></label>`).join("")}</div>
        <div id="s-cust" hidden><div class="chips" id="s-chips"></div><div class="lvq"><input type="text" id="s-sym" placeholder="Add a stock - type to search" autocomplete="off"><div id="s-res" class="lvres" hidden></div></div>
          <div class="row" style="margin-top:6px"><button class="btn sm" id="s-wl">Use my watchlist</button><button class="btn sm" id="s-clr">Clear</button></div></div></div>
      <div class="simsec"><div class="simt"><i>4</i> AI model &amp; picks</div>
        <div class="ctl"><label>Model</label><select id="s-model">${MODELS.map(([v, l]) => `<option value="${v}" ${v === S.model ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="ctl"><label>AI picks per day <b id="sv-pk"></b></label><input type="range" id="s-pk" min="1" max="20" value="${S.picks}"></div>
        <div class="ctl"><label>Momentum stocks held <b id="sv-tn"></b></label><input type="range" id="s-tn" min="5" max="40" step="5" value="${S.top_n}"></div>
        <label class="switch"><input type="checkbox" id="s-rl" ${S.use_rl ? "checked" : ""}><span></span>RL position sizing</label></div>
      <div class="simsec"><div class="simt"><i>5</i> Risk &amp; costs</div>
        <div class="ctl"><label>Market regime filter</label><select id="s-reg">${[["ma200", "200-day MA"], ["jump", "Statistical Jump Model"], ["hmm", "Hidden Markov Model"], ["none", "None"]].map(([v, l]) => `<option value="${v}" ${v === S.regime ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="ctl"><label>Drawdown stop</label><select id="s-dd">${[["", "Off"], ["5", "−5% → pause 10 days"], ["10", "−10% → pause 10 days"], ["15", "−15% → pause 10 days"], ["20", "−20% → pause 10 days"]].map(([v, l]) => `<option value="${v}" ${String(S.stop_dd_pct || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
        <div class="ctl"><label>Extra slippage per side <b id="sv-sl"></b></label><input type="range" id="s-sl" min="0" max="30" value="${S.slip_bps}"></div></div>
    </div>
    <div class="simgo"><span class="muted small" id="s-sum"></span><button class="btn pri big" id="s-run">▶ Run simulation</button></div></div>
  <div id="s-out"></div>`;
  let uni = S.universe, syms = S.symbols.slice();
  const lab = () => {
    $("#sv-cap").textContent = fmt.inr(+$("#s-cap").value * 1e5);
    let a = +$("#s-ai").value, mo = +$("#s-mo").value;
    if (a + mo > 100) { if (document.activeElement.id === "s-ai") { mo = 100 - a; $("#s-mo").value = mo; } else { a = 100 - mo; $("#s-ai").value = a; } }
    $("#sv-ai").textContent = a + "%"; $("#sv-mo").textContent = mo + "%";
    $("#s-abar").innerHTML = `<i style="flex:${a};background:${C.teal}">${a ? "AI " + a + "%" : ""}</i><i style="flex:${mo};background:${C.amber}">${mo ? "Mom " + mo + "%" : ""}</i><i style="flex:${100 - a - mo};background:#cbd5e1;color:#334155">${100 - a - mo ? "Cash " + (100 - a - mo) + "%" : ""}</i>`;
    $("#sv-pk").textContent = $("#s-pk").value; $("#sv-tn").textContent = $("#s-tn").value; $("#sv-sl").textContent = $("#s-sl").value + " bps";
    $$("#s-uni button").forEach(b => b.classList.toggle("on", b.dataset.v === uni));
    $("#s-secs").hidden = uni !== "sector"; $("#s-cust").hidden = uni !== "custom";
    $("#s-chips").innerHTML = syms.map(s => `<span class="chip">${symLogo(s, 18)}${esc(s)}<button data-rm="${esc(s)}">✕</button></span>`).join("") || `<span class="muted small">No stocks yet</span>`;
    $$("#s-chips [data-rm]").forEach(b => b.onclick = () => { syms = syms.filter(x => x !== b.dataset.rm); lab(); });
    const nsec = $$("#s-secs input:checked").length;
    $("#s-sum").textContent = `${fmt.inr(+$("#s-cap").value * 1e5)} · ${$("#s-from").value} → ${$("#s-to").value} · ${uni === "all" ? "all NIFTY 500 stocks" : uni === "sector" ? nsec + " sector(s)" : syms.length + " stock(s)"} · ${$("#s-model").selectedOptions[0].text}`;
  };
  $$(".sim input, .sim select").forEach(i => i.addEventListener("input", lab));
  $$("#s-uni button").forEach(b => b.onclick = () => { uni = b.dataset.v; lab(); });
  $$("#s-per button").forEach(b => b.onclick = () => {
    $$("#s-per button").forEach(x => x.classList.toggle("on", x === b));
    const k = per[b.dataset.v]; $("#s-to").value = "2026-10-29";
    $("#s-from").value = k ? new Date(Date.parse("2026-10-29") - k * 1.45 * 864e5).toISOString().slice(0, 10) : "2023-01-02"; lab();
  });
  let sT3 = null;
  $("#s-sym").oninput = () => { clearTimeout(sT3); sT3 = setTimeout(async () => {
    const q = $("#s-sym").value.trim(); if (!q) { $("#s-res").hidden = true; return; }
    const r = await api(`/api/mkt/search?q=${encodeURIComponent(q)}`);
    $("#s-res").innerHTML = r.map(x => `<div class="wr" data-s="${esc(x.symbol)}">${symCell(x.symbol, x.company)}</div>`).join("") || `<div class="hint" style="padding:8px">No match</div>`; $("#s-res").hidden = false;
    $$("#s-res .wr").forEach(w => w.onclick = () => { if (!syms.includes(w.dataset.s)) syms.push(w.dataset.s); $("#s-sym").value = ""; $("#s-res").hidden = true; lab(); });
  }, 140); };
  $("#s-wl").onclick = () => { syms = [...new Set(syms.concat(curList()?.symbols || []))]; lab(); };
  $("#s-clr").onclick = () => { syms = []; lab(); };
  const cfg = () => ({ capital: +$("#s-cap").value * 1e5, start: $("#s-from").value, end: $("#s-to").value, ai_pct: +$("#s-ai").value, mom_pct: +$("#s-mo").value, model: $("#s-model").value,
    picks: +$("#s-pk").value, universe: uni, sectors: $$("#s-secs input:checked").map(i => i.value), symbols: syms, top_n: +$("#s-tn").value, regime: $("#s-reg").value,
    use_rl: $("#s-rl").checked, slip_bps: +$("#s-sl").value, stop_dd_pct: $("#s-dd").value ? +$("#s-dd").value : null });
  const go = async () => {
    const c = cfg(); sessionStorage.simcfg = JSON.stringify(c);
    const btn = $("#s-run"); btn.disabled = true; btn.textContent = "Simulating…";
    $("#s-out").innerHTML = `<div class="loader">Replaying ${c.start} → ${c.end} with the ${c.model} model…</div>`;
    try { simRender(await post("/api/advisor/simulate", c)); } catch (e) { $("#s-out").innerHTML = `<div class="card neg">${esc(e.message)}</div>`; }
    finally { btn.disabled = false; btn.textContent = "▶ Run simulation"; }
  };
  $("#s-run").onclick = go;
  lab();
  tabbed("paper", [["sim", "✦ Simulator"], ["replay", "Replay"]], cur);
  go();
}
function simRender(r) {
  const m = r.metrics, bm = r.bench_metrics, t = r.trade_stats, cap = r.config.capital, N = r.x.length;
  $("#s-out").innerHTML = `
  <div class="grid g6" style="margin-top:16px">${kpi("Final value", inr2(r.equity[N - 1]), `from ${inr2(cap)}`, true)}${kpi("Total return", `<span class="${cls(m["ROI_%"])}">${fmt.spct(m["ROI_%"], 1)}</span>`, `benchmark ${fmt.spct(bm["ROI_%"], 1)}`)}
    ${kpi("CAGR", fmt.pct(m["CAGR_%"]), `Sharpe ${n(m.Sharpe)} · Sortino ${n(m.Sortino)}`)}${kpi("Max drawdown", `<span class="neg">${fmt.pct(m["MaxDD_%"])}</span>`, `benchmark ${fmt.pct(bm["MaxDD_%"])}`)}
    ${kpi("AI trades", (t.n || 0).toLocaleString("en-IN"), t.n ? `win ${fmt.pct(t.win_pct)} · PF ${n(t.pf)}` : "AI sleeve off")}${kpi("Winning days", fmt.pct(m["WinDays_%"]), `${N} sessions${r.paused_days ? ` · ${r.paused_days} paused` : ""}`)}</div>
  <div class="card ai-review" style="margin-top:16px"><h3><span><span class="ai-dot">✦</span> Lakshmi AI review</span>${basis("SIMULATED")}</h3>
    <ul>${r.review.map(x => `<li>${esc(x)}</li>`).join("")}</ul>${r.suggestions.length ? `<div class="sugg">${r.suggestions.map(x => `<div><b>➜</b> ${esc(x)}</div>`).join("")}</div>` : ""}</div>
  <div class="card" style="margin-top:16px"><h3><span>Equity curve</span><span class="row"><button class="btn" id="sr-play">▶ Animate</button></span></h3><div id="sr-eq" class="chart lg"></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Monthly returns</h3><div id="sr-hm" class="chart sm"></div></div>
    <div class="card"><h3>Performance by market regime</h3>${table([["Regime", x => `<span class="rg rg-${x.regime.split(" ")[0].toLowerCase()}">${esc(x.regime)}</span>`], ["Days", x => x.days],
      ["Simulation", x => x.Simulation ? `<span class="${cls(x.Simulation.ann_pct)}">${fmt.spct(x.Simulation.ann_pct, 0)}/yr</span>` : "–"], ["Sharpe", x => x.Simulation ? n(x.Simulation.sharpe, 1) : "–"],
      ["Benchmark", x => x.Benchmark ? `<span class="${cls(x.Benchmark.ann_pct)}">${fmt.spct(x.Benchmark.ann_pct, 0)}/yr</span>` : "–"]], r.regimes.rows)}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Biggest contributors</h3><div id="sr-ct" class="chart"></div></div>
    <div class="card"><h3>P&amp;L split</h3><div id="sr-sp" class="chart"></div></div></div>
  <div class="card" style="margin-top:16px"><h3><span>AI model picks <span class="muted small">${r.n_trades.toLocaleString("en-IN")} trades${r.n_trades > r.trades.length ? ` · latest ${r.trades.length} shown` : ""}</span></span>
      <input type="text" id="sr-f" placeholder="Filter symbol" style="width:160px"></h3><div id="sr-tr"></div></div>
  <div class="card" style="margin-top:16px"><h3>Momentum rebalance orders <span class="muted small">${r.mom_orders.length} shown</span></h3>${table([["Date", x => x.date], ["Stock", x => symCell(x.symbol)],
      ["Side", x => `<span class="achip ac-${x.side === "BUY" ? "g" : "r"}">${x.side}</span>`], ["Change", x => fmt.spct(x.change_pct, 1)], ["Weight after", x => fmt.pct(x.weight_pct, 1)]], r.mom_orders, { h: 380 })}</div>
  <div class="hint">${esc(r.basis)} ${esc(r.note)}</div>`;
  const draw = upto => plot("sr-eq", [
    candleTrace(r.x.slice(0, upto), r.equity.slice(0, upto), "Simulation", { yaxis: "y" }),
    { x: r.x.slice(0, upto), y: r.bench.slice(0, upto), name: "Benchmark (equal-weight universe)", line: { color: C.grey, dash: "dash", width: 2 }, yaxis: "y" },
    ...(r.ai_equity ? [{ x: r.x.slice(0, upto), y: r.ai_equity.slice(0, upto), name: "AI sleeve capital", line: { color: C.blue, width: 1, dash: "dot" }, yaxis: "y" }] : []),
    ...(r.mom_equity ? [{ x: r.x.slice(0, upto), y: r.mom_equity.slice(0, upto), name: "Momentum capital", line: { color: C.amber, width: 1, dash: "dot" }, yaxis: "y" }] : []),
    { x: r.x.slice(0, upto), y: r.dd.slice(0, upto), name: "Drawdown", fill: "tozeroy", fillcolor: "#dc262622", line: { color: C.red, width: 1 }, yaxis: "y2", showlegend: false }],
    { grid: { rows: 2, columns: 1, roworder: "top to bottom" }, yaxis: { domain: [0.3, 1], tickprefix: "₹" }, yaxis2: { domain: [0, 0.22], ticksuffix: "%" }, xaxis: { range: [r.x[0], r.x[N - 1]] }, datarevision: upto });
  draw(N);
  let anim = null;
  $("#sr-play").onclick = () => {
    if (anim) { cancelAnimationFrame(anim); anim = null; draw(N); $("#sr-play").textContent = "▶ Animate"; return; }
    let k = 2; $("#sr-play").textContent = "⏸ Stop";
    const step = () => { k = Math.min(N, k + Math.ceil(N / 120)); draw(k); if (k < N && $("#sr-eq")) anim = requestAnimationFrame(step); else { anim = null; if ($("#sr-play")) $("#sr-play").textContent = "▶ Animate"; } };
    anim = requestAnimationFrame(step);
  };
  cleanup = () => { if (anim) cancelAnimationFrame(anim); };
  heat("sr-hm", r.monthly);
  const ct = r.top.concat(r.bottom.filter(b => !r.top.find(t2 => t2.symbol === b.symbol))).sort((a, b) => a.pnl - b.pnl);
  plot("sr-ct", [{ type: "bar", orientation: "h", y: ct.map(c => c.symbol), x: ct.map(c => c.pnl), marker: { color: ct.map(c => c.pnl >= 0 ? C.green : C.red) }, text: ct.map(c => inr2(c.pnl)), textposition: "outside" }],
    { margin: { l: 100, r: 60, t: 10, b: 30 }, xaxis: { tickprefix: "₹" }, hovermode: "closest", showlegend: false });
  plot("sr-sp", [{ type: "pie", hole: .6, labels: ["AI intraday", "Momentum"], values: [Math.max(0, r.pnl_split.ai), Math.max(0, r.pnl_split.momentum)], marker: { colors: [C.teal, C.amber] }, textinfo: "label+percent" }],
    { showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 }, annotations: [{ text: inr2(r.pnl_split.ai + r.pnl_split.momentum), showarrow: false, font: { size: 15, color: "#0f1b33" } }] });
  const trs = () => {
    const f = $("#sr-f").value.trim().toUpperCase();
    const rows = r.trades.filter(x => !f || x.symbol.includes(f)).slice(0, 300);
    $("#sr-tr").innerHTML = table([["Date", x => x.date], ["Stock", x => symCell(x.symbol)], ["Type", x => `<span class="achip ac-b">${esc(x.side)}</span>`], ["Qty", x => x.qty.toLocaleString("en-IN")],
      ["Entry", x => px(x.entry)], ["Net result", x => `<span class="${cls(x.net_pct)}">${fmt.spct(x.net_pct)}</span>`], ["P&L", x => `<span class="${cls(x.pnl)}">${inr2(x.pnl)}</span>`], ["", x => `<button class="b-ic ai-btn" data-ai="${esc(x.symbol)}">✦</button>`]], rows, { h: 420 });
  };
  $("#sr-f").oninput = trs; trs();
}

/* ================================================================= BACKTEST LAB (regimes + AI optimiser) */
const RGC = { "Bull trend": "#16a34a14", "Sideways": "#94a3b818", "Bear trend": "#dc262614", "High volatility": "#d9770620" };
async function labPage() {
  view.innerHTML = `
  <div class="card"><h3>Strategy parameters</h3>
    <div class="row" style="align-items:flex-end">
      <div class="ctl"><label>Capital to AI sleeve <b id="v_alloc">50%</b></label><input type="range" id="alloc" min="0" max="1" step="0.1" value="0.5"></div>
      <div class="ctl"><label>AI scoring model</label><select id="model">${MODELS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select></div>
      <div class="ctl"><label>Extra slippage per side <b id="v_slip">0 bps</b></label><input type="range" id="slip" min="0" max="30" step="1" value="0"></div>
      <div class="ctl"><label>Momentum stocks held <b id="v_topn">20</b></label><input type="range" id="topn" min="10" max="40" step="5" value="20"></div>
      <div class="ctl"><label>Momentum regime filter</label><select id="regime"><option value="ma200">200-day MA</option><option value="jump">Statistical Jump Model</option><option value="hmm">Hidden Markov Model</option><option value="none">None</option></select></div>
      <label class="switch"><input type="checkbox" id="rl" checked><span></span>RL sizing (DQN)</label>
      <button class="btn pri" id="go">Run backtest</button><button class="btn ai-btn" id="opt">✦ AI optimise</button>
    </div><div class="hint">Walk-forward predictions on unseen data (2023 → Oct 2026), transaction costs, no leverage. Results are split by market regime so you can see how the strategy behaves in bull, bear, sideways and volatile markets.</div></div>
  <div id="optbox"></div><div id="res"></div>`;
  [["alloc", v => `${Math.round(v * 100)}%`], ["slip", v => `${v} bps`], ["topn", v => v]].forEach(([k, f]) => $(`#${k}`).oninput = e => $(`#v_${k}`).textContent = f(e.target.value));
  const go = async () => {
    const b = $("#go"); b.disabled = true; b.textContent = "Running…";
    const q = { alloc: +$("#alloc").value, model: $("#model").value, use_rl: $("#rl").checked, slip_bps: +$("#slip").value, top_n: +$("#topn").value, regime: $("#regime").value };
    try {
      const r = await post("/api/backtest", q), m = r.metrics, last = window.__lastRun, G = r.regimes;
      const delta = (k, d = 1) => last ? `<span class="${cls(m[k] - last.metrics[k])}">${(m[k] - last.metrics[k] >= 0 ? "▲" : "▼")} ${Math.abs(m[k] - last.metrics[k]).toFixed(d)} vs previous</span>` : `run in ${r.runtime_ms.toFixed(0)} ms`;
      const okRows = G.rows.filter(x => x["This run"]);
      const bestR = okRows.slice().sort((a, b2) => (b2["This run"].sharpe || 0) - (a["This run"].sharpe || 0))[0], worstR = okRows.slice().sort((a, b2) => (a["This run"].sharpe || 0) - (b2["This run"].sharpe || 0))[0];
      const bear = G.rows.find(x => x.regime === "Bear trend");
      const notes = [`Strongest in <b>${esc(bestR.regime)}</b> markets (Sharpe ${n(bestR["This run"].sharpe, 1)}, ${fmt.spct(bestR["This run"].ann_pct, 0)}/yr); weakest in <b>${esc(worstR.regime)}</b> (Sharpe ${n(worstR["This run"].sharpe, 1)}, worst day ${fmt.pct(worstR["This run"].worst_day_pct, 1)}).`,
        bear && bear["This run"] && bear["NIFTY 500"] ? `In bear trends this run made ${fmt.spct(bear["This run"].ann_pct, 0)}/yr while NIFTY 500 made ${fmt.spct(bear["NIFTY 500"].ann_pct, 0)}/yr.` : "",
        `Market regime today: <b>${esc(G.current)}</b>.`, q.slip_bps >= 10 ? `With ${q.slip_bps} bps extra slippage the AI sleeve's thin edge shrinks fast - execution quality matters.` : "",
        `Reduce size when <b>${esc(worstR.regime)}</b> begins, or run <b>✦ AI optimise</b> to search better settings.`].filter(Boolean);
      $("#res").innerHTML = `
      <div class="grid g6" style="margin-top:16px">
        ${kpi("CAGR", fmt.pct(m["CAGR_%"]), delta("CAGR_%"), true)}${kpi("Sharpe", m.Sharpe.toFixed(2), delta("Sharpe", 2))}${kpi("Max drawdown", fmt.pct(m["MaxDD_%"]), delta("MaxDD_%"))}
        ${kpi("Sortino", m.Sortino.toFixed(2), "")}${kpi("Net profit", fmt.inr(m.NetProfit_Rs), "on ₹10 lakh")}${kpi("AI trades", r.trades.n.toLocaleString(), `win ${fmt.pct(r.trades.win)} · PF ${r.trades.pf.toFixed(2)}`)}</div>
      <div class="card ai-review" style="margin-top:16px"><h3><span><span class="ai-dot">✦</span> Lakshmi AI on this run</span></h3><ul>${notes.map(x => `<li>${x}</li>`).join("")}</ul></div>
      <div class="card" style="margin-top:16px"><h3><span>Equity across market regimes</span><span class="rglegend">${Object.keys(RGC).map(k => `<span class="rg rg-${k.split(" ")[0].toLowerCase()}">${k}</span>`).join("")}</span></h3><div id="leq" class="chart lg"></div></div>
      <div class="grid g2" style="margin-top:16px">
        <div class="card"><h3>Annual return by regime</h3><div id="lrg" class="chart"></div></div>
        <div class="card"><h3>Regime scorecard</h3>${table([["Regime", x => `<span class="rg rg-${x.regime.split(" ")[0].toLowerCase()}">${esc(x.regime)}</span>`], ["Days", x => `${x.days} (${x.share_pct.toFixed(0)}%)`],
          ...["This run", "AI sleeve", "Momentum", "NIFTY 500"].map(k => [k, x => x[k] ? `<span class="${cls(x[k].ann_pct)}">${fmt.spct(x[k].ann_pct, 0)}</span> <span class="muted small">S ${n(x[k].sharpe, 1)}</span>` : "–"])], G.rows)}
          <div class="hint">${esc(G.rule)}</div></div></div>
      <div class="grid g2" style="margin-top:16px"><div class="card"><h3>Drawdown</h3><div id="ldd" class="chart sm"></div></div>
        <div class="card"><h3>Monthly returns heatmap</h3><div id="lhm" class="chart sm"></div></div></div>`;
      const shapes = G.segments.filter(s => s.regime !== "Sideways").map(s => ({ type: "rect", xref: "x", yref: "paper", x0: s.from, x1: s.to, y0: 0, y1: 1, fillcolor: RGC[s.regime], line: { width: 0 }, layer: "below" }));
      const tr = [candleTrace(r.equity.total.x, r.equity.total.y, "This run"), line(r.equity.bench, "NIFTY 500", C.grey, { line: { color: C.grey, dash: "dot" } })];
      if (last) tr.push(line(last.equity.total, "Previous run", C.violet, { line: { color: C.violet, dash: "dash", width: 2 } }));
      plot("leq", tr, { yaxis: { type: "log", tickprefix: "₹" }, shapes });
      const ks = ["This run", "AI sleeve", "Momentum", "NIFTY 500"], kc = [C.teal, C.blue, C.amber, C.grey];
      plot("lrg", ks.map((k, i) => ({ type: "bar", name: k, x: G.rows.map(x => x.regime), y: G.rows.map(x => x[k] ? x[k].ann_pct : null), marker: { color: kc[i] } })), { barmode: "group", yaxis: { ticksuffix: "%" }, hovermode: "closest" });
      plot("ldd", [line(r.dd, "Drawdown %", C.red, { fill: "tozeroy", fillcolor: "#dc262622" })], { yaxis: { ticksuffix: "%" }, showlegend: false, shapes });
      heat("lhm", r.monthly);
      window.__lastRun = r;
    } catch (e) { toast(e.message); } finally { b.disabled = false; b.textContent = "Run backtest"; }
  };
  $("#go").onclick = go;
  $("#opt").onclick = e => busy(e.target, async () => {
    $("#optbox").innerHTML = `<div class="card" style="margin-top:16px"><div class="loader">Lakshmi AI is testing allocation × momentum size × regime filter combinations…</div></div>`;
    const o = await post("/api/advisor/optimise", { model: $("#model").value, use_rl: $("#rl").checked, slip_bps: +$("#slip").value });
    const RN = { ma200: "200-day MA", jump: "Jump Model", hmm: "HMM", none: "None" };
    $("#optbox").innerHTML = `<div class="card ai-review" style="margin-top:16px"><h3><span><span class="ai-dot">✦</span> AI optimiser · ${o.n_tested} settings tested</span><span class="muted small">objective: ${esc(o.objective)}</span></h3>
      ${table([["#", (x) => o.top.indexOf(x) + 1], ["AI capital", x => fmt.pct(100 * x.alloc, 0)], ["Momentum stocks", x => x.top_n], ["Regime filter", x => RN[x.regime]], ["CAGR", x => fmt.pct(x.cagr)], ["Sharpe", x => `<b>${n(x.sharpe)}</b>`],
        ["Max DD", x => `<span class="neg">${fmt.pct(x.maxdd)}</span>`], ["Calmar", x => n(x.calmar, 1)], ["", x => `<button class="btn" data-apply='${JSON.stringify({ a: x.alloc, t: x.top_n, r: x.regime })}'>Apply &amp; run</button>`]], o.top)}
      <div class="hint">${esc(o.note)}</div></div>`;
    $$("[data-apply]").forEach(bt => bt.onclick = () => { const v = JSON.parse(bt.dataset.apply); $("#alloc").value = v.a; $("#topn").value = v.t; $("#regime").value = v.r;
      $("#v_alloc").textContent = Math.round(v.a * 100) + "%"; $("#v_topn").textContent = v.t; go(); });
  });
  go();
  aiStrip("lab");
}

/* ================================================================= wire pages */
Object.assign(ROUTES, {
  live: ["Live AI Signals", livePage], ai: ["AI Intelligence", aiIntelPage], overview: ["Strategy Overview", overviewPage],
  portfolio: ["Portfolio Analytics", portfolioPage2], paper: ["Paper Trading", paperPage], lab: ["Backtest Lab", labPage],
});
(() => {
  const wrap = (k, page, after) => { const f = ROUTES[k][1]; ROUTES[k][1] = async () => { await f(); aiStrip(page, after ? after() : null); }; };
  wrap("dashboard", "home", () => view.firstElementChild);
  wrap("holdings", "holdings");
  wrap("risk", "risk");
})();
