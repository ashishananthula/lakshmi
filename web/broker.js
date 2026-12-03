/* Lakshmi broker terminal: watchlist panel, order window, Dashboard / Orders / Positions / Holdings / Funds / Charts,
   lock screen and account menu. Prices are historical NSE data (as-of date shown everywhere); orders are paper / shadow. */
/* accent used for SMA 50 / RSI / measure: purple in the default theme, slate-blue in the teal theme (which uses no purple) */
const PURP = document.body.classList.contains("teal") ? "#8aa0b8" : "#7c3aed";
const WL = { lists: [], cur: 1, q: {}, sel: -1, asof: null, days: [] };
const inr2 = v => v == null ? "–" : (v < 0 ? "-₹" : "₹") + Math.abs(Number(v)).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const px = v => v == null ? "–" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const chg = (c, p) => c == null ? "" : `<span class="${cls(c)}">${c >= 0 ? "+" : ""}${px(c)}${p != null ? ` (${p >= 0 ? "+" : ""}${p.toFixed(2)}%)` : ""}</span>`;
const sideName = s => s === "ENTRY" || s === "EXIT" ? s : s;

/* ---------------- routes: broker pages first, research pages stay under Analytics ---------------- */
ROUTES.overview = ["Strategy Overview", dashboard];
Object.assign(ROUTES, {
  dashboard: ["Dashboard", homePage], orders: ["Orders", ordersPage], positions: ["Positions", positionsPage],
  holdings: ["Holdings", holdingsPage], funds: ["Funds", fundsPage], charts: ["Charts", chartsPage],
});

/* ---------------- shell ---------------- */
const _opsSignedIn = onSignedIn;
onSignedIn = function () {
  _opsSignedIn();
  const u = AUTH.user;
  $("#user-pill").textContent = u.username.slice(0, 2).toUpperCase();
  $("#um-head").innerHTML = `<b>${esc(u.username)}</b><div class="muted">${esc(u.role_name)}</div><div class="muted small" id="um-last"></div>`;
  $("#logoutall-btn").onclick = async () => {
    const ok = await confirmDialog("Log out of all devices", "<p>Every active session of your account (all browsers and devices) will be signed out, including this one.</p>", "Log out everywhere");
    if (ok) { try { await send("POST", "/api/auth/logout_all"); } catch (e) { } location.hash = ""; location.reload(); }
  };
  $("#lock-btn").onclick = lockScreen;
  $$(".dd .ddb").forEach(b => b.onclick = e => { e.stopPropagation(); const d = b.parentElement; const o = d.classList.contains("open"); $$(".dd").forEach(x => x.classList.remove("open")); d.classList.toggle("open", !o); });
  $("#user-pill").onclick = e => { e.stopPropagation(); const d = $("#umenu"); const o = d.classList.contains("open"); $$(".dd").forEach(x => x.classList.remove("open")); d.classList.toggle("open", !o); };
  document.addEventListener("click", () => $$(".dd").forEach(x => x.classList.remove("open")));
  api("/api/auth/me").then(m => {
    const prev = m.recent_logins[1];
    if (prev) { $("#um-last").textContent = `Previous login ${ts(prev.ts)} from ${prev.ip}`; if (!sessionStorage.lastShown) { toast(`Welcome back. Previous login: ${ts(prev.ts)} from ${prev.ip}`); sessionStorage.lastShown = 1; } }
    AUTH.pinSet = m.pin_set;
  }).catch(() => { });
  if (AUTH.noLogin) ["lock-btn", "logoutall-btn", "logout-btn"].forEach(id => { const b = document.getElementById(id); if (b) b.hidden = true; });
  initWatchlist(); indexTicker(); idleLock();
  api("/api/exec/days").then(d => { WL.days = d; $("#ow-day").innerHTML = d.slice().reverse().map(x => `<option value="${x}">${String(x).replace(/(\d{4})(\d{2})(\d{2})/, "$3-$2-$1")}</option>`).join(""); }).catch(() => { });
};
async function indexTicker() {
  try {
    const m = await api("/api/mkt/movers");
    $("#idx-v").textContent = px(m.index.level); $("#idx-c").innerHTML = `<span class="${cls(m.index.change_pct)}">${fmt.spct(m.index.change_pct)}</span>`;
    $("#asof-note").textContent = `Market data as of ${m.asof} close (historical NSE data · paper trading)`;
    WL.asof = m.asof;
  } catch (e) { }
}

/* ---------------- lock screen (idle 10 min or Alt+L) ---------------- */
let idleT = null;
function idleLock() {
  const reset = () => { clearTimeout(idleT); idleT = setTimeout(lockScreen, 10 * 60 * 1000); };
  ["mousemove", "keydown", "click", "scroll"].forEach(ev => document.addEventListener(ev, () => { if ($("#lock").hidden) reset(); }, { passive: true }));
  reset();
}
function lockScreen() {
  if (!AUTH.token || AUTH.noLogin) return;            /* no sign-in mode: nothing to lock with */
  $("#lock").hidden = false; $("#ow").hidden = true; $("#lock-err").textContent = "";
  $("#lock-user").textContent = AUTH.user.username;
  $("#lock-lbl").firstChild.textContent = AUTH.pinSet ? "6-digit PIN" : "Password";
  $("#lock-in").value = ""; $("#lock-in").focus(); sessionStorage.locked = "1";
}
$("#lock-form").addEventListener("submit", async e => {
  e.preventDefault();
  const v = $("#lock-in").value;
  try {
    await post("/api/auth/unlock", AUTH.pinSet ? { pin: v } : { password: v });
    $("#lock").hidden = true; delete sessionStorage.locked;
  } catch (er) { $("#lock-err").textContent = er.message; if (/signed out/i.test(er.message)) setTimeout(() => location.reload(), 1200); }
});
$("#lock-out").onclick = async () => { try { await send("POST", "/api/auth/logout"); } catch (e) { } location.reload(); };

/* ---------------- watchlist ---------------- */
async function initWatchlist() {
  WL.lists = await api("/api/watchlists");
  WL.cur = +(localStorage.wlCur || 1) || 1;
  drawTabs(); await loadQuotes();
  setInterval(loadQuotes, 60000);
}
const curList = () => WL.lists.find(l => l.position === WL.cur) || WL.lists[0];
function drawTabs() {
  $("#wl-tabs").innerHTML = WL.lists.map(l => `<button type="button" data-wt="${l.position}" class="${l.position === WL.cur ? "on" : ""}" title="${esc(l.name)}">${l.position}</button>`).join("");
  $$("[data-wt]").forEach(b => b.onclick = () => { WL.cur = +b.dataset.wt; localStorage.wlCur = WL.cur; WL.sel = -1; drawTabs(); loadQuotes(); });
  const l = curList();
  $("#wl-name").textContent = l.name; $("#wl-count").textContent = `${l.symbols.length} / 50`;
  $("#wl-name").ondblclick = async () => {
    const v = await confirmDialog("Rename watchlist", `<label class="ctl">Name<input type="text" name="name" value="${esc(l.name)}" maxlength="24"></label>`, "Save");
    if (v) { WL.lists = await send("PUT", `/api/watchlists/${l.position}`, { name: v.name }); drawTabs(); }
  };
}
async function loadQuotes() {
  const l = curList(); if (!l) return;
  if (l.symbols.length) { const r = await api(`/api/mkt/quotes?syms=${encodeURIComponent(l.symbols.join(","))}`); Object.assign(WL.q, r.quotes); WL.asof = r.asof; }
  drawRows();
}
function drawRows() {
  const l = curList();
  $("#wl-rows").innerHTML = l.symbols.length ? l.symbols.map((s, i) => { const q = WL.q[s] || {};
    return `<div class="wrow ${i === WL.sel ? "sel" : ""}" data-i="${i}" data-s="${esc(s)}"><div class="wsym">${symLogo(s, 30)}<div><div class="s">${esc(s)}</div><div class="muted small">NSE</div></div></div>
      <div><div class="p ${cls(q.change)}">${px(q.ltp)}</div><div class="c ${cls(q.change)}">${q.change == null ? "" : `${q.change >= 0 ? "+" : ""}${px(q.change)} (${q.change_pct.toFixed(2)}%)`}</div></div>
      <div class="act"><button class="b-buy" data-a="B" title="Buy (B)">B</button><button class="b-sell" data-a="S" title="Sell (S)">S</button><button class="b-ic ai-btn" data-a="A" title="AI signal (A)">✦</button><button class="b-ic" data-a="C" title="Chart (Enter)">▤</button><button class="b-ic" data-a="D" title="Remove (Del)">✕</button></div></div>`; }).join("")
    : `<div class="hint" style="padding:16px">Empty watchlist. Search above to add stocks.</div>`;
  $("#wl-foot").textContent = WL.asof ? `Prices as of ${WL.asof} close · historical NSE data` : "";
  $$(".wrow").forEach(r => {
    r.onclick = e => { const a = e.target.dataset.a; const s = r.dataset.s; WL.sel = +r.dataset.i; if (a) { e.stopPropagation(); rowAction(a, s); } else { $$(".wrow").forEach(x => x.classList.toggle("sel", x === r)); } };
    r.ondblclick = () => openChart(r.dataset.s);
  });
}
async function rowAction(a, s) {
  if (a === "B") openOrder(s, "BUY");
  if (a === "S") openOrder(s, "SELL");
  if (a === "C") openChart(s);
  if (a === "A") aiPanel(s);
  if (a === "D") { const l = curList(); WL.lists = await send("PUT", `/api/watchlists/${l.position}`, { symbols: l.symbols.filter(x => x !== s) }); WL.sel = -1; drawTabs(); drawRows(); }
}
const openChart = s => { const h = `#/charts?${s}`; if (location.hash === h) route(); else location.hash = h; };
let sT = null;
$("#wl-q").addEventListener("input", () => { clearTimeout(sT); sT = setTimeout(doSearch, 150); });
$("#wl-q").addEventListener("keydown", e => {
  const items = $$("#wl-res .wr"); let i = items.findIndex(x => x.classList.contains("sel"));
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); i = Math.max(0, Math.min(items.length - 1, i + (e.key === "ArrowDown" ? 1 : -1))); items.forEach((x, k) => x.classList.toggle("sel", k === i)); }
  if (e.key === "Enter" && items.length) addSym(items[Math.max(i, 0)].dataset.s);
  if (e.key === "Escape") { $("#wl-res").hidden = true; $("#wl-q").blur(); }
});
document.addEventListener("click", e => { if (!e.target.closest(".wl-search")) $("#wl-res").hidden = true; });
async function doSearch() {
  const q = $("#wl-q").value.trim(); if (!q) { $("#wl-res").hidden = true; return; }
  const r = await api(`/api/mkt/search?q=${encodeURIComponent(q)}`);
  const have = new Set(curList().symbols);
  $("#wl-res").innerHTML = r.length ? r.map((x, k) => `<div class="wr ${k ? "" : "sel"}" data-s="${esc(x.symbol)}"><div class="wsym">${symLogo(x.symbol, 28)}<div><b>${esc(x.symbol)}</b> <span class="muted small">NSE</span><div class="co">${esc(x.company)}</div></div></div>
    <div class="act"><button class="b-buy" data-a="B">B</button><button class="b-sell" data-a="S">S</button><button class="b-ic" data-a="+">${have.has(x.symbol) ? "✓" : "+"}</button></div></div>`).join("") : `<div class="hint" style="padding:10px">No match</div>`;
  $("#wl-res").hidden = false;
  $$("#wl-res .wr").forEach(w => w.onclick = e => { const a = e.target.dataset.a, s = w.dataset.s; if (a === "B") openOrder(s, "BUY"); else if (a === "S") openOrder(s, "SELL"); else addSym(s); $("#wl-res").hidden = true; });
}
async function addSym(s) {
  const l = curList();
  if (!l.symbols.includes(s)) { try { WL.lists = await send("PUT", `/api/watchlists/${l.position}`, { symbols: [...l.symbols, s] }); toast(`${s} added to ${l.name}`); } catch (e) { toast(e.message); } }
  $("#wl-q").value = ""; $("#wl-res").hidden = true; drawTabs(); loadQuotes();
}

/* ---------------- keyboard shortcuts ---------------- */
document.addEventListener("keydown", e => {
  const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
  if (e.altKey && (e.key === "l" || e.key === "L")) { e.preventDefault(); lockScreen(); return; }
  if (!$("#lock").hidden || !$("#login").hidden || !$("#modal").hidden) return;
  if (e.key === "Escape" && !$("#ow").hidden) { closeOrder(); return; }
  if (e.key === "Escape" && $("#aip") && !$("#aip").hidden) { $("#aip").hidden = true; return; }
  if (!$("#ow").hidden && e.key === "Enter" && document.activeElement.closest("#ow")) { e.preventDefault(); submitOrder(); return; }
  if (typing) return;
  if (e.key === "/") { e.preventDefault(); $("#wl-q").focus(); return; }
  const l = curList(); if (!l || !l.symbols.length) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); WL.sel = Math.max(0, Math.min(l.symbols.length - 1, WL.sel + (e.key === "ArrowDown" ? 1 : -1))); drawRows(); $(".wrow.sel")?.scrollIntoView({ block: "nearest" }); }
  const s = l.symbols[WL.sel]; if (!s) return;
  if (e.key === "b" || e.key === "B" || e.key === "+") openOrder(s, "BUY");
  if (e.key === "s" || e.key === "S" || e.key === "-") openOrder(s, "SELL");
  if (e.key === "Enter") openChart(s);
  if (e.key === "a" || e.key === "A") aiPanel(s);
  if (e.key === "Delete") rowAction("D", s);
});

/* ---------------- order window ---------------- */
const OW = { sym: null, side: "BUY", prod: "intraday", type: "MARKET", val: "DAY", ltp: null };
function seg(id, key) { $$(`#${id} button`).forEach(b => b.onclick = () => { OW[key] = b.dataset.v; $$(`#${id} button`).forEach(x => x.classList.toggle("on", x === b)); owFields(); }); }
seg("ow-prod", "prod"); seg("ow-type", "type"); seg("ow-val", "val");
function owFields() {
  $("#ow-price").disabled = !["LIMIT", "SL"].includes(OW.type);
  $("#ow-trig").disabled = !["SL", "SL-M"].includes(OW.type);
  if ($("#ow-price").disabled) $("#ow-price").value = OW.ltp ?? "";
  $("#ow").classList.toggle("sell", OW.side === "SELL");
  $("#ow-go").textContent = OW.side === "BUY" ? "Buy" : "Sell";
  estimateSoon();
}
async function openOrder(sym, side, opt = {}) {
  if (!can("trade") && !can("research")) { toast("Your role cannot place orders (needs 'trade')"); return; }
  OW.sym = sym; OW.side = side; OW.prod = opt.product || OW.prod;
  $("#ow").hidden = false; $("#ow-sym").textContent = sym; $("#ow-side").checked = side === "SELL";
  $$("#ow-prod button").forEach(b => b.classList.toggle("on", b.dataset.v === OW.prod));
  const q = (await api(`/api/mkt/quotes?syms=${sym}`)).quotes[sym] || {};
  OW.ltp = q.ltp; $("#ow-ltp").textContent = px(q.ltp); $("#ow-chg").innerHTML = q.change == null ? "" : `${q.change >= 0 ? "+" : ""}${px(q.change)} (${q.change_pct.toFixed(2)}%)`;
  $("#ow-qty").value = opt.qty || 1; $("#ow-price").value = q.ltp ?? ""; $("#ow-trig").value = "";
  if (!can("trade")) $("#ow-mode").value = "shadow";
  owFields(); $("#ow-qty").focus(); $("#ow-qty").select();
  api("/api/account").then(a => $("#ow-avail").textContent = `Available ${inr2(a.funds.available_margin)}`).catch(() => { });
}
function closeOrder() { $("#ow").hidden = true; }
$("#ow-cancel").onclick = closeOrder;
$("#ow-side").onchange = () => { OW.side = $("#ow-side").checked ? "SELL" : "BUY"; owFields(); };
["ow-qty", "ow-price", "ow-trig", "ow-algo", "ow-day", "ow-mode"].forEach(id => $("#" + id).addEventListener("input", estimateSoon));
$("#ow").addEventListener("keydown", e => { if (e.key === "Tab" && e.shiftKey && e.target.id === "ow-qty") { e.preventDefault(); $("#ow-side").click(); } });
let eT = null;
function estimateSoon() { clearTimeout(eT); eT = setTimeout(estimate, 250); }
function owBody() {
  const b = { client_order_id: "ui-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7), symbol: OW.sym, side: OW.side, qty: Math.max(1, Math.floor(+$("#ow-qty").value || 0)),
    trade_date: +$("#ow-day").value || WL.days[WL.days.length - 1], order_type: OW.type, validity: OW.val, product: OW.prod, algo: $("#ow-algo").value, mode: $("#ow-mode").value };
  if (["LIMIT", "SL"].includes(OW.type)) b.limit_price = +$("#ow-price").value || null;
  if (["SL", "SL-M"].includes(OW.type)) b.trigger_price = +$("#ow-trig").value || null;
  return b;
}
async function estimate() {
  if ($("#ow").hidden || !OW.sym) return;
  const b = owBody();
  try {
    const r = await post("/api/exec/estimate", b), x = r.estimate;
    const margin = b.qty * (b.limit_price || x.expected_price);
    $("#ow-est").innerHTML = `Margin required <b>${inr2(margin)}</b> <span class="muted">(no leverage)</span><br>
      Charges ≈ <b>${inr2(x.entry_charges.total)}</b> now · round trip ≈ ${inr2(x.roundtrip_cost_rs)} (${n(x.roundtrip_cost_bps, 1)} bps)<br>
      Expected fill ${px(x.expected_price)} · spread ${n(2 * x.half_spread_bps, 1)} bps · impact ${n(x.impact_bps, 1)} bps · session open ${px(x.arrival_price)}
      ${r.guardrails.length ? `<br><span class="neg">${r.guardrails.map(esc).join("; ")}</span>` : ""}`;
  } catch (e) { $("#ow-est").innerHTML = `<span class="neg">${esc(e.message)}</span>`; }
}
async function submitOrder() {
  const b = owBody(), btn = $("#ow-go");
  if (b.trade_date !== WL.days[WL.days.length - 1] && !sessionStorage.histOk) {
    const ok = await confirmDialog("Historical session", `<p>This order will be simulated on the session of <b>${b.trade_date}</b>, not the latest one.</p>`, "Continue");
    if (!ok) return; sessionStorage.histOk = 1;
  }
  btn.disabled = true;
  try {
    const r = await post("/api/exec/orders", b);
    const good = ["FILLED", "PARTIALLY_FILLED"].includes(r.status);
    toast(`${b.side} ${b.qty} ${b.symbol}: ${r.status}${r.filled_qty ? ` · ${r.filled_qty} @ ${px(r.avg_price)}` : ""}${r.reject_reason && !good ? " — " + r.reject_reason : ""}`);
    if (good || r.status === "PENDING_APPROVAL") closeOrder();
    const cur = (location.hash.replace("#/", "") || "dashboard").split("?")[0];
    if (["orders", "positions", "funds", "dashboard"].includes(cur)) route();
  } catch (e) { toast(e.message); } finally { btn.disabled = false; }
}
$("#ow-go").onclick = submitOrder;
(() => { /* drag the order window by its header */
  let d = null; const w = $("#ow");
  $("#ow-h").addEventListener("mousedown", e => { if (e.target.closest(".ow-toggle")) return; d = { x: e.clientX - w.offsetLeft, y: e.clientY - w.offsetTop }; });
  document.addEventListener("mousemove", e => { if (!d) return; w.style.left = Math.max(0, e.clientX - d.x) + "px"; w.style.top = Math.max(0, e.clientY - d.y) + "px"; w.style.right = "auto"; });
  document.addEventListener("mouseup", () => d = null);
})();
document.addEventListener("click", e => { const b = e.target.closest("[data-buy],[data-sell]"); if (b) openOrder(b.dataset.buy || b.dataset.sell, b.dataset.buy ? "BUY" : "SELL", { qty: +b.dataset.qty || 1, product: b.dataset.prod }); });
const bsBtns = s => `<span class="act" style="display:inline-flex"><button class="b-buy" data-buy="${esc(s)}">B</button><button class="b-sell" data-sell="${esc(s)}">S</button></span>`;

/* ================================================================= DASHBOARD (account home) */
async function homePage() {
  const [a, h, m] = await Promise.all([api("/api/account"), api("/api/holdings"), api("/api/mkt/movers")]);
  const f = a.funds, open = a.positions.filter(p => p.qty !== 0);
  const hi = new Date().getHours();
  view.innerHTML = `
  <div class="muted" style="margin-bottom:10px">Good ${hi < 12 ? "morning" : hi < 17 ? "afternoon" : "evening"}, <b>${esc(AUTH.user.username)}</b> · market data as of ${m.asof} close · paper account</div>
  <div class="grid g3">
    <div class="card"><h3>Equity · margin available</h3><div class="big2">${inr2(f.available_margin)}</div>
      <div class="row muted small" style="margin-top:8px"><span>Margin used ${inr2(f.used_margin)}</span><span>Opening balance ${inr2(f.opening_balance)}</span></div>
      <div class="row" style="margin-top:10px"><a class="btn" href="#/funds">View funds</a></div></div>
    <div class="card"><h3>Positions P&amp;L ${basis("PAPER")}</h3><div class="big2 ${cls(f.realized_pnl + f.charges + f.unrealized_pnl)}">${inr2(f.realized_pnl + f.charges + f.unrealized_pnl)}</div>
      <div class="row muted small" style="margin-top:8px"><span>Realised ${inr2(f.realized_pnl)}</span><span>Charges ${inr2(f.charges)}</span><span>Open ${open.length}</span></div>
      <div class="row" style="margin-top:10px"><a class="btn" href="#/positions">View positions</a></div></div>
    <div class="card"><h3>Holdings ${basis("PAPER")}</h3><div class="big2 ${cls(h.pnl)}">${inr2(h.pnl)} <span class="small">${fmt.spct(h.pnl_pct)}</span></div>
      <div class="row muted small" style="margin-top:8px"><span>Current ${inr2(h.current)}</span><span>Invested ${inr2(h.invested)}</span><span>${h.rows.length} stocks</span></div>
      <div class="row" style="margin-top:10px"><a class="btn" href="#/holdings">View holdings</a></div></div></div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><h3>${esc(m.index.name)} <span><b>${px(m.index.level)}</b> <span class="${cls(m.index.change_pct)}">${fmt.spct(m.index.change_pct)}</span></span></h3><div id="hidx" class="chart sm"></div>
      <div class="row small" style="margin-top:6px"><span class="pos">▲ ${m.breadth.advances} advances</span><span class="neg">▼ ${m.breadth.declines} declines</span><span class="muted">${m.breadth.unchanged} unchanged</span></div>
      <div class="brk" style="margin-top:6px"><i style="flex:${m.breadth.advances};background:var(--green)"></i><i style="flex:${m.breadth.declines};background:var(--red)"></i></div></div>
    <div class="card"><h3>Most active (value)</h3>${m.active.map(x => `<div class="mini" data-chart="${esc(x.symbol)}">${symCell(x.symbol)}<span>${px(x.ltp)} <span class="${cls(x.change_pct)} small">${fmt.spct(x.change_pct)}</span></span><span class="muted small">₹${x.value_cr.toFixed(0)} cr</span></div>`).join("")}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Top gainers · NIFTY 500</h3>${m.gainers.map(x => `<div class="mini" data-chart="${esc(x.symbol)}">${symCell(x.symbol)}<span>${px(x.ltp)}</span><span class="pos">${fmt.spct(x.change_pct)}</span></div>`).join("")}</div>
    <div class="card"><h3>Top losers · NIFTY 500</h3>${m.losers.map(x => `<div class="mini" data-chart="${esc(x.symbol)}">${symCell(x.symbol)}<span>${px(x.ltp)}</span><span class="neg">${fmt.spct(x.change_pct)}</span></div>`).join("")}</div></div>
  <div class="card" style="margin-top:16px"><h3>Today's AI signals <a class="btn" href="#/live">Open Live AI Signals</a></h3><div class="hint">The AI sleeve ranks every stock before the open; open <b>Analytics → Live AI Signals</b> or <b>AI Intelligence</b> for picks, confidence and explanations.</div></div>`;
  plot("hidx", [candleTrace(m.index.x, m.index.y, m.index.name, {}, { width: 2 })], { showlegend: false });
  $$("[data-chart]").forEach(r => r.onclick = () => openChart(r.dataset.chart));
}

/* ================================================================= ORDERS */
async function ordersPage() {
  const tab = sessionStorage.ordTab || "open";
  const [o, t] = await Promise.all([api("/api/exec/orders?limit=500"), api("/api/exec/trades")]);
  const openS = new Set(["NEW", "SUBMITTED", "PENDING_APPROVAL"]);
  const open = o.orders.filter(x => openS.has(x.status)), done = o.orders.filter(x => !openS.has(x.status));
  const cols = [["Time", r => ts(r.ts).slice(11)], ["Type", r => `<span class="tag ${r.side === "BUY" || r.side === "EXIT" ? "b-buy" : "b-sell"}" style="color:#fff">${esc(sideName(r.side))}</span>`],
    ["Instrument", r => symCell(r.symbol, "NSE · " + r.mode)], ["Product", r => esc(r.strategy === "ai_intraday" ? "AI intraday" : "manual")],
    ["Qty", r => `${r.filled_qty} / ${r.qty}`], ["Avg price", r => px(r.avg_price)], ["Session", r => r.trade_date], ["Algo", r => esc(r.algo)], ["Status", r => stat(r.status)],
    ["", r => `<span class="small muted">${esc((r.reject_reason || "").slice(0, 90))}</span>`]];
  view.innerHTML = `<div class="tabs"><button data-t="open" class="${tab === "open" ? "on" : ""}">Open orders (${open.length})</button><button data-t="done" class="${tab === "done" ? "on" : ""}">Executed / closed (${done.length})</button>
      <button data-t="trades" class="${tab === "trades" ? "on" : ""}">Trade book (${t.length})</button></div>
    <div class="card">${tab === "open" ? table(cols.concat([["", r => can("trade") ? `<button class="btn" data-cancel="${r.id}">Cancel</button>` : ""]]), open)
      : tab === "done" ? table(cols.concat([["", r => `<button class="btn" data-life="${r.id}">Details</button>`]]), done, { h: 640 })
      : table([["Time", r => ts(r.bar_time)], ["Instrument", r => symCell(r.symbol)], ["Type", r => esc(sideName(r.side))], ["Qty", r => r.qty], ["Price", r => px(r.price)], ["Charges", r => inr2(r.charges)],
        ["Order", r => `#${r.order_id}`], ["Account", r => esc(r.mode)]], t, { h: 640 })}</div>
    <div class="hint">Orders are simulated on real NSE 1-minute bars of the chosen session (paper / shadow). Every order passes the data-quality gate, the independent risk check and execution guardrails.</div>`;
  $$(".tabs [data-t]").forEach(b => b.onclick = () => { sessionStorage.ordTab = b.dataset.t; route(); });
  $$("[data-cancel]").forEach(b => b.onclick = () => busy(b, async () => { await send("POST", `/api/exec/orders/${b.dataset.cancel}/cancel`); route(); }));
  $$("[data-life]").forEach(b => b.onclick = async () => {
    const x = await api(`/api/exec/orders/${b.dataset.life}`);
    confirmDialog(`Order #${x.id} · ${x.symbol} ${sideName(x.side)} ${x.qty}`, table([["Time", e => ts(e.ts)], ["Status", e => stat(e.status)], ["Detail", e => `<code class="small">${esc(e.detail)}</code>`]], x.events) +
      table([["Bar", f => ts(f.bar_time)], ["Qty", f => f.qty], ["Price", f => px(f.price)], ["Charges", f => inr2(f.charges)]], x.fills, { h: 220 }), "Close");
  });
}

/* ================================================================= POSITIONS */
async function positionsPage() {
  const a = await api("/api/account");
  const open = a.positions.filter(p => p.qty !== 0), closed = a.positions.filter(p => p.qty === 0);
  const tot = a.positions.reduce((s, p) => s + p.pnl, 0);
  const cols = [["Product", p => esc(p.strategy)], ["Instrument", p => symCell(p.symbol, "NSE")], ["Qty", p => `<span class="${p.qty > 0 ? "pos" : p.qty < 0 ? "neg" : "muted"}">${p.qty}</span>`],
    ["Avg", p => px(p.avg_price)], ["LTP", p => px(p.ltp)], ["P&L", p => `<span class="${cls(p.pnl)}">${inr2(p.pnl)}</span>`], ["Realised", p => inr2(p.realized_pnl)], ["Unrealised", p => inr2(p.unrealized_pnl)]];
  view.innerHTML = `<div class="grid g4">${kpi("Total P&L", `<span class="${cls(tot)}">${inr2(tot)}</span>`, "gross of charges", true)}${kpi("Open positions", open.length)}${kpi("Charges paid", inr2(-a.funds.charges))}${kpi("Margin used", inr2(a.funds.used_margin))}</div>
    <div class="card" style="margin-top:16px"><h3>Open positions ${open.length && can("trade") ? `<button class="btn" id="exitall">Exit all</button>` : ""}</h3>
      ${table(cols.concat([["", p => `<button class="btn" data-${p.qty > 0 ? "sell" : "buy"}="${esc(p.symbol)}" data-qty="${Math.abs(p.qty)}">Exit</button> ${bsBtns(p.symbol)}`]]), open)}</div>
    <div class="card" style="margin-top:16px"><h3>Closed positions</h3>${table(cols, closed, { h: 420 })}</div>
    <div class="hint">LTP = ${a.asof} close. Exiting opens the order window pre-filled with the opposite side and full quantity.</div>`;
  if ($("#exitall")) $("#exitall").onclick = async () => {
    const ok = await confirmDialog("Exit all positions", `<p>Market orders will be sent for ${open.length} open position(s) on the latest session.</p>`, "Exit all");
    if (!ok) return;
    for (const p of open) {
      const r = await post("/api/exec/orders", { client_order_id: "exit-" + Date.now().toString(36) + p.symbol.slice(0, 6), symbol: p.symbol, side: p.qty > 0 ? "SELL" : "BUY", qty: Math.abs(p.qty),
        trade_date: WL.days[WL.days.length - 1], order_type: "MARKET", mode: "paper", strategy: p.strategy === "AI intraday" ? "ai_intraday" : p.strategy });
      toast(`${p.symbol}: ${r.status}`);
    }
    route();
  };
}

/* ================================================================= HOLDINGS */
async function holdingsPage() {
  const h = await api("/api/holdings");
  view.innerHTML = `<div class="grid g4">${kpi("Current value", inr2(h.current), `as of ${h.asof}`, true)}${kpi("Invested", inr2(h.invested))}${kpi("Total P&L", `<span class="${cls(h.pnl)}">${inr2(h.pnl)}</span>`, fmt.spct(h.pnl_pct))}
      ${kpi("Day's P&L", `<span class="${cls(h.day_pnl)}">${inr2(h.day_pnl)}</span>`)}</div>
    <div class="card" style="margin-top:16px"><h3>Holdings (${h.rows.length}) ${basis("PAPER")}</h3>${table([["Instrument", r => symCell(r.symbol, r.sector)], ["Qty", r => r.qty],
      ["Avg cost", r => px(r.avg_price)], ["LTP", r => px(r.ltp)], ["Invested", r => inr2(r.invested)], ["Current", r => inr2(r.current)], ["P&L", r => `<span class="${cls(r.pnl)}">${inr2(r.pnl)}</span>`],
      ["Net chg", r => `<span class="${cls(r.pnl_pct)}">${fmt.spct(r.pnl_pct)}</span>`], ["Day chg", r => `<span class="${cls(r.day_change_pct)}">${fmt.spct(r.day_change_pct)}</span>`], ["Since", r => r.since], ["", r => bsBtns(r.symbol)]], h.rows, { h: 640 })}
      <div class="hint">${esc(h.basis)}.</div></div>
    <div class="grid g2" style="margin-top:16px"><div class="card"><h3>Allocation by stock</h3><div id="hal" class="chart sm"></div></div><div class="card"><h3>Allocation by sector</h3><div id="hsec" class="chart sm"></div></div></div>`;
  plot("hal", [{ type: "pie", labels: h.rows.map(r => r.symbol), values: h.rows.map(r => r.current), hole: .55, textinfo: "label" }], { showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 } });
  const sec = {}; h.rows.forEach(r => sec[r.sector] = (sec[r.sector] || 0) + r.current);
  plot("hsec", [{ type: "bar", orientation: "h", y: Object.keys(sec), x: Object.values(sec), marker: { color: C.teal } }], { margin: { l: 200 }, hovermode: "closest", showlegend: false });
}

/* ================================================================= FUNDS */
async function fundsPage() {
  const [a, p] = await Promise.all([api("/api/account"), api("/api/exec/positions")]);
  const f = a.funds;
  view.innerHTML = `<div class="grid g2">
    <div class="card"><h3>Equity segment ${basis("PAPER")}</h3><div class="big2">${inr2(f.available_margin)}</div><div class="muted small">Available margin</div>
      ${table([["", x => x[0]], ["", x => `<b>${x[1]}</b>`]], [["Opening balance", inr2(f.opening_balance)], ["Realised P&L", inr2(f.realized_pnl)], ["Charges (STT, exchange, SEBI, stamp, GST, brokerage)", inr2(f.charges)],
        ["Used margin", inr2(f.used_margin)], ["Unrealised P&L", inr2(f.unrealized_pnl)], ["Net worth", inr2(f.net_worth)]])}
      <div class="hint">${esc(f.margin_rule)}. Add / withdraw funds is not available: this is a paper account with fixed starting capital set by the risk limit <code>capital_rs</code>.</div></div>
    <div class="card"><h3>Ledger by account and strategy</h3>${table([["Account", r => esc(r.mode)], ["Strategy", r => esc(r.strategy === "ai_intraday" ? "AI intraday" : r.strategy)], ["Entry", r => esc(r.kind)],
      ["Amount", r => `<span class="${cls(r.amount)}">${inr2(r.amount)}</span>`]], p.ledger)}
      <div class="hint">Broker: <b>${esc(p.capabilities.adapter)}</b> · ${esc(p.capabilities.note)}</div></div></div>`;
}

/* ================================================================= CHARTS (TradingView Lightweight Charts + tool library) */
const IVS = [["1", "1m"], ["3", "3m"], ["5", "5m"], ["15", "15m"], ["30", "30m"], ["60", "1h"], ["D", "1D"]];
const IND_LIB = [["sma20", "SMA 20", "Trend", "#d97706"], ["sma50", "SMA 50", "Trend", PURP], ["ema9", "EMA 9", "Trend", "#0891b2"], ["ema21", "EMA 21", "Trend", "#db2777"], ["ema200", "EMA 200", "Trend", "#0f172a"],
  ["st", "Supertrend (10, 3)", "Trend", "#16a34a"], ["bb", "Bollinger Bands (20, 2)", "Volatility", "#64748b"], ["vwap", "VWAP (intraday)", "Volume", "#0ea5e9"], ["vol", "Volume", "Volume", "#94a3b8"],
  ["rsi", "RSI (14)", "Momentum", PURP], ["macd", "MACD (12, 26, 9)", "Momentum", "#2563eb"]];
const DRAW_TOOLS = [["cursor", "⌖", "Cursor (Esc)"], ["trend", "╱", "Trend line"], ["ray", "↗", "Ray (extends right)"], ["hline", "―", "Horizontal line"], ["vline", "│", "Vertical line"],
  ["rect", "▭", "Rectangle"], ["fib", "≡", "Fibonacci retracement"], ["measure", "⇕", "Measure price / % / bars"], ["text", "T", "Text note"], ["eraser", "⌫", "Eraser - click a drawing"]];
const TWO_CLICK = new Set(["trend", "ray", "rect", "fib", "measure"]);
const FIBS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
async function chartsPage() {
  const sym = (location.hash.split("?")[1] || sessionStorage.chartSym || curList()?.symbols[0] || "RELIANCE").toUpperCase();
  sessionStorage.chartSym = sym;
  const iv = sessionStorage.chartIv || "5";
  const q = (await api(`/api/mkt/quotes?syms=${sym}`)).quotes[sym] || {};
  let IND; try { IND = JSON.parse(localStorage.chartInd || "null"); } catch (e) { IND = null; }
  IND = IND || { sma20: true, sma50: true, vol: true };
  const dkey = "draw_" + sym;
  const DR = { tool: "cursor", items: [], pend: null, mouse: null };
  try { DR.items = JSON.parse(localStorage[dkey] || "[]"); } catch (e) { DR.items = []; }
  view.innerHTML = `<div class="card chartcard">
    <div class="ch-top">
      <div class="ch-id">${symLogo(sym, 34)}<b>${esc(sym)}</b> <span class="tag">NSE</span> <span class="ch-ltp">${px(q.ltp)}</span> ${chg(q.change, q.change_pct)}</div>
      <div class="seg sm" id="civ">${IVS.map(([v, l]) => `<button type="button" data-v="${v}" class="${v === iv ? "on" : ""}">${l}</button>`).join("")}</div>
      <div class="row"><div class="indwrap"><button class="btn" id="c-ind" type="button">ƒ Indicators <span class="cnt" id="c-indn"></span></button>
          <div class="indpop" id="indpop" hidden><input type="text" id="indq" placeholder="Search indicators"><div id="indlist"></div></div></div>
        <button class="btn ai-btn" id="c-ai" type="button">✦ AI</button><button class="bs-wide b-buy" type="button" data-buy="${esc(sym)}">Buy</button><button class="bs-wide b-sell" type="button" data-sell="${esc(sym)}">Sell</button></div>
    </div>
    <div class="ch-legend" id="cleg"></div>
    <div class="ch-wrap">
      <div class="ch-tools" id="ctools">${DRAW_TOOLS.map(([k, ic, t]) => `<button type="button" data-tool="${k}" title="${t}" class="${k === "cursor" ? "on" : ""}">${ic}</button>`).join("")}
        <span class="sep"></span><button type="button" id="c-undo" title="Undo last drawing">↶</button><button type="button" id="c-clear" title="Remove all drawings on ${esc(sym)}">🗑</button></div>
      <div class="ch-stage"><div id="cc" class="lwc"></div><canvas id="cdraw"></canvas><div class="ch-tip" id="ctip" hidden></div></div></div>
    <div class="ch-foot muted small"><span id="cinfo"></span><span>Tools on the left draw on the chart (saved per stock) · scroll or drag left for older history · charts by TradingView Lightweight Charts™</span></div></div>`;
  $$("#civ button").forEach(b => b.onclick = () => { sessionStorage.chartIv = b.dataset.v; route(); });
  $("#c-ai").onclick = () => aiPanel(sym);
  const el = $("#cc"), cv = $("#cdraw"), ctx = cv.getContext("2d"), th = TH();
  const intraday = iv !== "D";
  const chart = LightweightCharts.createChart(el, {
    autoSize: true, layout: { background: { type: "solid", color: th.bg }, textColor: th.text, fontFamily: "Segoe UI Variable Text, Segoe UI, system-ui", fontSize: 12 },
    grid: { vertLines: { color: th.grid }, horzLines: { color: th.grid } },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal, vertLine: { color: "#94a3b8", labelBackgroundColor: C.teal }, horzLine: { color: "#94a3b8", labelBackgroundColor: C.teal } },
    rightPriceScale: { borderColor: th.grid },
    timeScale: { borderColor: th.grid, timeVisible: intraday, secondsVisible: false, rightOffset: 6, barSpacing: intraday ? 7 : 9 },
    localization: { priceFormatter: p => p.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) },
  });
  let alive = true;
  const candle = chart.addCandlestickSeries({ upColor: "#16a34a", downColor: "#dc2626", borderUpColor: "#16a34a", borderDownColor: "#dc2626", wickUpColor: "#16a34a", wickDownColor: "#dc2626" });
  const lineS = (color, o = {}) => chart.addLineSeries(Object.assign({ color, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false }, o));
  const S = { sma20: lineS("#d97706"), sma50: lineS(PURP), ema9: lineS("#0891b2"), ema21: lineS("#db2777"), ema200: lineS(isTeal() ? th.strong : "#0f172a"), st: lineS("#16a34a", { lineWidth: 2 }),
    bbU: lineS("#94a3b8", { lineWidth: 1 }), bbM: lineS("#94a3b8", { lineWidth: 1, lineStyle: 2 }), bbL: lineS("#94a3b8", { lineWidth: 1 }), vwap: lineS("#0ea5e9", { lineStyle: 2 }),
    vol: chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false }),
    rsi: lineS(PURP, { priceScaleId: "rsi" }),
    macdH: chart.addHistogramSeries({ priceScaleId: "macd", lastValueVisible: false, priceLineVisible: false }), macd: lineS("#2563eb", { priceScaleId: "macd" }), macdS: lineS("#d97706", { priceScaleId: "macd" }) };
  [70, 30].forEach(v => S.rsi.createPriceLine({ price: v, color: "#cbd5e1", lineWidth: 1, lineStyle: 2, axisLabelVisible: false }));
  const D = { t: [], o: [], h: [], l: [], c: [], v: [], more: true, first: null, loading: false };
  const V = {};                                             /* computed indicator arrays, aligned with D */
  const tkey = i => intraday ? D.t[i] : new Date(D.t[i] * 1000).toISOString().slice(0, 10);
  const days = { "1": 3, "3": 6, "5": 10, "15": 20, "30": 40, "60": 60, D: 400 }[iv];
  /* ---- indicator maths ---- */
  const sma = (a, k) => { const o = new Array(a.length).fill(null); let s = 0; for (let i = 0; i < a.length; i++) { s += a[i]; if (i >= k) s -= a[i - k]; if (i >= k - 1) o[i] = s / k; } return o; };
  const ema = (a, k) => { const o = new Array(a.length).fill(null); if (a.length < k) return o; let e = a.slice(0, k).reduce((x, y) => x + y, 0) / k; o[k - 1] = e; const m = 2 / (k + 1); for (let i = k; i < a.length; i++) { e = a[i] * m + e * (1 - m); o[i] = e; } return o; };
  function compute() {
    const c = D.c, n = c.length;
    V.sma20 = sma(c, 20); V.sma50 = sma(c, 50); V.ema9 = ema(c, 9); V.ema21 = ema(c, 21); V.ema200 = ema(c, 200);
    V.bbM = V.sma20; V.bbU = new Array(n).fill(null); V.bbL = new Array(n).fill(null);
    for (let i = 19; i < n; i++) { let s = 0; for (let j = i - 19; j <= i; j++) s += (c[j] - V.sma20[i]) ** 2; const sd = Math.sqrt(s / 20); V.bbU[i] = V.sma20[i] + 2 * sd; V.bbL[i] = V.sma20[i] - 2 * sd; }
    V.vwap = new Array(n).fill(null);
    if (intraday) { let pv = 0, vv = 0, day = null; for (let i = 0; i < n; i++) { const d0 = Math.floor(D.t[i] / 86400); if (d0 !== day) { day = d0; pv = 0; vv = 0; } pv += (D.h[i] + D.l[i] + c[i]) / 3 * D.v[i]; vv += D.v[i]; V.vwap[i] = vv ? pv / vv : c[i]; } }
    V.rsi = new Array(n).fill(null);
    if (n > 15) { let g = 0, l = 0; for (let i = 1; i <= 14; i++) { const d = c[i] - c[i - 1]; if (d > 0) g += d; else l -= d; } g /= 14; l /= 14; V.rsi[14] = 100 - 100 / (1 + (l ? g / l : 100));
      for (let i = 15; i < n; i++) { const d = c[i] - c[i - 1]; g = (g * 13 + Math.max(d, 0)) / 14; l = (l * 13 + Math.max(-d, 0)) / 14; V.rsi[i] = 100 - 100 / (1 + (l ? g / l : 100)); } }
    const e12 = ema(c, 12), e26 = ema(c, 26); V.macd = c.map((_, i) => e12[i] != null && e26[i] != null ? e12[i] - e26[i] : null);
    const st0 = V.macd.findIndex(x => x != null); V.macdS = new Array(n).fill(null);
    if (st0 >= 0) { const sg = ema(V.macd.slice(st0), 9); sg.forEach((x, i) => V.macdS[st0 + i] = x); }
    V.macdH = V.macd.map((x, i) => x != null && V.macdS[i] != null ? x - V.macdS[i] : null);
    V.st = new Array(n).fill(null); V.stUp = new Array(n).fill(true);
    if (n > 11) { let atr = 0, ub = 0, lb = 0, up = true;
      for (let i = 1; i < n; i++) { const tr = Math.max(D.h[i] - D.l[i], Math.abs(D.h[i] - c[i - 1]), Math.abs(D.l[i] - c[i - 1]));
        if (i <= 10) { atr += tr / 10; if (i < 10) continue; } else atr = (atr * 9 + tr) / 10;
        const mid = (D.h[i] + D.l[i]) / 2, bu = mid + 3 * atr, bl = mid - 3 * atr;
        if (i === 10) { ub = bu; lb = bl; up = c[i] >= mid; } else { ub = (bu < ub || c[i - 1] > ub) ? bu : ub; lb = (bl > lb || c[i - 1] < lb) ? bl : lb; up = up ? c[i] >= lb : c[i] > ub; }
        V.st[i] = up ? lb : ub; V.stUp[i] = up; } }
  }
  const pts = (arr, colorFn) => arr.map((v, i) => v == null ? null : Object.assign({ time: tkey(i), value: v }, colorFn ? { color: colorFn(i) } : {})).filter(Boolean);
  function layout() {
    const panes = ["vol", "rsi", "macd"].filter(k => IND[k]), h = 0.16, n = panes.length;
    chart.priceScale("right").applyOptions({ scaleMargins: { top: 0.06, bottom: n ? n * h + 0.04 : 0.06 } });
    panes.forEach((k, i) => { const bottom = (n - 1 - i) * h; chart.priceScale(k).applyOptions({ scaleMargins: { top: 1 - bottom - h + 0.02, bottom } }); });
    $("#c-indn").textContent = Object.values(IND).filter(Boolean).length || "";
  }
  function draw() {
    compute();                                              /* before setData: setData can fire the crosshair legend at once */
    candle.setData(D.t.map((_, i) => ({ time: tkey(i), open: D.o[i], high: D.h[i], low: D.l[i], close: D.c[i] })));
    ["sma20", "sma50", "ema9", "ema21", "ema200", "rsi", "macd", "macdS"].forEach(k => S[k].setData(IND[k === "macdS" ? "macd" : k] ? pts(V[k]) : []));
    ["bbU", "bbM", "bbL"].forEach(k => S[k].setData(IND.bb ? pts(V[k]) : []));
    S.vwap.setData(IND.vwap && intraday ? pts(V.vwap) : []);
    S.st.setData(IND.st ? pts(V.st, i => V.stUp[i] ? "#16a34a" : "#dc2626") : []);
    S.vol.setData(IND.vol ? D.t.map((_, i) => ({ time: tkey(i), value: D.v[i], color: D.c[i] >= D.o[i] ? "#16a34a40" : "#dc262640" })) : []);
    S.macdH.setData(IND.macd ? pts(V.macdH, i => V.macdH[i] >= 0 ? "#16a34a80" : "#dc262680") : []);
    layout();
  }
  async function load(before) {
    D.loading = true;
    const r = await api(`/api/mkt/candles?sym=${sym}&interval=${iv}&days=${days}${before ? `&before=${before}` : ""}`);
    D.t = r.t.concat(D.t); D.o = r.open.concat(D.o); D.h = r.high.concat(D.h); D.l = r.low.concat(D.l); D.c = r.close.concat(D.c); D.v = r.volume.concat(D.v);
    D.more = r.more; D.first = r.first; D.loading = false;
    draw();
    if ($("#cinfo")) $("#cinfo").textContent = `${D.t.length.toLocaleString("en-IN")} bars loaded · from ${D.first} · as of ${WL.asof || ""} · IST`;
  }
  const legend = i => {
    if (!D.t.length || !$("#cleg") || !V.sma20 || V.sma20.length !== D.t.length) return;   /* indicators not computed for this data yet */
    if (i == null || i < 0 || i >= D.t.length) i = D.t.length - 1;
    const c = D.c[i] - D.o[i], cp = 100 * c / D.o[i];
    const when = intraday ? new Date(D.t[i] * 1000).toISOString().slice(0, 16).replace("T", " ") : tkey(i);
    const f = v => v == null ? "–" : px(v);
    const extra = IND_LIB.filter(([k]) => IND[k] && k !== "vol").map(([k, name, , col]) => {
      const v = k === "bb" ? `${f(V.bbU[i])} / ${f(V.bbL[i])}` : k === "macd" ? `${f(V.macd[i])} · sig ${f(V.macdS[i])}` : k === "rsi" ? (V.rsi[i] == null ? "–" : V.rsi[i].toFixed(1)) : f(V[k][i]);
      return `<span class="lg"><i style="background:${k === "st" ? (V.stUp[i] ? "#16a34a" : "#dc2626") : col}"></i>${name.replace(/ \(.*\)/, "")} <b>${v}</b></span>`; }).join("");
    $("#cleg").innerHTML = `<span class="muted">${when}</span> O <b>${px(D.o[i])}</b> H <b>${px(D.h[i])}</b> L <b>${px(D.l[i])}</b> C <b>${px(D.c[i])}</b>
      <span class="${cls(c)}">${c >= 0 ? "+" : ""}${px(c)} (${cp.toFixed(2)}%)</span> <span class="muted">Vol ${Math.round(D.v[i]).toLocaleString("en-IN")}</span>${extra}`;
  };
  chart.subscribeCrosshairMove(p => { try { if (!p || !p.time) return legend(null); const i = D.t.findIndex((_, k) => tkey(k) === p.time); legend(i); } catch (e) { reportError("chart.legend", e); } });
  chart.timeScale().subscribeVisibleLogicalRangeChange(async r => {
    if (!r || D.loading || !D.more || r.from > 20) return;
    const keep = chart.timeScale().getVisibleLogicalRange();
    const before = intraday ? new Date(D.t[0] * 1000).toISOString().slice(0, 10) : D.first;
    const n0 = D.t.length;
    await load(before);
    const added = D.t.length - n0;
    if (keep && alive) chart.timeScale().setVisibleLogicalRange({ from: keep.from + added, to: keep.to + added });
  });
  /* ---- indicators library ---- */
  const indList = () => {
    const f = $("#indq").value.trim().toLowerCase(); const groups = {};
    IND_LIB.filter(([, n2, g]) => !f || n2.toLowerCase().includes(f) || g.toLowerCase().includes(f)).forEach(x => (groups[x[2]] = groups[x[2]] || []).push(x));
    $("#indlist").innerHTML = Object.entries(groups).map(([g, xs]) => `<div class="indg">${g}</div>` + xs.map(([k, n2, , col]) => `<label class="indrow"><input type="checkbox" data-ind="${k}" ${IND[k] ? "checked" : ""}><i style="background:${col}"></i>${n2}</label>`).join("")).join("") || `<div class="hint">No indicator matches</div>`;
    $$("#indlist [data-ind]").forEach(c => c.onchange = () => { IND[c.dataset.ind] = c.checked; localStorage.chartInd = JSON.stringify(IND); draw(); legend(null); });
  };
  $("#c-ind").onclick = e => { e.stopPropagation(); $("#indpop").hidden = !$("#indpop").hidden; if (!$("#indpop").hidden) { indList(); $("#indq").focus(); } };
  $("#indpop").onclick = e => e.stopPropagation(); $("#indq").oninput = indList;
  const closePop = () => { if ($("#indpop")) $("#indpop").hidden = true; };
  document.addEventListener("click", closePop);
  /* ---- drawing tools (overlay canvas; anchors are stored as time + price so they survive interval changes) ---- */
  const ts_ = chart.timeScale();
  const t2x = t => { const T = D.t, n = T.length; if (n < 2) return null; let lg;
    if (t <= T[0]) lg = (t - T[0]) / ((T[1] - T[0]) || 60); else if (t >= T[n - 1]) lg = n - 1 + (t - T[n - 1]) / ((T[n - 1] - T[n - 2]) || 60);
    else { let lo = 0, hi = n - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T[m] <= t) lo = m; else hi = m; } lg = lo + (t - T[lo]) / (T[hi] - T[lo]); }
    return ts_.logicalToCoordinate(lg); };
  const x2t = x => { const T = D.t, n = T.length, lg = ts_.coordinateToLogical(x); if (lg == null || n < 2) return null;
    if (lg <= 0) return T[0] + lg * (T[1] - T[0]); if (lg >= n - 1) return T[n - 1] + (lg - (n - 1)) * (T[n - 1] - T[n - 2]);
    const i = Math.floor(lg); return T[i] + (lg - i) * (T[i + 1] - T[i]); };
  const x2bar = x => ts_.coordinateToLogical(x);
  const p2y = p => candle.priceToCoordinate(p), y2p = y => candle.coordinateToPrice(y);
  const XY = a => ({ x: t2x(a.t), y: p2y(a.p) });
  const saveDr = () => { try { localStorage[dkey] = JSON.stringify(DR.items); } catch (e) { } };
  const paneW = () => el.clientWidth - chart.priceScale("right").width(), paneH = () => el.clientHeight - ts_.height();
  const segDist = (p, a, b) => { const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy; let u = L ? ((p.x - a.x) * dx + (p.y - a.y) * dy) / L : 0; u = Math.max(0, Math.min(1, u)); return Math.hypot(p.x - a.x - u * dx, p.y - a.y - u * dy); };
  function hit(it, p) {
    const a = XY(it.a), b = it.b ? XY(it.b) : null; if (a.x == null || a.y == null) return 1e9;
    if (it.type === "hline") return Math.abs(p.y - a.y); if (it.type === "vline") return Math.abs(p.x - a.x);
    if (it.type === "text") return (Math.abs(p.x - a.x - 30) < 50 && Math.abs(p.y - a.y) < 12) ? 0 : 1e9;
    if (!b || b.x == null) return 1e9;
    if (it.type === "rect" || it.type === "measure" || it.type === "fib") { const inside = p.x >= Math.min(a.x, b.x) - 4 && p.x <= Math.max(a.x, b.x) + 4 && p.y >= Math.min(a.y, b.y) - 4 && p.y <= Math.max(a.y, b.y) + 4; return inside ? 0 : 1e9; }
    return segDist(p, a, b);
  }
  function paint(it, ghost) {
    const a = XY(it.a), b = it.b ? XY(it.b) : null, W = paneW(), H = paneH(); if (a.x == null || a.y == null) return;
    const col = it.type === "measure" ? PURP : "#2563eb";
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.6; ctx.setLineDash(ghost ? [5, 4] : []); ctx.font = "600 11px Segoe UI, system-ui";
    const lineTo = (x1, y1, x2, y2) => { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); };
    const dot = (x, y) => { ctx.beginPath(); ctx.arc(x, y, 3, 0, 7); ctx.fill(); };
    const tag = (txt, x, y, bg = col) => { const w = ctx.measureText(txt).width + 10; x = Math.min(x, W - w - 2); ctx.fillStyle = bg; ctx.fillRect(x, y - 9, w, 18); ctx.fillStyle = "#fff"; ctx.fillText(txt, x + 5, y + 4); ctx.fillStyle = col; };
    if (it.type === "hline") { lineTo(0, a.y, W, a.y); tag(px(it.a.p), W - 70, a.y); return; }
    if (it.type === "vline") { lineTo(a.x, 0, a.x, H); return; }
    if (it.type === "text") { dot(a.x, a.y); tag(it.text || "note", a.x + 8, a.y, "#0f172a"); return; }
    if (!b || b.x == null || b.y == null) return;
    if (it.type === "trend") { lineTo(a.x, a.y, b.x, b.y); dot(a.x, a.y); dot(b.x, b.y); }
    if (it.type === "ray") { const dx = b.x - a.x, dy = b.y - a.y; let ex = b.x, ey = b.y; if (dx > 0.5) { ex = W; ey = a.y + dy * (W - a.x) / dx; } lineTo(a.x, a.y, ex, ey); dot(a.x, a.y); dot(b.x, b.y); }
    if (it.type === "rect") { ctx.fillStyle = "#2563eb14"; ctx.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y); }
    if (it.type === "fib") { const x0 = Math.min(a.x, b.x); ctx.setLineDash([]);
      FIBS.forEach((f, k) => { const p = it.b.p + (it.a.p - it.b.p) * f, y = p2y(p); if (y == null) return; ctx.strokeStyle = ["#64748b", "#dc2626", "#d97706", "#16a34a", "#0891b2", "#2563eb", "#64748b"][k]; ctx.lineWidth = 1.2; lineTo(x0, y, W, y);
        ctx.fillStyle = ctx.strokeStyle; ctx.fillText(`${f.toFixed(3)}  ${px(p)}`, x0 + 4, y - 4); });
      ctx.strokeStyle = "#94a3b8"; ctx.setLineDash([4, 4]); lineTo(a.x, a.y, b.x, b.y); }
    if (it.type === "measure") { const up = it.b.p >= it.a.p; ctx.fillStyle = up ? "#16a34a1c" : "#dc26261c"; ctx.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); ctx.strokeStyle = up ? "#16a34a" : "#dc2626"; ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
      const d = it.b.p - it.a.p, bars = Math.round(Math.abs((x2bar(b.x) || 0) - (x2bar(a.x) || 0)));
      tag(`${d >= 0 ? "+" : ""}${px(d)} (${(100 * d / it.a.p).toFixed(2)}%) · ${bars} bars`, (a.x + b.x) / 2 - 70, Math.min(a.y, b.y) - 12, up ? "#16a34a" : "#dc2626"); }
  }
  function render() {
    const dpr = window.devicePixelRatio || 1, w = el.clientWidth, h = el.clientHeight;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); cv.style.width = w + "px"; cv.style.height = h + "px"; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    if (!D.t.length) return;
    ctx.save(); ctx.beginPath(); ctx.rect(0, 0, paneW(), paneH()); ctx.clip();
    DR.items.forEach(it => paint(it, false));
    if (DR.pend && DR.mouse) paint({ type: DR.pend.type, a: DR.pend.a, b: DR.mouse }, true);
    ctx.restore();
  }
  const loop = () => { if (!alive) return; render(); requestAnimationFrame(loop); };
  const setTool = k => { DR.tool = k; DR.pend = null; cv.style.pointerEvents = k === "cursor" ? "none" : "auto"; cv.style.cursor = k === "eraser" ? "not-allowed" : k === "cursor" ? "default" : "crosshair";
    $$("#ctools [data-tool]").forEach(b => b.classList.toggle("on", b.dataset.tool === k));
    const tip = { trend: "Click two points", ray: "Click two points - the line extends to the right", hline: "Click a price level", vline: "Click a time", rect: "Click two opposite corners", fib: "Click the swing start, then the swing end", measure: "Click two points to measure", text: "Click where the note goes", eraser: "Click a drawing to remove it" }[k];
    $("#ctip").hidden = !tip; $("#ctip").textContent = tip || ""; };
  $$("#ctools [data-tool]").forEach(b => b.onclick = () => setTool(b.dataset.tool));
  const at = e => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; return { x, y, t: x2t(x), p: y2p(y) }; };
  cv.addEventListener("mousemove", e => { const m = at(e); DR.mouse = m.t == null || m.p == null ? null : { t: m.t, p: m.p }; });
  cv.addEventListener("click", async e => {
    const m = at(e); if (m.t == null || m.p == null || m.x > paneW() || m.y > paneH()) return;
    const pt = { t: m.t, p: m.p }, k = DR.tool;
    if (k === "eraser") { let best = -1, bd = 9; DR.items.forEach((it, i) => { const d = hit(it, m); if (d < bd) { bd = d; best = i; } }); if (best >= 0) { DR.items.splice(best, 1); saveDr(); } return; }
    if (k === "hline" || k === "vline") { DR.items.push({ type: k, a: pt }); saveDr(); setTool("cursor"); return; }
    if (k === "text") { setTool("cursor"); const v = await confirmDialog("Text note", `<label class="ctl">Note<input type="text" name="text" maxlength="60" placeholder="e.g. breakout level"></label>`, "Add");
      if (v && v.text.trim()) { DR.items.push({ type: "text", a: pt, text: v.text.trim().slice(0, 60) }); saveDr(); } return; }
    if (TWO_CLICK.has(k)) { if (!DR.pend) DR.pend = { type: k, a: pt }; else { DR.items.push({ type: k, a: DR.pend.a, b: pt }); saveDr(); setTool("cursor"); } }
  });
  $("#c-undo").onclick = () => { DR.items.pop(); saveDr(); };
  $("#c-clear").onclick = async () => { if (!DR.items.length) return; const ok = await confirmDialog("Remove all drawings", `<p>Delete ${DR.items.length} drawing(s) on ${esc(sym)}?</p>`, "Remove"); if (ok) { DR.items = []; saveDr(); } };
  const onKey = e => { if (e.key === "Escape" && DR.tool !== "cursor") { e.stopPropagation(); setTool("cursor"); } };
  document.addEventListener("keydown", onKey, true);
  const prev = cleanup;
  cleanup = () => { alive = false; document.removeEventListener("keydown", onKey, true); document.removeEventListener("click", closePop); if (prev) prev(); chart.remove(); };
  await load();
  legend(null);
  chart.timeScale().scrollToRealTime();
  requestAnimationFrame(loop);
  if (sessionStorage.openAi === sym) { delete sessionStorage.openAi; aiPanel(sym); }
}

/* ================================================================= AI SIGNAL DRAWER (per symbol) */
async function aiPanel(sym, day) {
  let d = $("#aip");
  if (!d) { d = document.createElement("aside"); d.id = "aip"; document.body.appendChild(d); }
  d.hidden = false;
  d.innerHTML = `<div class="aip-h"><div><span class="ai-dot">✦</span> <b>AI signal · ${esc(sym)}</b></div><button class="btn ghost" id="aip-x" type="button">✕</button></div><div class="aip-b"><div class="loader">Running the models for ${esc(sym)}…</div></div>`;
  $("#aip-x").onclick = () => d.hidden = true;
  let r;
  try { r = await api(`/api/ai/symbol?sym=${encodeURIComponent(sym)}${day ? `&day=${day}` : ""}`); }
  catch (e) { $("#aip .aip-b").innerHTML = `<div class="neg">${esc(e.message)}</div>`; return; }
  const dd = String(r.trade_date).replace(/(\d{4})(\d{2})(\d{2})/, "$3 $2 $1").split(" ");
  const dateTxt = `${dd[0]}-${dd[1]}-${dd[2]}`;
  const sigCls = { INTRADAY: "sig-buy", SELL: "sig-sell", WATCH: "sig-watch", HOLD: "sig-hold", "NO SIGNAL": "sig-hold" }[r.signal] || "sig-hold";
  const sigTxt = { INTRADAY: "AI TRADE TODAY", WATCH: "ON WATCH", HOLD: "HOLD · NO TRADE", "NO SIGNAL": "NOT COVERED" }[r.signal] || r.signal;
  const days = (WL.days || []).slice().reverse();
  let html = `<div class="row" style="justify-content:space-between"><span class="sigbadge ${sigCls}">${esc(sigTxt)}</span>
      <select id="aip-day">${days.map(x => `<option value="${x}" ${x === r.trade_date ? "selected" : ""}>${String(x).replace(/(\d{4})(\d{2})(\d{2})/, "$3-$2-$1")}</option>`).join("")}</select></div>
    <div class="muted small" style="margin-top:6px">Session ${dateTxt} · ${esc(r.model)}</div>`;
  if (!r.covered) {
    html += `<div class="callout" style="margin-top:12px">${esc(r.reason)}</div>`;
  } else {
    const c = r.confidence;
    html += `<div class="aip-kpis">
        <div><span class="l">Confidence</span><b>${(100 * c.confidence).toFixed(0)}%</b><span class="muted small">models agree ${(100 * c.agreement).toFixed(0)}%</span></div>
        <div><span class="l">AI score</span><b>Top ${Math.max(1, Math.round(100 * (1 - r.score_pct)))}%</b><span class="muted small">of today's scored stocks</span></div>
        <div><span class="l">Hist. win rate</span><b>${c.hist_win_rate_decile == null ? "–" : (100 * c.hist_win_rate_decile).toFixed(1) + "%"}</b><span class="muted small">for this score band</span></div>
        <div><span class="l">Market regime</span><b>${esc(r.regime.label)}</b><span class="muted small">RL capital ${(100 * r.regime.rl_exposure).toFixed(0)}%</span></div></div>
      ${c.ood_flag ? `<div class="callout bad">Unusual inputs today (out of the training distribution) - confidence halved.</div>` : ""}
      <h4>Model votes</h4>${Object.entries(r.models).map(([k, v]) => `<div class="mv"><span>${esc(k)}</span><div class="bar"><i style="width:${(100 * v.percentile).toFixed(0)}%;background:#2563eb"></i></div><b>${(100 * v.percentile).toFixed(0)}</b></div>`).join("")}
      <h4>Why (TreeSHAP drivers of the LightGBM forecast)</h4>${r.top_features.map(f => { const w = Math.min(100, Math.abs(f.contribution) * 1e4 * 2); return `<div class="shap-r"><code>${esc(f.feature)}</code><div class="bar"><i style="width:${w}%;background:${f.contribution > 0 ? "#16a34a" : "#dc2626"}"></i></div><span>${(f.contribution * 1e4).toFixed(1)} bps</span></div>`; }).join("")}
      <div class="small" style="margin-top:8px">${esc(r.explanation)}</div>
      ${r.risk ? `<h4>Risk check</h4><div class="row">${stat(r.risk.decision)} <span class="small">${r.risk.approved_qty} of ${r.risk.requested_qty} shares approved</span></div>` : ""}`;
  }
  html += `<h4>Last ${r.history.length} sessions</h4><div id="aip-hist" style="height:150px"></div>
    <div class="muted small">Bar = AI score percentile that morning; dot = the AI traded it (green/red = trade result after costs).</div>
    <div class="muted small" style="margin-top:10px">${esc(r.basis)} · versions ${esc(Object.entries(r.model_versions).filter(([k]) => ["LightGBM", "MLP", "LSTM", "DQN sizer"].includes(k)).map(([k, v]) => k + " " + v).join(", "))}</div>
    <div class="row" style="margin-top:12px"><a class="btn" href="#/ai">AI Intelligence Center</a>${bsBtns(sym)}</div>`;
  $("#aip .aip-b").innerHTML = html;
  $("#aip-day").onchange = () => aiPanel(sym, +$("#aip-day").value);
  const H = r.history;
  if (H.length) plot("aip-hist", [{ type: "bar", x: H.map(h => String(h.date)), y: H.map(h => 100 * h.score_pct), marker: { color: H.map(h => h.date === r.trade_date ? "#2563eb" : "#c3d6fb") }, name: "score pct" },
    { type: "scatter", mode: "markers", x: H.filter(h => h.selected).map(h => String(h.date)), y: H.filter(h => h.selected).map(() => 104), marker: { size: 9, color: H.filter(h => h.selected).map(h => h.ai_trade_net_pct >= 0 ? "#16a34a" : "#dc2626") },
      text: H.filter(h => h.selected).map(h => `AI trade ${h.ai_trade_net_pct >= 0 ? "+" : ""}${h.ai_trade_net_pct.toFixed(2)}%`), hoverinfo: "text+x", name: "AI traded" }],
    { margin: { l: 30, r: 6, t: 6, b: 30 }, xaxis: { type: "category", showticklabels: false }, yaxis: { range: [0, 110], ticksuffix: "" }, showlegend: false, hovermode: "closest" });
}

/* ================================================================= MARKETS (all NIFTY 500 symbols) */
async function marketsPage() {
  const u = await api("/api/mkt/universe");
  const sectors = [...new Set(u.rows.map(r => r.sector))].sort();
  view.innerHTML = `<div class="grid g4">${kpi("Symbols", u.n, "NIFTY 500 constituents in the data", true)}${kpi("With 1-minute history", u.with_minute, "every symbol: Oct 2021 → Oct 2026")}
      ${kpi("Advances / declines", `<span class="pos">${u.rows.filter(r => r.change_pct > 0).length}</span> / <span class="neg">${u.rows.filter(r => r.change_pct < 0).length}</span>`, `session ${u.asof}`)}
      ${kpi("Traded value", "₹" + Math.round(u.rows.reduce((s, r) => s + (r.value_cr || 0), 0)).toLocaleString("en-IN") + " cr", "sum over all symbols")}</div>
    <div class="card" style="margin-top:16px"><h3><span>All NIFTY 500 stocks</span><span class="row"><input type="text" id="mq" placeholder="Filter symbol or company" style="width:220px">
      <select id="msec"><option value="">All sectors</option>${sectors.map(s => `<option>${esc(s)}</option>`).join("")}</select></span></h3>
      <div id="mtab"></div></div>`;
  let sortK = "value_cr", asc = false;
  const draw = () => {
    const q = $("#mq").value.trim().toUpperCase(), sec = $("#msec").value;
    let rows = u.rows.filter(r => (!q || r.symbol.includes(q) || r.company.toUpperCase().includes(q)) && (!sec || r.sector === sec));
    rows = rows.slice().sort((a, b) => ((a[sortK] ?? -1e18) > (b[sortK] ?? -1e18) ? 1 : -1) * (asc ? 1 : -1));
    const H = (k, l) => `<th class="sort" data-k="${k}">${l}${sortK === k ? (asc ? " ▲" : " ▼") : ""}</th>`;
    $("#mtab").innerHTML = `<div class="tblwrap" style="max-height:640px"><table><thead><tr>${H("symbol", "Symbol")}${H("company", "Company")}${H("sector", "Sector")}${H("ltp", "LTP")}${H("change_pct", "Chg %")}${H("volume", "Volume")}${H("value_cr", "Value ₹ cr")}<th>1-minute data</th><th></th></tr></thead><tbody>
      ${rows.map(r => `<tr class="click" data-open="${esc(r.symbol)}"><td>${symCell(r.symbol)}</td><td class="small">${esc(r.company)}</td><td class="small muted">${esc(r.sector)}</td><td>${px(r.ltp)}</td>
        <td class="${cls(r.change_pct)}">${fmt.spct(r.change_pct)}</td><td>${Math.round(r.volume).toLocaleString("en-IN")}</td><td>${(r.value_cr || 0).toFixed(1)}</td>
        <td class="small muted">${r.minute_from ? `${r.minute_from} → ${r.minute_to}` : "–"}</td>
        <td><span class="act" style="display:inline-flex"><button class="b-ic ai-btn" data-ai="${esc(r.symbol)}" style="padding:5px 8px">✦ AI</button><button class="b-buy" data-buy="${esc(r.symbol)}">B</button><button class="b-sell" data-sell="${esc(r.symbol)}">S</button></span></td></tr>`).join("")}</tbody></table></div>
      <div class="hint">${rows.length} of ${u.n} symbols · click a row for its 1-minute chart</div>`;
    $$("#mtab th.sort").forEach(th => th.onclick = () => { asc = sortK === th.dataset.k ? !asc : false; sortK = th.dataset.k; draw(); });
    $$("#mtab [data-open]").forEach(tr => tr.onclick = e => { if (!e.target.closest("button")) { sessionStorage.chartIv = "1"; openChart(tr.dataset.open); } });
  };
  $("#mq").oninput = draw; $("#msec").onchange = draw; draw();
}
document.addEventListener("click", e => { const a = e.target.closest("[data-ai]"); if (a) { e.stopPropagation(); aiPanel(a.dataset.ai); } });
ROUTES.markets = ["Markets · NIFTY 500", marketsPage];

/* ---------------- Security Center: trading PIN card ---------------- */
const _secPage = ROUTES.security[1];
ROUTES.security[1] = async function () {
  await _secPage();
  const me = await api("/api/auth/me");
  const card = document.createElement("div"); card.className = "card"; card.style.marginBottom = "16px";
  card.innerHTML = `<h3>Login PIN &amp; device security ${stat(me.pin_set ? "PIN SET" : "NO PIN")}</h3>
    <div class="hint">A 6-digit PIN is asked after your password when no authenticator app is enrolled, and unlocks the screen after 10 minutes of inactivity (or <span class="kbd">Alt+L</span>). Five wrong unlock attempts end the session.</div>
    <div class="row" style="margin-top:10px"><button class="btn pri" id="pinset">${me.pin_set ? "Change PIN" : "Set PIN"}</button>${me.pin_set ? `<button class="btn" id="pinrm">Remove PIN</button>` : ""}
      <button class="btn" id="secall">Log out of all devices</button></div>
    <div class="hint" style="margin-top:10px"><b>Recent sign-ins:</b> ${me.recent_logins.map(l => `${ts(l.ts)} from ${esc(l.ip)}`).join(" · ") || "–"}</div>`;
  view.prepend(card);
  $("#pinset").onclick = async () => {
    const v = await confirmDialog(me.pin_set ? "Change PIN" : "Set PIN", `<label class="ctl">Account password<input type="password" name="password" autocomplete="current-password"></label>
      <label class="ctl">New 6-digit PIN<input type="password" name="pin" inputmode="numeric" maxlength="6" autocomplete="off"></label>`, "Save PIN");
    if (v) try { await post("/api/auth/pin", { password: v.password, pin: v.pin }); AUTH.pinSet = true; toast("PIN saved"); route(); } catch (e) { toast(e.message); }
  };
  if ($("#pinrm")) $("#pinrm").onclick = async () => {
    const v = await confirmDialog("Remove PIN", `<label class="ctl">Account password<input type="password" name="password" autocomplete="current-password"></label>`, "Remove");
    if (v) try { await post("/api/auth/pin/remove", { password: v.password }); AUTH.pinSet = false; toast("PIN removed"); route(); } catch (e) { toast(e.message); }
  };
  $("#secall").onclick = () => $("#logoutall-btn").click();
};
if (sessionStorage.locked) setTimeout(() => { if (AUTH.token) lockScreen(); }, 1500);
window.addEventListener("hashchange", () => { const a = document.getElementById("aip"); if (a) a.hidden = true; });
