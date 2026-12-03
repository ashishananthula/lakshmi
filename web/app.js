/* Lakshmi Terminal - single-page app over the AstraQuant API */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const view = $("#view");
/* auth: short-lived access token kept in memory only; the refresh token is an httpOnly cookie */
const AUTH = { token: null, user: null };
/* single-flight: several API calls that find the token expired share ONE refresh (two parallel refreshes would
   present the same rotating cookie twice, which the server treats as token reuse and signs the session out) */
let _refreshing = null;
function refreshToken() {
  if (!_refreshing) _refreshing = (async () => {
    try {
      const r = await fetch("/api/auth/refresh", { method: "POST", credentials: "same-origin" });
      if (!r.ok) return false;
      const j = await r.json(); AUTH.token = j.access_token; AUTH.user = j.user; AUTH.noLogin = !!j.no_login;
      if (AUTH.noLogin) { try { delete sessionStorage.mustChange; delete sessionStorage.locked; } catch (e) { } }
      return true;
    } catch (e) { return false; } finally { setTimeout(() => { _refreshing = null; }, 0); }
  })();
  return _refreshing;
}
/* report client-side errors to the server log (message + where), so page failures can be diagnosed */
function reportError(where, e) {
  try {
    const body = JSON.stringify({ where: String(where).slice(0, 80), message: String(e && e.message || e).slice(0, 400), stack: String(e && e.stack || "").slice(0, 1500), page: location.hash.slice(0, 120) });
    fetch("/api/system/client_error", { method: "POST", headers: Object.assign({ "Content-Type": "application/json" }, AUTH.token ? { Authorization: "Bearer " + AUTH.token } : {}), body }).catch(() => { });
  } catch (x) { }
}
window.addEventListener("error", e => reportError("window.onerror", e.error || e.message));
window.addEventListener("unhandledrejection", e => reportError("unhandledrejection", e.reason));
const api = async (p, opt = {}, retry = true) => {
  opt.headers = Object.assign({}, opt.headers || {}, AUTH.token ? { Authorization: "Bearer " + AUTH.token } : {});
  const r = await fetch(p, opt);
  if (r.status === 401 && retry) { if (await refreshToken()) return api(p, opt, false); showLogin(); throw new Error("Signed out"); }
  if (!r.ok) { let m = await r.text(); try { m = JSON.parse(m).message || m; } catch (e) { } throw new Error(m); }
  return r.json();
};
const can = perm => !!(AUTH.user && AUTH.user.permissions.includes(perm));
const post = (p, body) => api(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const C = { teal: "#2563eb", blue: "#0ea5e9", amber: "#d97706", red: "#dc2626", green: "#16a34a", violet: "#7c3aed", grey: "#94a3b8", muted: "#6b7a93" };
const fmt = {
  pct: (v, d = 1) => v == null ? "–" : `${v.toFixed(d)}%`,
  spct: (v, d = 2) => v == null ? "–" : `${v >= 0 ? "+" : ""}${v.toFixed(d)}%`,
  num: (v, d = 2) => v == null ? "–" : v.toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d }),
  inr: v => v == null ? "–" : (Math.abs(v) >= 1e7 ? `₹${(v / 1e7).toFixed(2)} Cr` : Math.abs(v) >= 1e5 ? `₹${(v / 1e5).toFixed(2)} L` : `₹${Math.round(v).toLocaleString("en-IN")}`),
  us: v => v == null ? "–" : v >= 1000 ? `${(v / 1000).toFixed(2)} ms` : `${v.toFixed(1)} µs`,
};
const cls = v => v == null ? "" : v >= 0 ? "pos" : "neg";
/* symbol logo: round monogram tinted per symbol (shown before every symbol name) */
const LOGO_BG = ["#2563eb", "#7c3aed", "#0891b2", "#059669", "#d97706", "#dc2626", "#db2777", "#4f46e5", "#0d9488", "#ea580c", "#65a30d", "#9333ea"];
const _he = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
/* real logos: web/logos/index.json = {"base": "/static/logos/", "ext": ".png", "symbols": [...]} (or "all": true); initials show when a logo is missing */
const LOGOS = { base: null, ext: ".png", all: false, set: new Set() };
document.addEventListener("error", e => { const t = e.target; if (t && t.tagName === "IMG" && t.parentElement && t.parentElement.classList.contains("slogo")) t.remove(); }, true);
async function loadLogos() {
  try { const r = await fetch("/static/logos/index.json"); if (!r.ok) return; const j = await r.json();
    LOGOS.base = j.base || "/static/logos/"; LOGOS.ext = j.ext || ".png"; LOGOS.all = !!j.all; LOGOS.set = new Set(j.symbols || []); } catch (e) { }
}
function symLogo(s, sz = 26) {
  s = String(s || "?").toUpperCase(); let h = 7; for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const t = s.replace(/[^A-Z0-9]/g, "").slice(0, 2) || "?";
  const img = LOGOS.base && (LOGOS.all || LOGOS.set.has(s)) ? `<img src="${_he(LOGOS.base + encodeURIComponent(s) + LOGOS.ext)}" alt="" loading="lazy">` : "";
  return `<i class="slogo" style="--c:${LOGO_BG[h % LOGO_BG.length]};width:${sz}px;height:${sz}px;font-size:${Math.round(sz * 0.38)}px" aria-hidden="true">${_he(t)}${img}</i>`;
}
const symCell = (s, sub) => `<span class="symc">${symLogo(s)}<span class="symt"><b>${_he(s)}</b>${sub ? `<small>${_he(sub)}</small>` : ""}</span></span>`;
const toast = (m) => { const t = $("#toast"); t.textContent = m; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2200); };
let META = {};

/* ---------- plotly helpers ---------- */
const BASE = {
  paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { color: "#334155", size: 11, family: "Segoe UI Variable Text, Segoe UI, system-ui" },
  margin: { l: 50, r: 16, t: 10, b: 36 }, hovermode: "x unified", hoverlabel: { bgcolor: "#ffffff", bordercolor: "#2563eb", font: { color: "#0f1b33" } },
  xaxis: { gridcolor: "#e8edf5", zeroline: false, linecolor: "#e3e8f2" }, yaxis: { gridcolor: "#e8edf5", zeroline: false, linecolor: "#e3e8f2" },
  legend: { orientation: "h", y: 1.08, x: 0, bgcolor: "rgba(0,0,0,0)" },
};
const merge = (a, b) => { const o = JSON.parse(JSON.stringify(a)); for (const k in b) o[k] = (typeof b[k] === "object" && !Array.isArray(b[k]) && o[k]) ? Object.assign(o[k], b[k]) : b[k]; return o; };
/* theme-aware chart colours: read from CSS variables so the same code serves every theme / mode */
const cssv = (k, d) => (getComputedStyle(document.body).getPropertyValue(k) || "").trim() || d;
const TH = () => ({ text: cssv("--ch-text", "#334155"), grid: cssv("--ch-grid", "#e8edf5"), bg: cssv("--ch-bg", "#ffffff"), strong: cssv("--ch-strong", "#0f1b33"), soft: cssv("--ch-soft", "#f1f5f9") });
const isTeal = () => document.body.classList.contains("teal");
const plot = (id, data, layout = {}, cfg = {}) => {
  const L = merge(BASE, layout), t = TH();
  L.font.color = t.text; L.hoverlabel = Object.assign(L.hoverlabel || {}, { bgcolor: t.bg, font: { color: t.strong } });
  const candles = data.some(d => d.type === "candlestick");
  for (const k in L) if (/^[xy]axis/.test(k) && L[k] && typeof L[k] === "object") { L[k].gridcolor = t.grid; L[k].linecolor = t.grid; if (L[k].rangeslider) L[k].rangeslider.bgcolor = t.soft; }
  if (candles) { L.xaxis = L.xaxis || {}; if (!L.xaxis.rangeslider) L.xaxis.rangeslider = { visible: false }; }
  (L.annotations || []).forEach(a => { if (a.font) a.font.color = t.strong; });
  data.forEach(d => { if (d.type === "indicator") { if (d.number && d.number.font) d.number.font.color = t.strong; if (d.gauge) d.gauge.bgcolor = t.soft; } });
  return Plotly.react(id, data, L, Object.assign({ displayModeBar: false, responsive: true }, cfg));
};
/* equity / index series as green-red candles (teal theme); the default theme keeps its line */
function candleTrace(x, y, name, extra = {}, lineStyle = {}) {
  if (!isTeal()) return Object.assign({ x, y, name, type: "scatter", mode: "lines", line: Object.assign({ color: C.teal, width: 3 }, lineStyle) }, extra);
  const n = y.length, k = Math.max(1, Math.ceil(n / 170)), X = [], O = [], H = [], Lo = [], Cl = [];
  for (let i = 0; i < n; i += k) { const seg = y.slice(i, Math.min(n, i + k)), o = i ? y[i - 1] : seg[0];
    X.push(x[Math.min(n - 1, i + k - 1)]); O.push(o); Cl.push(seg[seg.length - 1]); H.push(Math.max(o, ...seg)); Lo.push(Math.min(o, ...seg)); }
  return Object.assign({ type: "candlestick", x: X, open: O, high: H, low: Lo, close: Cl, name, increasing: { line: { color: "#16a34a", width: 1 }, fillcolor: "#16a34a" }, decreasing: { line: { color: "#dc2626", width: 1 }, fillcolor: "#dc2626" } }, extra);
}
const line = (s, name, color, extra = {}) => Object.assign({ x: s.x, y: s.y, name, type: "scatter", mode: "lines", line: { color, width: 2 } }, extra);

/* ---------- shell ---------- */
setInterval(() => { $("#clock").textContent = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) + " IST"; }, 1000);
const ROUTES = { dashboard: ["Dashboard", dashboard], live: ["Live AI Signals", live], paper: ["Paper Trading", paper], lab: ["Backtest Lab", lab],
  models: ["Model Zoo · ML / DL / RL", models], risk: ["Risk Monitor", risk] };
let cleanup = null;
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  const r = (location.hash.replace("#/", "") || "dashboard").split("?")[0];
  const [title, fn] = ROUTES[r] || ROUTES.dashboard;
  $("#crumb").textContent = title;
  $$("#nav a").forEach(a => a.classList.toggle("on", a.dataset.r === r));
  view.innerHTML = `<div class="loader">Loading ${title}…</div>`;
  try { await fn(); } catch (e) {
    console.error(e); reportError("route:" + r, e);
    if (e && e.message === "Signed out") return;
    view.innerHTML = `<div class="card"><h3>This page could not load</h3><div class="neg" style="margin-bottom:10px">${_he(e && e.message || e)}</div>
      <button class="btn pri" id="rt-retry" type="button">Try again</button> <span class="muted small">The error has been logged.</span></div>`;
    const b = document.getElementById("rt-retry"); if (b) b.onclick = route;
  }
}
window.addEventListener("hashchange", route);
document.addEventListener("click", e => {
  const g = e.target.closest("[data-go]"); if (g) location.hash = "#/" + g.dataset.go;
  const s = e.target.closest("[data-sym]"); if (s) sessionStorage.sym = s.dataset.sym;
});
async function boot() {
  await loadLogos();
  META = await api("/api/meta"); $("#cap-pill").textContent = `Capital ${fmt.inr(META.capital)}`;
  if (window.onSignedIn) onSignedIn();
  route();
}
(async () => { if (await refreshToken()) boot(); else showLogin(); })();

const kpi = (label, value, sub = "", hl = false) => `<div class="card kpi ${hl ? "hl" : ""}"><div class="l">${label}</div><div class="v">${value}</div><div class="s">${sub}</div></div>`;
function countUp(el, to, f, ms = 900) { const t0 = performance.now(); const step = t => { const k = Math.min(1, (t - t0) / ms); el.textContent = f(to * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); }
function sortable(tbl, rows, cols, render) {
  let key = null, asc = false;
  const draw = () => { tbl.querySelector("tbody").innerHTML = rows.map(render).join(""); };
  tbl.querySelectorAll("th.sort").forEach(th => th.onclick = () => {
    const k = th.dataset.k; asc = key === k ? !asc : false; key = k;
    rows.sort((a, b) => ((a[k] ?? -1e18) > (b[k] ?? -1e18) ? 1 : -1) * (asc ? 1 : -1)); draw();
  });
  draw();
}

/* ================================================================= DASHBOARD */
async function dashboard() {
  const d = await api("/api/overview"), k = d.kpi;
  view.innerHTML = `
  <div class="grid g6">
    ${kpi("CAGR (2023 → Oct 2026)", `<span id="k1">0</span>`, `NIFTY 500: ${fmt.pct(k.bench_cagr)}`, true)}
    ${kpi("Sharpe ratio", `<span id="k2">0</span>`, `Sortino ${k.sortino.toFixed(2)} · benchmark ${k.bench_sharpe.toFixed(2)}`)}
    ${kpi("Max drawdown", `<span id="k3">0</span>`, `Calmar ${k.calmar.toFixed(1)}`)}
    ${kpi("Winning days", `<span id="k4">0</span>`, `Volatility ${fmt.pct(k.vol)}`)}
    ${kpi("₹10 L became", `<span id="k5">0</span>`, `Benchmark ${fmt.inr(k.bench_final)}`)}
    ${kpi("Decision latency", `<span id="k6">0</span>`, "at market open · warm engine")}
  </div>
  <div class="card" style="margin-top:16px"><h3>Platform architecture <span class="muted small">click a layer to open it</span></h3>
    <div class="flow">
      ${[["1", "Data & features", "NSE 1-min + daily OHLCV, filings, news, delivery, F&O → 62 pre-open features", "markets"],
         ["2", "Strategy engine", "LightGBM 50% · MLP 25% · LSTM 25% + Momentum sleeve", "models"],
         ["3", "Regime detector", "Statistical Jump Model · HMM · 200-day MA", "risk"],
         ["4", "Risk & RL sizing", "DQN picks 25–100% capital · stops · no leverage", "risk"],
         ["5", "Backtester", "Walk-forward on unseen years, costs included", "lab"],
         ["6", "Paper trading", "Live replay · orders · holdings · P&L", "paper"]]
        .map((n, i) => `${i ? '<div class="arrow">➜</div>' : ""}<div class="node" data-go="${n[3]}"><div class="n">LAYER ${n[0]}</div><div class="t">${n[1]}</div><div class="d">${n[2]}</div></div>`).join("")}
    </div></div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><h3>Equity curve · ₹10 lakh start <span class="row"><button class="btn" id="logbtn">Log scale</button></span></h3><div id="eq" class="chart lg"></div></div>
    <div class="card"><h3>Capital allocation</h3><div id="alloc" class="chart sm"></div>
      <div class="callout" style="margin-top:8px">Two sleeves that earn in different ways: an <b>AI intraday</b> sleeve (same-day positions) and a <b>momentum</b> sleeve (monthly). Their ups and downs partly cancel → higher Sharpe, lower drawdown.</div></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Return by year</h3><div id="yr" class="chart"></div></div>
    <div class="card"><h3>Strategy leaderboard</h3><div class="tblwrap"><table id="lb"><thead><tr>
      <th>Strategy</th><th class="sort" data-k="CAGR_%">CAGR</th><th class="sort" data-k="Sharpe">Sharpe</th><th class="sort" data-k="Sortino">Sortino</th>
      <th class="sort" data-k="MaxDD_%">Max DD</th><th class="sort" data-k="WinDays_%">Win days</th></tr></thead><tbody></tbody></table></div></div>
  </div>`;
  countUp($("#k1"), k.cagr, v => fmt.pct(v)); countUp($("#k2"), k.sharpe, v => v.toFixed(2)); countUp($("#k3"), k.maxdd, v => fmt.pct(v));
  countUp($("#k4"), k.windays, v => fmt.pct(v)); countUp($("#k5"), k.final, fmt.inr); countUp($("#k6"), k.latency_us, v => `${v.toFixed(0)} µs`);
  let log = true;
  const drawEq = () => plot("eq", [line(d.equity.total, "Full platform", C.teal, { line: { color: C.teal, width: 3 } }), line(d.equity.ai, "AI intraday sleeve", C.blue),
    line(d.equity.mom, "Momentum sleeve", C.amber), line(d.equity.bench, "NIFTY 500 buy & hold", C.grey, { line: { color: C.grey, dash: "dot", width: 2 } })],
    { yaxis: { type: log ? "log" : "linear", tickprefix: "₹", gridcolor: "#e8edf5" }, xaxis: { rangeslider: { visible: true, bgcolor: "#f4f7fb", thickness: .06 }, gridcolor: "#e8edf5" } });
  drawEq(); $("#logbtn").onclick = () => { log = !log; $("#logbtn").textContent = log ? "Log scale" : "Linear scale"; drawEq(); };
  plot("alloc", [{ type: "pie", hole: .62, values: [META.alloc_ai, 1 - META.alloc_ai], labels: ["AI intraday", "Momentum"], marker: { colors: [C.blue, C.amber] }, textinfo: "label+percent" }],
    { showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 }, annotations: [{ text: "₹10 L", showarrow: false, font: { size: 20, color: "#0f1b33" } }] });
  const ys = d.yearly.series, keys = ["Full platform", "AI intraday sleeve (LightGBM + DL + RL)", "Momentum + 200-day MA", "NIFTY 500 buy & hold"], cols = [C.teal, C.blue, C.amber, C.grey];
  plot("yr", keys.map((n, i) => ({ type: "bar", name: n.replace(" (LightGBM + DL + RL)", ""), x: d.yearly.years.map(y => y === "2026" ? "2026 (Jan–Oct)" : y), y: ys[n], marker: { color: cols[i] },
    text: ys[n].map(v => v.toFixed(0) + "%"), textposition: "auto", insidetextanchor: "end", textfont: { size: 10 } })), { barmode: "group", yaxis: { ticksuffix: "%" }, hovermode: "closest", uniformtext: { minsize: 8, mode: "hide" } });
  sortable($("#lb"), d.table, [], r => `<tr><td>${r.name}</td><td class="${cls(r["CAGR_%"])}">${fmt.pct(r["CAGR_%"])}</td><td>${r.Sharpe.toFixed(2)}</td><td>${r.Sortino.toFixed(2)}</td><td class="neg">${fmt.pct(r["MaxDD_%"])}</td><td>${fmt.pct(r["WinDays_%"])}</td></tr>`);
}

/* ================================================================= LIVE */
async function live() {
  const days = await api("/api/live/days");
  view.innerHTML = `
  <div class="card"><div class="row" style="justify-content:space-between">
    <div class="row"><div><div class="muted small">Trading day (models trained to 31 Dec 2025 → unseen)</div>
      <select id="day">${days.slice().reverse().map(d => `<option value="${d}">${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6)}</option>`).join("")}</select></div>
      <button class="btn pri" id="run">⚡ Run AI pipeline</button></div>
    <div id="verdict"></div></div></div>
  <div class="grid g23" style="margin-top:16px">
    <div class="card"><h3>Inference pipeline <span class="muted small">warm median latency</span></h3><div class="pipe" id="pipe"></div>
      <div class="hint">Features are known before 08:30, so model scoring can run pre-open; only the decision step runs at the open.</div></div>
    <div class="card"><h3>Today's AI signals</h3><div id="picks" class="muted">Press <b>Run AI pipeline</b>.</div></div>
  </div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card"><h3>RL position sizing (DQN)</h3><div id="gauge" class="chart sm"></div><div id="state" class="hint"></div></div>
    <div class="card"><h3>Score contribution per pick</h3><div id="contrib" class="chart sm"></div></div>
    <div class="card"><h3>Latency: before vs after</h3><div id="lat" class="chart sm"></div></div>
  </div>`;
  const STAGES = ["Feature scaling", "MLP · deep learning", "LSTM · deep learning", "LightGBM · machine learning", "Hybrid rank blend", "Decision: select + RL sizing + order qty"];
  $("#pipe").innerHTML = STAGES.map((s, i) => `<div class="stage" id="st${i}"><div class="dot">${i + 1}</div><div>${s}</div><div class="us">–</div></div>`).join("");
  const run = async () => {
    const b = $("#run"); b.disabled = true; b.textContent = "Running…";
    $$(".stage").forEach(s => { s.classList.remove("on"); s.querySelector(".us").textContent = "–"; });
    const r = await api(`/api/live/run?day=${$("#day").value}`);
    for (let i = 0; i < r.timings.length; i++) {
      await new Promise(res => setTimeout(res, 220));
      const s = $(`#st${i}`); if (!s) return; s.classList.add("on"); s.querySelector(".us").textContent = fmt.us(r.timings[i].median_us);
    }
    const total = r.timings.reduce((a, t) => a + t.median_us, 0);
    if (!$("#verdict") || !$("#picks")) return;
    $("#verdict").innerHTML = `<span class="badge ${r.identical ? "g" : "a"}">${r.identical ? "✓ identical to reference models" : "⚠ differs"}</span>
      <span class="badge b">${r.n_universe ? r.n_universe + " stocks" : "Full universe"} scored in ${fmt.us(total)}</span><span class="badge ${r.realized_pct >= 0 ? "g" : "r"}">realized ${fmt.spct(r.realized_pct)}</span>`;
    $("#picks").innerHTML = `<div class="tblwrap"><table><thead><tr><th>#</th><th>Stock</th><th>Side</th><th>Score</th><th>LightGBM</th><th>MLP</th><th>LSTM</th><th>Price</th><th>Qty</th><th>Capital</th><th>Realized</th></tr></thead><tbody>
      ${r.picks.map(p => `<tr><td>${p.rank}</td><td><a href="#/charts?${p.sym}">${symCell(p.sym)}</a></td><td><span class="tag">${p.side}</span></td>
      <td><div class="bar" style="width:90px"><i style="width:${p.score * 100}%;background:${C.teal}"></i></div></td><td>${p.lgb.toFixed(4)}</td><td>${p.mlp.toFixed(3)}</td><td>${p.lstm.toFixed(3)}</td>
      <td>₹${fmt.num(p.price)}</td><td>${p.qty}</td><td>${fmt.inr(p.capital)}</td><td class="${cls(p.realized_pct)}">${fmt.spct(p.realized_pct)}</td></tr>`).join("")}</tbody></table></div>`;
    plot("gauge", [{ type: "indicator", mode: "gauge+number", value: r.exposure * 100, number: { suffix: "%", font: { size: 30 } }, title: { text: "capital deployed today", font: { size: 12, color: "#6b7a93" } },
      gauge: { axis: { range: [0, 100], ticksuffix: "%" }, bar: { color: C.teal }, steps: r.actions.map((a, i) => ({ range: [i ? r.actions[i - 1] * 100 : 0, a * 100], color: ["#eef3fd", "#dbe7fd", "#c3d6fb", "#9ebcf7"][i] })) } }],
      { margin: { l: 30, r: 30, t: 40, b: 10 } });
    $("#state").innerHTML = "Agent inputs: " + Object.entries(r.state).map(([k, v]) => `<span class="tag">${k} ${v.toFixed(4)}</span>`).join(" ");
    plot("contrib", [["lgb", "LightGBM 50%", C.teal], ["mlp", "MLP 25%", C.violet], ["lstm", "LSTM 25%", C.blue]].map(([k, n, c]) =>
      ({ type: "bar", orientation: "h", name: n, y: r.contrib.map(x => x.sym), x: r.contrib.map(x => x[k]), marker: { color: c } })),
      { barmode: "stack", yaxis: { autorange: "reversed" }, margin: { l: 80, r: 10, t: 30, b: 30 }, hovermode: "closest", legend: { orientation: "h", y: 1.12, x: 0, font: { size: 10 } } });
    plot("lat", [{ type: "bar", x: ["Before", "All stocks", "Decision", "1 stock"],
      y: [r.old_total_us, total, r.timings[5].median_us, r.single.all3], marker: { color: [C.grey, C.teal, C.green, C.blue] },
      text: [r.old_total_us, total, r.timings[5].median_us, r.single.all3].map(fmt.us), textposition: "outside" }],
      { yaxis: { type: "log", title: "µs (log)" }, hovermode: "closest", margin: { l: 50, r: 10, t: 24, b: 30 }, showlegend: false });
    b.disabled = false; b.textContent = "⚡ Run AI pipeline";
  };
  $("#run").onclick = run; $("#day").onchange = run; run();
}

/* ================================================================= PAPER */
async function paper() {
  const s = await api("/api/paper/series");
  const N = s.dates.length;
  view.innerHTML = `
  <div class="card"><div class="row" style="justify-content:space-between">
    <div class="row"><button class="btn pri" id="play">▶ Play</button><button class="btn" id="step">⏭ Step</button>
      <select id="speed"><option value="400">Slow</option><option value="150" selected>Normal</option><option value="50">Fast</option><option value="15">Turbo</option></select>
      <span class="badge b" id="wsb">● stream idle</span></div>
    <div style="flex:1;margin-left:20px"><input type="range" id="scrub" min="0" max="${N - 1}" value="0"></div>
    <div class="muted" id="dlabel" style="min-width:110px;text-align:right"></div></div></div>
  <div class="grid g4" style="margin-top:16px">
    <div class="card kpi hl"><div class="l">Portfolio value</div><div class="v" id="pv">–</div><div class="s" id="pret"></div></div>
    <div class="card kpi"><div class="l">Today's P&L</div><div class="v" id="pd">–</div><div class="s" id="pdr"></div></div>
    <div class="card kpi"><div class="l">AI sleeve / Momentum sleeve</div><div class="v" style="font-size:20px" id="psl">–</div><div class="s" id="phold"></div></div>
    <div class="card kpi"><div class="l">Drawdown from peak</div><div class="v" id="pdd">–</div><div class="s">risk monitor live</div></div>
  </div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><h3>Live equity</h3><div id="peq" class="chart lg"></div></div>
    <div class="card"><h3>Order blotter (live feed)</h3><div class="feed" id="feed"></div></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>AI intraday positions today</h3><div id="pos"></div></div>
    <div class="card"><h3>Momentum holdings</h3><div id="hold" class="tblwrap" style="max-height:300px"></div></div>
  </div>`;
  let i = 0, playing = false, ws = null;
  const X = [], T = [], A = [], M = [];
  const chart = () => plot("peq", [{ x: X, y: T, name: "Platform", type: "scatter", mode: "lines", line: { color: C.teal, width: 3 }, fill: "tozeroy", fillcolor: "#2563eb14" },
    { x: X, y: A, name: "AI sleeve", type: "scatter", mode: "lines", line: { color: C.blue } }, { x: X, y: M, name: "Momentum", type: "scatter", mode: "lines", line: { color: C.amber } }],
    { yaxis: { tickprefix: "₹", gridcolor: "#e8edf5" }, xaxis: { range: [s.dates[0], s.dates[N - 1]], gridcolor: "#e8edf5" }, datarevision: X.length });
  const fill = upto => { X.length = T.length = A.length = M.length = 0; for (let k = 0; k <= upto; k++) { X.push(s.dates[k]); T.push(s.total[k]); A.push(s.ai[k]); M.push(s.mom[k]); } chart(); };
  const show = f => {
    if (!$("#dlabel")) return;
    $("#dlabel").textContent = f.date; $("#scrub").value = f.i;
    $("#pv").textContent = fmt.inr(f.total); $("#pret").innerHTML = `<span class="${cls(f.total - META.capital)}">${fmt.spct(100 * (f.total / META.capital - 1), 1)}</span> since start`;
    $("#pd").innerHTML = `<span class="${cls(f.ret)}">${fmt.spct(100 * f.ret)}</span>`; $("#pdr").textContent = fmt.inr(f.total * f.ret / (1 + f.ret));
    $("#psl").textContent = `${fmt.inr(f.ai)} / ${fmt.inr(f.mom)}`; $("#phold").textContent = `${f.positions.length} intraday trades · ${f.n_hold} holdings`;
    $("#pdd").innerHTML = `<span class="${f.dd < -0.02 ? "neg" : ""}">${fmt.pct(100 * f.dd, 2)}</span>`;
    $("#pos").innerHTML = f.positions.length ? `<table><thead><tr><th>Stock</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>P&L</th></tr></thead><tbody>${f.positions.map(p =>
      `<tr><td>${symCell(p.sym)}</td><td><span class="tag">${p.side}</span></td><td>${p.qty}</td><td>₹${fmt.num(p.entry)}</td><td>₹${fmt.num(p.exit)}</td><td class="${cls(p.pnl)}">${fmt.inr(p.pnl)}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">No AI trades today</div>`;
    const feed = $("#feed");
    f.positions.slice(0, 8).forEach(p => feed.insertAdjacentHTML("afterbegin", `<div><span class="muted">${f.date}</span><span><b>${p.sym}</b> · AI ${p.side.toLowerCase()}</span><span>${p.qty}</span><span class="${cls(p.pnl)}">${fmt.inr(p.pnl)}</span></div>`));
    f.orders.slice(0, 8).forEach(o => feed.insertAdjacentHTML("afterbegin", `<div><span class="muted">${f.date}</span><span><b>${o.sym}</b> · momentum ${o.side}</span><span>${o.qty}</span><span>${fmt.inr(o.value)}</span></div>`));
    while (feed.children.length > 60) feed.lastChild.remove();
  };
  const loadDay = async k => { const f = await api(`/api/paper/day/${k}`); if (!$("#hold")) return; show(f);
    $("#hold").innerHTML = f.holdings.length ? `<table><thead><tr><th>Stock</th><th>Weight</th><th>Qty</th><th>Price</th></tr></thead><tbody>${f.holdings.map(h =>
      `<tr><td>${symCell(h.sym)}</td><td>${fmt.pct(100 * h.weight, 1)}</td><td>${h.qty ?? "–"}</td><td>₹${fmt.num(h.price)}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">In cash</div>`; };
  const connect = () => new Promise(res => {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/replay?token=${encodeURIComponent(AUTH.token || "")}`);
    ws.onopen = () => { $("#wsb").textContent = "● streaming"; $("#wsb").className = "badge g"; res(); };
    ws.onclose = () => { if (!$("#wsb")) return; $("#wsb").textContent = "● stream closed"; $("#wsb").className = "badge r"; };
    ws.onmessage = e => { const m = JSON.parse(e.data);
      if (m.type === "end") { playing = false; $("#play").textContent = "▶ Play"; toast("Replay finished"); return; }
      i = m.i; X.push(m.date); T.push(m.total); A.push(m.ai); M.push(m.mom); show(m);
      if (i % 3 === 0) chart();
      if (i % 20 === 0) loadDay(i); };
  });
  $("#play").onclick = async () => {
    if (!ws || ws.readyState !== 1) await connect();
    playing = !playing; $("#play").textContent = playing ? "⏸ Pause" : "▶ Play";
    if (playing) { if (i >= N - 1) i = 0; fill(Math.max(0, i - 1)); ws.send(JSON.stringify({ cmd: "play", from: i, speed: +$("#speed").value })); }
    else { ws.send(JSON.stringify({ cmd: "pause" })); loadDay(i); }
  };
  $("#speed").onchange = () => ws && ws.readyState === 1 && ws.send(JSON.stringify({ cmd: "speed", speed: +$("#speed").value }));
  $("#step").onclick = () => { if (playing) return; i = Math.min(N - 1, i + 1); fill(i); loadDay(i); };
  $("#scrub").oninput = e => { if (playing) $("#play").click(); i = +e.target.value; fill(i); loadDay(i); };
  i = 0; fill(0); loadDay(0);
  cleanup = () => { try { if (ws) { ws.onmessage = null; ws.onclose = null; ws.close(); } } catch (e) { } };
}

/* ================================================================= LAB */
async function lab() {
  const prev = window.__lastRun || null;
  view.innerHTML = `
  <div class="card"><h3>Strategy parameters</h3>
    <div class="row" style="align-items:flex-end">
      <div class="ctl"><label>Capital to AI sleeve <b id="v_alloc">50%</b></label><input type="range" id="alloc" min="0" max="1" step="0.1" value="0.5"></div>
      <div class="ctl"><label>AI scoring model</label><select id="model">
        <option value="Hybrid">Hybrid: LightGBM + MLP + LSTM</option><option value="LightGBM">LightGBM</option><option value="MLP">MLP (DL)</option>
        <option value="LSTM">LSTM (DL)</option><option value="XGBoost">XGBoost</option><option value="RandomForest">Random Forest</option><option value="LogReg">Logistic Regression</option></select></div>
      <div class="ctl"><label>Extra slippage per side <b id="v_slip">0 bps</b></label><input type="range" id="slip" min="0" max="30" step="1" value="0"></div>
      <div class="ctl"><label>Momentum stocks held <b id="v_topn">20</b></label><input type="range" id="topn" min="10" max="40" step="5" value="20"></div>
      <div class="ctl"><label>Momentum regime filter</label><select id="regime"><option value="ma200">200-day MA</option><option value="jump">Statistical Jump Model</option><option value="hmm">Hidden Markov Model</option><option value="none">None</option></select></div>
      <label class="switch"><input type="checkbox" id="rl" checked><span></span>RL sizing (DQN)</label>
      <button class="btn pri" id="go">Run backtest</button>
    </div><div class="hint">Every run uses walk-forward predictions on unseen data (2023 → Oct 2026), transaction costs and no leverage. The previous run is kept as a dashed line for comparison.</div></div>
  <div id="res"></div>`;
  [["alloc", v => `${Math.round(v * 100)}%`], ["slip", v => `${v} bps`], ["topn", v => v]].forEach(([k, f]) => $(`#${k}`).oninput = e => $(`#v_${k}`).textContent = f(e.target.value));
  const go = async () => {
    const b = $("#go"); b.disabled = true; b.textContent = "Running…";
    const q = { alloc: +$("#alloc").value, model: $("#model").value, use_rl: $("#rl").checked, slip_bps: +$("#slip").value, top_n: +$("#topn").value, regime: $("#regime").value };
    const r = await post("/api/backtest", q), m = r.metrics, last = window.__lastRun;
    const delta = (k, d = 1) => last ? `<span class="${cls(m[k] - last.metrics[k])}">${(m[k] - last.metrics[k] >= 0 ? "▲" : "▼")} ${Math.abs(m[k] - last.metrics[k]).toFixed(d)} vs previous</span>` : `run in ${r.runtime_ms.toFixed(0)} ms`;
    $("#res").innerHTML = `
    <div class="grid g6" style="margin-top:16px">
      ${kpi("CAGR", fmt.pct(m["CAGR_%"]), delta("CAGR_%"), true)}${kpi("Sharpe", m.Sharpe.toFixed(2), delta("Sharpe", 2))}${kpi("Max drawdown", fmt.pct(m["MaxDD_%"]), delta("MaxDD_%"))}
      ${kpi("Sortino", m.Sortino.toFixed(2), "")}${kpi("Net profit", fmt.inr(m.NetProfit_Rs), "on ₹10 lakh")}${kpi("AI trades", r.trades.n.toLocaleString(), `win ${fmt.pct(r.trades.win)} · PF ${r.trades.pf.toFixed(2)}`)}
    </div>
    <div class="grid g32" style="margin-top:16px"><div class="card"><h3>Equity</h3><div id="leq" class="chart lg"></div></div>
      <div class="card"><h3>Sleeves</h3><table><thead><tr><th></th><th>AI sleeve</th><th>Momentum</th></tr></thead><tbody>
        ${[["CAGR_%", "CAGR", 1, "%"], ["Sharpe", "Sharpe", 2, ""], ["MaxDD_%", "Max DD", 1, "%"], ["Volatility_%", "Volatility", 1, "%"], ["WinDays_%", "Win days", 1, "%"]]
          .map(([k, n, d, u]) => `<tr><td class="muted">${n}</td><td>${r.ai_metrics[k].toFixed(d)}${u}</td><td>${r.mom_metrics[k].toFixed(d)}${u}</td></tr>`).join("")}</tbody></table>
        <h3 style="margin-top:16px">By year</h3><table><tbody>${Object.entries(r.yearly).map(([y, v]) => `<tr><td class="muted">${y}</td><td class="${cls(v)}">${fmt.spct(v, 1)}</td></tr>`).join("")}</tbody></table></div></div>
    <div class="grid g2" style="margin-top:16px"><div class="card"><h3>Drawdown</h3><div id="ldd" class="chart sm"></div></div>
      <div class="card"><h3>Monthly returns heatmap</h3><div id="lhm" class="chart sm"></div></div></div>`;
    const tr = [line(r.equity.total, "This run", C.teal, { line: { color: C.teal, width: 3 } }), line(r.equity.bench, "NIFTY 500", C.grey, { line: { color: C.grey, dash: "dot" } })];
    if (last) tr.push(line(last.equity.total, "Previous run", C.violet, { line: { color: C.violet, dash: "dash", width: 2 } }));
    plot("leq", tr, { yaxis: { type: "log", tickprefix: "₹" } });
    plot("ldd", [line(r.dd, "Drawdown %", C.red, { fill: "tozeroy", fillcolor: "#dc262622" })], { yaxis: { ticksuffix: "%" }, showlegend: false });
    heat("lhm", r.monthly);
    window.__lastRun = r; b.disabled = false; b.textContent = "Run backtest";
  };
  $("#go").onclick = go; go();
}
function heat(id, mt) {
  const mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Year"];
  plot(id, [{ type: "heatmap", z: mt.z, x: mt.months.map((m, i) => mons[i] || m), y: mt.years, colorscale: [[0, "#dc2626"], [0.5, TH().bg], [1, isTeal() ? "#0d9488" : "#1d4ed8"]], zmid: 0,
    text: mt.z.map(r => r.map(v => v == null ? "" : v.toFixed(1))), texttemplate: "%{text}", hovertemplate: "%{y} %{x}: %{z:.2f}%<extra></extra>", showscale: false }],
    { margin: { l: 50, r: 10, t: 10, b: 30 }, hovermode: "closest", yaxis: { autorange: "reversed", type: "category" } });
}

/* ================================================================= MODELS */
async function models() {
  const d = await api("/api/models");
  view.innerHTML = `
  <div class="callout">Every model sees the same 62 pre-open features, the same trade rule and the same <b>walk-forward</b> test (each year predicted by models trained only on earlier years). Accuracy is only ~53% for all of them, yet they are profitable: the edge comes from <b>ranking</b> the best few trades each day.</div>
  <div class="card" style="margin-top:16px"><h3>Leaderboard · unseen data 2023 → Oct 2026 <span class="muted small">click headers to sort</span></h3><div class="tblwrap"><table id="zb"><thead><tr>
    <th>Model</th><th>Family</th>${[["accuracy", "Accuracy"], ["precision", "Precision"], ["recall", "Recall"], ["f1", "F1"], ["auc", "ROC-AUC"], ["win", "Win rate"], ["cagr", "CAGR"], ["sharpe", "Sharpe"], ["maxdd", "Max DD"], ["train_s", "Train"], ["lat_us", "Latency"]]
      .map(([k, n]) => `<th class="sort" data-k="${k}">${n}</th>`).join("")}</tr></thead><tbody></tbody></table></div></div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card"><h3>Sharpe by model</h3><div id="zs" class="chart sm"></div></div>
    <div class="card"><h3>Ranking skill vs profit</h3><div id="zsc" class="chart sm"></div></div>
    <div class="card"><h3>Inference latency (1 stock)</h3><div id="zl" class="chart sm"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Integration ablation · LightGBM → + DL → + RL</h3><div id="ab" class="chart"></div></div>
    <div class="card"><h3>What the core model looks at (LightGBM importance)</h3><div id="fi" class="chart"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Reinforcement learning · DQN exposure vs market regime (Statistical Jump Model)</h3><div id="rl" class="chart sm"></div>
    <div class="hint">The agent chooses 25 / 50 / 75 / 100% of capital each morning; reward = log growth (Kelly). Trained only on earlier years for each test year.</div></div>`;
  sortable($("#zb"), d.board, [], r => `<tr><td><b>${r.model}</b></td><td><span class="tag">${r.family}</span></td><td>${fmt.pct(100 * r.accuracy)}</td><td>${fmt.pct(100 * r.precision)}</td>
    <td>${fmt.pct(100 * r.recall)}</td><td>${r.f1.toFixed(3)}</td><td>${r.auc.toFixed(3)}</td><td>${fmt.pct(r.win)}</td><td class="pos">${fmt.pct(r.cagr, 0)}</td>
    <td><b>${r.sharpe.toFixed(2)}</b></td><td class="neg">${fmt.pct(r.maxdd)}</td><td>${r.train_s.toFixed(0)} s</td><td>${fmt.us(r.lat_us)}</td></tr>`);
  const b = d.board.slice().sort((a, c) => a.sharpe - c.sharpe);
  const col = m => m.key === "LightGBM" ? C.teal : m.family.startsWith("DL") ? C.violet : C.blue;
  plot("zs", [{ type: "bar", orientation: "h", y: b.map(m => m.model), x: b.map(m => m.sharpe), marker: { color: b.map(col) }, text: b.map(m => m.sharpe.toFixed(2)), textposition: "outside" }],
    { margin: { l: 130, r: 30, t: 10, b: 30 }, hovermode: "closest" });
  plot("zsc", [{ type: "scatter", mode: "markers+text", x: d.board.map(m => m.auc), y: d.board.map(m => m.sharpe), text: d.board.map(m => m.model.split(" ")[0]), textposition: "top center",
    marker: { size: d.board.map(m => 12 + m.win / 6), color: d.board.map(col), line: { color: "#fff", width: 1 } } }],
    { xaxis: { title: "ROC-AUC" }, yaxis: { title: "Sharpe" }, hovermode: "closest", showlegend: false });
  const lb = d.board.filter(m => m.lat_us).sort((a, c) => a.lat_us - c.lat_us);
  plot("zl", [{ type: "bar", x: lb.map(m => m.model.split(" ")[0]), y: lb.map(m => m.lat_us), marker: { color: lb.map(col) }, text: lb.map(m => fmt.us(m.lat_us)), textposition: "outside" }],
    { yaxis: { type: "log", title: "µs" }, hovermode: "closest" });
  const ab = d.ablation;
  plot("ab", [{ type: "bar", name: "CAGR %", x: ab.map(a => a.model.replace("INTEGRATED: ", "FINAL: ")), y: ab.map(a => a.cagr), marker: { color: C.teal }, yaxis: "y" },
    { type: "scatter", mode: "lines+markers", name: "Max drawdown %", x: ab.map(a => a.model.replace("INTEGRATED: ", "FINAL: ")), y: ab.map(a => a.maxdd), line: { color: C.red }, yaxis: "y2" }],
    { yaxis: { title: "CAGR %" }, yaxis2: { title: "Max DD %", overlaying: "y", side: "right", showgrid: false }, margin: { l: 50, r: 50, t: 20, b: 90 }, hovermode: "closest" });
  const g = Object.entries(d.features.groups).sort((a, c) => a[1] - c[1]);
  plot("fi", [{ type: "bar", orientation: "h", y: g.map(x => x[0]), x: g.map(x => x[1]), marker: { color: C.teal }, text: g.map(x => x[1].toFixed(1) + "%"), textposition: "outside" }],
    { margin: { l: 190, r: 40, t: 10, b: 30 }, xaxis: { ticksuffix: "%" }, hovermode: "closest" });
  plot("rl", [line(d.rl.exposure, "RL exposure (10-day avg)", C.teal), { x: d.rl.regime.x, y: d.rl.regime.y, name: "Stressed regime", type: "scatter", mode: "lines",
    line: { color: C.red, width: 0, shape: "hv" }, fill: "tozeroy", fillcolor: "#dc262618" }], { yaxis: { range: [0, 1.05], tickformat: ".0%" } });
}

/* ================================================================= RISK */
async function risk() {
  const d = await api("/api/risk");
  view.innerHTML = `
  <div class="grid g4">${kpi("Max drawdown", fmt.pct(Math.min(...d.dd.y)), "worst fall from a peak", true)}${kpi("Daily VaR 95%", fmt.pct(d.var95, 2), "1 day in 20 is worse than this")}
    ${kpi("CVaR 95%", fmt.pct(d.cvar95, 2), "average of those bad days")}${kpi("Days below −5%", d.loss_days_5pct, "daily loss-limit breaches")}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Drawdown</h3><div id="rdd" class="chart sm"></div></div>
    <div class="card"><h3>20-day realised volatility</h3><div id="rvol" class="chart sm"></div></div>
    <div class="card"><h3>Risk controls in action</h3><div id="rexp" class="chart sm"></div></div>
    <div class="card"><h3>Distribution of daily returns</h3><div id="rh" class="chart sm"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Slippage stress test (AI sleeve)</h3><div id="rst" class="chart sm"></div>
      <div class="hint">The AI sleeve's average profit per trade is small, so execution quality is the main real-world risk.</div></div>
    <div class="card"><h3>Monthly returns</h3><div id="rhm" class="chart sm"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Worst 10 days</h3><table><thead><tr><th>Date</th><th>Platform</th><th>AI sleeve</th><th>Momentum</th></tr></thead><tbody>
    ${d.worst.map(w => `<tr><td>${w.date}</td><td class="neg">${fmt.spct(w.platform)}</td><td class="${cls(w.ai)}">${fmt.spct(w.ai)}</td><td class="${cls(w.mom)}">${fmt.spct(w.mom)}</td></tr>`).join("")}</tbody></table></div>`;
  plot("rdd", [line(d.dd, "Drawdown", C.red, { fill: "tozeroy", fillcolor: "#dc262622" })], { yaxis: { ticksuffix: "%" }, showlegend: false });
  plot("rvol", [line(d.vol, "Volatility", C.amber)], { yaxis: { ticksuffix: "%" }, showlegend: false });
  plot("rexp", [line(d.exposure, "AI sleeve exposure (RL, 10d avg)", C.teal), { x: d.mom_regime.x, y: d.mom_regime.y.map(v => v ? 0.5 : 1), name: "Momentum invested share (regime filter)",
    type: "scatter", mode: "lines", line: { color: C.amber, shape: "hv" } }], { yaxis: { range: [0, 1.05], tickformat: ".0%" } });
  plot("rh", [{ type: "histogram", x: d.hist, nbinsx: 60, marker: { color: C.teal, line: { color: "#f5f7fb", width: 1 } } }], { xaxis: { ticksuffix: "%" }, hovermode: "closest", showlegend: false });
  plot("rst", [{ type: "bar", x: d.stress.map(s => `+${s.extra_bps_per_side} bps`), y: d.stress.map(s => s.cagr_pct), name: "CAGR %", marker: { color: d.stress.map(s => s.cagr_pct > 30 ? C.teal : s.cagr_pct > 5 ? C.amber : C.red) },
    text: d.stress.map(s => `${s.cagr_pct.toFixed(0)}% · Sharpe ${s.sharpe.toFixed(1)}`), textposition: "outside" }], { yaxis: { ticksuffix: "%" }, hovermode: "closest" });
  heat("rhm", d.monthly);
  if (window.riskInst) await riskInst();
}
