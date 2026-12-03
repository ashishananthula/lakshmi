/* Lakshmi Terminal - operations pages (portfolio, AI, risk control, execution, strategy lab, data quality,
   audit & compliance, security center, system health) + sign-in. Every number comes from the backend API. */
const send = (method, p, body) => api(p, { method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const BASIS = { BACKTEST: "b", SIMULATED: "a", PAPER: "g", SHADOW: "a", LIVE: "r", BENCHMARK: "b", HISTORICAL: "b" };
const basis = b => { const k = String(b || "").split(" ")[0].toUpperCase(); return `<span class="badge ${BASIS[k] || "b"}" title="${esc(b)}">${esc(k || "DATA")}</span>`; };
const stat = s => `<span class="st st-${String(s).toLowerCase().replace(/[^a-z_]/g, "")}">${esc(s)}</span>`;
const ts = s => s ? esc(String(s).replace("T", " ").slice(0, 19)) : "–";
const n = (v, d = 2) => v == null ? "–" : Number(v).toFixed(d);
function table(cols, rows, opt = {}) {
  return `<div class="tblwrap" ${opt.h ? `style="max-height:${opt.h}px"` : ""}><table><thead><tr>${cols.map(c => `<th>${c[0]}</th>`).join("")}</tr></thead><tbody>
    ${rows.length ? rows.map(r => `<tr>${cols.map(c => `<td>${c[1](r)}</td>`).join("")}</tr>`).join("") : `<tr><td colspan="${cols.length}" class="muted">No records yet</td></tr>`}</tbody></table></div>`;
}
function confirmDialog(title, html, okText = "Confirm") {
  return new Promise(res => {
    $("#m-title").textContent = title; $("#m-body").innerHTML = html; $("#m-ok").textContent = okText; $("#modal").hidden = false;
    const close = v => { $("#modal").hidden = true; $("#m-ok").onclick = $("#m-cancel").onclick = null; res(v); };
    $("#m-cancel").onclick = () => close(false);
    $("#m-ok").onclick = () => { const v = {}; $$("#m-body [name]").forEach(i => v[i.name] = i.type === "checkbox" ? i.checked : i.value); close(v); };
  });
}
const busy = async (btn, fn) => { btn.disabled = true; const t = btn.textContent; btn.textContent = "Working…"; try { return await fn(); } catch (e) { toast(e.message); } finally { btn.disabled = false; btn.textContent = t; } };

/* ================================================================= SIGN-IN / SHELL */
const LOGIN_ERRORS = { not_linked: "This Google account is not linked to a Lakshmi user. Ask an admin to link your email.",
  google_not_configured: "Google sign-in is not set up yet.", email_unverified: "Your Google email is not verified.", bad_state: "Sign-in expired, try again.",
  access_denied: "Google sign-in was cancelled.", cancelled: "Google sign-in was cancelled.", disabled: "Account disabled.", locked: "Account temporarily locked." };
function showLogin() {
  AUTH.token = null; $("#login").hidden = false; $("#lu").focus();
  const q = new URLSearchParams(location.search);
  if (q.get("login_error")) { $("#lerr").textContent = LOGIN_ERRORS[q.get("login_error")] || q.get("msg") || "Google sign-in failed"; history.replaceState(null, "", "/" + location.hash); }
  fetch("/api/auth/google/config").then(r => r.json()).then(c => { $("#gbtn").classList.toggle("off", !c.enabled); $("#ghint").hidden = c.enabled; }).catch(() => { });
}
$("#login-form").addEventListener("submit", async e => {
  e.preventDefault(); $("#lerr").textContent = "";
  const body = { username: $("#lu").value.trim(), password: $("#lp").value, otp: $("#lotp").value.trim() || null, pin: $("#lpin").value.trim() || null };
  const r = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "same-origin" });
  const j = await r.json();
  if (!r.ok) {
    if (j.mfa_required) { $("#lotp-wrap").hidden = false; $("#lotp").focus(); }
    if (j.pin_required) { $("#lpin-wrap").hidden = false; $("#lpin").value = ""; $("#lpin").focus(); }
    $("#lerr").textContent = j.message || "Sign-in failed"; return;
  }
  AUTH.token = j.access_token; AUTH.user = j.user; $("#lp").value = ""; $("#lotp").value = ""; $("#lpin").value = ""; $("#lpin-wrap").hidden = true; $("#login").hidden = true;
  if (j.must_change_password) sessionStorage.mustChange = "1";
  boot();
});
let shellTimer = null;
function onSignedIn() {
  const u = AUTH.user;
  $("#user-pill").innerHTML = `<b>${esc(u.username)}</b> <span class="muted">${esc(u.role_name)}</span>`;
  $("#logout-btn").hidden = false; $("#kill-btn").hidden = !can("kill_switch");
  $("#logout-btn").onclick = async () => { try { await send("POST", "/api/auth/logout"); } catch (e) { } location.hash = ""; location.reload(); };
  $("#kill-btn").onclick = killDialog;
  if (sessionStorage.mustChange) banner(`You are using an initial password. <a href="#/security">Change it in the Security Center</a>.`);
  clearInterval(shellTimer); shellPoll(); shellTimer = setInterval(shellPoll, 30000);
}
function banner(html, kind = "warn") { const b = $("#banner"); b.className = kind; b.innerHTML = html; b.hidden = !html; }
async function shellPoll() {
  try {
    const [h, a] = await Promise.all([api("/api/health/ready"), api("/api/governance/approvals?status=PENDING")]);
    const pill = $("#engine-pill");
    pill.className = "pill " + (h.trading === "allowed" ? "ok" : "warn");
    pill.textContent = h.trading === "allowed" ? "● Orders on" : "● Orders blocked"; pill.title = h.trading === "allowed" ? "Database, market data and kill switch OK - order entry allowed" : "Order entry blocked (kill switch, database or market data)";
    const n = a.rows.length; const ap = $("#appr-pill"); ap.hidden = !n; ap.textContent = `${n} approval${n > 1 ? "s" : ""} pending`;
    ap.onclick = () => location.hash = "#/audit";
    const ks = await api("/api/riskctl/summary").then(r => r.kill_switch).catch(() => null);
    if (ks && ks.active) banner(`<b>KILL SWITCH ACTIVE</b> since ${ts(ks.activated_at)} — ${esc(ks.reason)}. New orders are blocked; recovery needs an approval (Risk Management).`, "bad");
    else if (!sessionStorage.mustChange) banner("");
  } catch (e) { }
}
async function killDialog() {
  const v = await confirmDialog("Activate the emergency kill switch", `<p>This immediately blocks every new order (paper, shadow and any automated execution) and cancels pending simulated orders.
    The simulated broker <b>cannot liquidate positions</b>; open positions are listed afterwards for manual handling. Re-enabling needs a second user's approval.</p>
    <label class="ctl">Reason<input type="text" name="reason" placeholder="e.g. feed glitch, unexpected fills"></label>`, "Activate kill switch");
  if (!v) return;
  try { const r = await send("POST", "/api/riskctl/kill", { reason: v.reason }); toast(`Kill switch active · ${r.cancelled_orders} orders cancelled`); shellPoll(); route(); } catch (e) { toast(e.message); }
}

/* ================================================================= PORTFOLIO ANALYTICS */
async function portfolioPage() {
  const d = await api("/api/portfolio/overview");
  const p = d.rows[0];
  const w = d.allocation.weights;
  view.innerHTML = `
  <div class="grid g6">${kpi(`ROI ${basis("BACKTEST")}`, fmt.pct(p["ROI_%"], 0), "Jan 2023 → Oct 2026", true)}${kpi("Sharpe", n(p.Sharpe), `Sortino ${n(p.Sortino)}`)}
    ${kpi("Max drawdown", fmt.pct(p["MaxDD_%"]), `Calmar ${n(p.Calmar, 1)}`)}${kpi("Winning days", fmt.pct(p["WinDays_%"]), `Volatility ${fmt.pct(p["Volatility_%"])}`)}
    ${kpi(`Paper equity ${basis("PAPER")}`, fmt.inr(d.paper.paper.equity), `${d.paper.paper.cycles} cycles · ${d.paper.paper.win_cycles} winning`)}
    ${kpi(`Shadow equity ${basis("SHADOW")}`, fmt.inr(d.paper.shadow.equity), `${d.paper.shadow.cycles} cycles`)}</div>
  <div class="callout" style="margin-top:12px">${basis("BACKTEST")} walk-forward history · ${basis("PAPER")}/${basis("SHADOW")} simulated fills on real 1-minute bars ·
    ${basis("LIVE")} ${esc(d.live.note)}.</div>
  <div class="grid g32" style="margin-top:16px">
    <div class="card"><h3>Performance by sleeve ${basis("BACKTEST")}</h3>${table([["Sleeve", r => `<b>${esc(r.name)}</b>`], ["Basis", r => basis(r.basis)], ["CAGR", r => fmt.pct(r["CAGR_%"])],
      ["Sharpe", r => n(r.Sharpe)], ["Sortino", r => n(r.Sortino)], ["Max DD", r => fmt.pct(r["MaxDD_%"])], ["Win days", r => fmt.pct(r["WinDays_%"])],
      ["Profit factor", r => n(r.ProfitFactor)], ["Win rate", r => fmt.pct(r["WinRate_%"])]], d.rows)}</div>
    <div class="card"><h3>Capital allocation</h3><div id="pal" class="chart sm"></div><div class="hint">Target: ${esc(d.allocation.method)}${d.allocation.status ? " · " + esc(d.allocation.status) : ""}</div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Capital utilisation ${basis("BACKTEST")} <span class="muted small">avg ${fmt.pct(d.utilisation.avg_utilisation_pct)}</span></h3><div id="put" class="chart sm"></div></div>
    <div class="card"><h3>Return attribution by year ${basis("BACKTEST")}</h3><div id="patt" class="chart sm"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Allocation optimiser <span class="row">
      <select id="om"><option value="risk_parity">Risk parity</option><option value="inverse_vol">Inverse volatility</option><option value="min_variance">Minimum variance</option>
      <option value="max_sharpe">Max Sharpe (shrunk)</option><option value="equal">Equal weight</option></select>
      <select id="olb"><option>252</option><option>504</option><option>126</option></select>
      <button class="btn" id="ogo">Optimise</button>${can("risk_manage") ? `<button class="btn" id="oprop">Propose for approval</button>` : ""}</span></h3>
    <div class="grid g2"><div id="ores"></div><div id="ocorr" class="chart sm"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>What-if simulator · digital twin ${basis("SIMULATED")}</h3>
    <div class="row">
      <div class="ctl"><label>Capital <b id="vcap">₹10 L</b></label><input type="range" id="scap" min="1" max="100" value="10"></div>
      <div class="ctl"><label>AI sleeve weight <b id="vai">50%</b></label><input type="range" id="sai" min="0" max="100" value="50"></div>
      <div class="ctl"><label>Momentum weight <b id="vmo">50%</b></label><input type="range" id="smo" min="0" max="100" value="50"></div>
      <div class="ctl"><label>Vol target <b id="vvt">off</b></label><input type="range" id="svt" min="0" max="30" value="0"></div>
      <div class="ctl"><label>Drawdown stop <b id="vdd">off</b></label><input type="range" id="sdd" min="0" max="30" value="0"></div>
      <div class="ctl"><label>Extra cost (bps/side) <b id="vco">0</b></label><input type="range" id="sco" min="0" max="30" value="0"></div>
      <div class="ctl"><label>Scenario</label><select id="ssc"><option value="base">Base (history resampled)</option><option value="crash">Market crash day 1</option>
        <option value="stressed_regime">Stressed regime only</option><option value="high_vol">Volatility +50%</option></select></div>
      <div class="ctl"><label>Horizon</label><select id="shz"><option value="252">1 year</option><option value="126">6 months</option><option value="63">3 months</option><option value="504">2 years</option></select></div>
      <button class="btn pri" id="sgo2">Simulate</button></div>
    <div class="grid g32" style="margin-top:12px"><div id="sfan" class="chart"></div><div id="sstat"></div></div></div>`;
  plot("pal", [{ type: "pie", labels: Object.keys(w), values: Object.values(w), hole: .6, marker: { colors: [C.teal, C.amber, C.grey] }, textinfo: "label+percent" }], { showlegend: false, margin: { l: 10, r: 10, t: 10, b: 10 } });
  const u = d.utilisation;
  plot("put", [{ x: u.x, y: u.ai, name: "AI sleeve", stackgroup: "a", line: { color: C.teal } }, { x: u.x, y: u.momentum, name: "Momentum", stackgroup: "a", line: { color: C.amber } }], { yaxis: { ticksuffix: "%", range: [0, 100] } });
  const at = d.attribution.rows, keys = Object.keys(d.attribution.weights);
  plot("patt", keys.map((k, i) => ({ type: "bar", name: k, x: at.map(r => String(r.year)), y: at.map(r => r[k]), marker: { color: [C.teal, C.amber][i] } })), { barmode: "relative", yaxis: { ticksuffix: "%" } });
  let last = null;
  const opt = async () => {
    const r = await post("/api/portfolio/optimise", { method: $("#om").value, lookback: +$("#olb").value }); last = r;
    $("#ores").innerHTML = table([["Strategy", x => esc(x[0])], ["Weight", x => fmt.pct(100 * x[1])], ["Risk share", x => fmt.pct(100 * r.risk_contribution[x[0]])]], Object.entries(r.weights)) +
      `<div class="hint">Expected vol ${fmt.pct(r.expected_vol_pct)} · backtest Sharpe ${n(r.backtest.sharpe)} · CAGR ${fmt.pct(r.backtest.cagr_pct)} · max DD ${fmt.pct(r.backtest.maxdd_pct)}<br>${esc(r.basis)}</div>`;
    plot("ocorr", [{ type: "heatmap", z: r.corr, x: r.names, y: r.names, colorscale: [[0, "#1e3a8a"], [.5, "#ffffff"], [1, "#b91c1c"]], zmin: -1, zmax: 1, text: r.corr.map(a => a.map(v => v.toFixed(2))), texttemplate: "%{text}" }], { margin: { l: 150, b: 60 } });
  };
  $("#ogo").onclick = e => busy(e.target, opt); opt();
  if ($("#oprop")) $("#oprop").onclick = e => busy(e.target, async () => { const r = await post("/api/portfolio/allocation", { method: $("#om").value, lookback: +$("#olb").value }); toast(`Approval #${r.approval.id} requested`); shellPoll(); });
  const lab = () => {
    $("#vcap").textContent = fmt.inr($("#scap").value * 1e5); $("#vai").textContent = $("#sai").value + "%"; $("#vmo").textContent = $("#smo").value + "%";
    $("#vvt").textContent = +$("#svt").value ? $("#svt").value + "%" : "off"; $("#vdd").textContent = +$("#sdd").value ? "-" + $("#sdd").value + "%" : "off"; $("#vco").textContent = $("#sco").value;
  };
  $$("input[type=range]", view).forEach(i => i.oninput = lab); lab();
  const sim = async () => {
    const ai = +$("#sai").value / 100, mo = +$("#smo").value / 100;
    if (ai + mo > 1.0001) { toast("Weights exceed 100% - no leverage allowed"); return; }
    const r = await post("/api/portfolio/simulate", { capital: $("#scap").value * 1e5, weights: { "AI intraday sleeve": ai, "Momentum + 200-day MA": mo },
      vol_target_pct: +$("#svt").value || null, max_dd_stop_pct: +$("#sdd").value || null, cost_bps_extra: +$("#sco").value, scenario: $("#ssc").value, horizon_days: +$("#shz").value });
    const b = r.bands, t = r.t;
    plot("sfan", [{ x: t, y: b["95"], line: { width: 0 }, showlegend: false, hoverinfo: "skip" }, { x: t, y: b["5"], fill: "tonexty", fillcolor: "#2563eb18", line: { width: 0 }, name: "5–95%" },
      { x: t, y: b["75"], line: { width: 0 }, showlegend: false, hoverinfo: "skip" }, { x: t, y: b["25"], fill: "tonexty", fillcolor: "#2563eb38", line: { width: 0 }, name: "25–75%" },
      { x: t, y: b["50"], name: "Median", line: { color: C.teal, width: 2 } }], { xaxis: { title: "trading days" }, yaxis: { tickprefix: "₹" } });
    $("#sstat").innerHTML = `<div class="grid g2">${kpi("Median outcome", fmt.inr(r.final.p50), `5%: ${fmt.inr(r.final.p5)} · 95%: ${fmt.inr(r.final.p95)}`)}${kpi("Chance of a loss", fmt.pct(100 * r.prob_loss), `P(drawdown > 10%) ${fmt.pct(100 * r.prob_dd_over_10)}`)}
      ${kpi("Return range", `${fmt.spct(r.return_pct.p5, 0)} … ${fmt.spct(r.return_pct.p95, 0)}`, `median ${fmt.spct(r.return_pct.p50, 1)}`)}${kpi("Max drawdown", fmt.pct(r.maxdd_pct.p50), `95th pct ${fmt.pct(r.maxdd_pct.p95)}`)}</div>
      <div class="hint"><b>Assumptions</b><ul>${r.assumptions.map(a => `<li>${esc(a)}</li>`).join("")}</ul><i>${esc(r.disclaimer)}</i></div>`;
  };
  $("#sgo2").onclick = e => busy(e.target, sim); sim();
}

/* ================================================================= AI INTELLIGENCE */
async function aiPage() {
  view.innerHTML = `<div class="loader">Computing drift and evaluation (first load takes a few seconds)…</div>`;
  const [d, days] = await Promise.all([api("/api/ai/overview"), api("/api/exec/days")]);
  const ev = await api("/api/ai/evaluation?model=Hybrid");
  const alerts = d.drift_events.filter(e => !e.acknowledged_by);
  view.innerHTML = `
  <div class="grid g6">${kpi("Model integrity", d.integrity.ok ? "Verified" : "MISMATCH", `${Object.keys(d.integrity.versions).length} active artifacts`, d.integrity.ok)}
    ${kpi("Rank IC (baseline)", n(ev.ic_baseline_mean, 3), "2023–2025 daily mean")}${kpi("Rank IC (last 60d)", n(ev.ic_last60, 3), ev.ic_last60 < ev.ic_baseline_mean / 2 ? "deteriorating" : "stable")}
    ${kpi("Prediction drift (PSI)", n(d.prediction_drift.psi, 3), `${d.prediction_drift.status} · 2025 vs last 60d`)}
    ${kpi("Drift alerts", alerts.length, alerts.length ? esc(alerts[0].subject + " · " + alerts[0].kind) : "none open")}
    ${kpi("Top-decile win rate", fmt.pct(100 * d.calibration[d.calibration.length - 1].win), "historical calibration")}</div>
  <div class="card" style="margin-top:16px"><h3>Signal explorer · unseen 2026 days <span class="row"><select id="aday">${days.map(x => `<option>${x}</option>`).join("")}</select><button class="btn pri" id="ago">Explain signals</button></span></h3>
    <div id="asig" class="sigs"><div class="muted">Pick a day to see every signal with its model, confidence, regime, TreeSHAP drivers, explanation and risk check.</div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Concept drift · rolling 60-day rank IC</h3><div id="acd" class="chart sm"></div><div class="hint">Alert when the 60-day IC falls 2 standard errors below its 2023–2025 baseline or below zero.</div></div>
    <div class="card"><h3>Monthly evaluation · hybrid model ${basis("BACKTEST")}</h3><div id="aev" class="chart sm"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Confidence calibration (score decile → realised win rate)</h3><div id="acal" class="chart sm"></div><div class="hint">${esc(d.confidence_formula)}</div></div>
    <div class="card"><h3>Model leaderboard ${basis("BACKTEST")}</h3>${table([["Model", r => `<b>${esc(r.model)}</b>`], ["Accuracy", r => fmt.pct(100 * r.accuracy)], ["F1", r => n(r.f1, 3)], ["AUC", r => n(r.auc, 3)],
      ["Pick win", r => fmt.pct(r.win)]   /* leaderboard win is already a percentage */, ["Sharpe", r => n(r.sharpe)]], d.leaderboard.sort((a, b) => b.sharpe - a.sharpe), { h: 300 })}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Feature drift vs training distribution <button class="btn" id="afd">Load</button></h3><div id="afdt" class="muted small">Standardised mean difference and spread ratio of the live window's features against the training set.</div></div>
    <div class="card"><h3>Drift &amp; model alerts ${can("model_manage") || can("research") ? `<button class="btn" id="achk">Run checks now</button>` : ""}</h3>${table([["When", r => ts(r.ts)], ["Subject", r => esc(r.subject)], ["Kind", r => esc(r.kind)],
      ["Value", r => n(r.value, 4)], ["Threshold", r => n(r.threshold, 4)], ["Severity", r => stat(r.severity)]], d.drift_events, { h: 300 })}</div></div>
  <div class="card" style="margin-top:16px"><h3>Model version history</h3>${table([["Model", r => `<b>${esc(r.name)}</b>`], ["Version", r => esc(r.version)], ["SHA-256", r => `<code>${esc(r.sha256)}</code>`],
    ["Status", r => stat(r.status)], ["Registered", r => ts(r.created_at)], ["Promoted", r => r.promoted_at ? ts(r.promoted_at) + " · " + esc(r.promoted_by) : "–"],
    ["Note", r => esc(r.notes || "")], ["", r => r.status !== "ACTIVE" && can("model_manage") ? `<button class="btn" data-promote="${r.id}">Request activation</button>` : ""]], d.versions)}
    <div class="hint">${esc(d.retraining)}</div></div>
  <div class="card" style="margin-top:16px"><h3>Strategy-wise signal performance ${basis("BACKTEST")}</h3>${table([["Strategy", r => `<b>${esc(r.name)}</b>`], ["Status", r => stat(r.status)],
    ["CAGR", r => fmt.pct(r.cagr_pct)], ["Sharpe", r => n(r.sharpe)], ["Max DD", r => fmt.pct(r.maxdd_pct)], ["Win days", r => fmt.pct(r.win_days_pct)], ["Shadow orders", r => r.shadow_orders]], d.strategies)}</div>`;
  plot("acd", d.concept.map((c, i) => ({ x: c.rolling.x, y: c.rolling.y, name: `${c.model} (${c.status})`, type: "scatter", mode: "lines", line: { color: [C.teal, C.blue, C.violet, C.amber][i], width: c.model === "Hybrid" ? 2.5 : 1.2 } })),
    { yaxis: { title: "rank IC" }, shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 0, y1: 0, line: { color: C.red, dash: "dot" } }] });
  plot("aev", [{ type: "bar", x: ev.monthly.map(m => m.month), y: ev.monthly.map(m => m.ic), name: "Rank IC", marker: { color: ev.monthly.map(m => m.ic > 0 ? C.teal : C.red) } },
    { x: ev.monthly.map(m => m.month), y: ev.monthly.map(m => m.top8_hit), name: "Top-8 hit rate", yaxis: "y2", type: "scatter", mode: "lines", line: { color: C.amber } }],
    { yaxis2: { overlaying: "y", side: "right", tickformat: ".0%", showgrid: false }, hovermode: "x unified" });
  plot("acal", [{ type: "bar", x: d.calibration.map(c => `D${c.dec + 1}`), y: d.calibration.map(c => c.win), marker: { color: C.teal }, text: d.calibration.map(c => `${(100 * c.win).toFixed(1)}%`), textposition: "outside" }],
    { yaxis: { tickformat: ".0%", range: [0.4, 0.62] }, hovermode: "closest", showlegend: false });
  $$("[data-promote]").forEach(b => b.onclick = () => busy(b, async () => { const r = await send("POST", `/api/ai/models/${b.dataset.promote}/promote`, { note: "" }); toast(`Approval #${r.id} requested`); shellPoll(); }));
  if ($("#achk")) $("#achk").onclick = e => busy(e.target, async () => { await send("POST", "/api/ai/drift/check"); route(); });
  $("#afd").onclick = e => busy(e.target, async () => {
    const f = await api("/api/ai/drift/features");
    $("#afdt").innerHTML = `<div class="hint">${f.n_alert} of ${f.n} features in alert · window ${esc(f.window)} · reference: ${esc(f.reference)}</div>` +
      table([["Feature", r => `<code>${esc(r.feature)}</code>`], ["Mean shift (sd)", r => `<span class="${Math.abs(r.smd) > .5 ? "neg" : ""}">${n(r.smd)}</span>`], ["Spread ratio", r => n(r.std_ratio)], ["Status", r => stat(r.status)]], f.rows, { h: 300 });
  });
  const sig = async () => {
    $("#asig").innerHTML = `<div class="loader">Running models and TreeSHAP for ${$("#aday").value}…</div>`;
    const r = await api(`/api/ai/signals?day=${$("#aday").value}`);
    $("#asig").innerHTML = r.signals.map(s => `<div class="sig ${s.selected ? "on" : ""}">
      <div class="sig-h">${symCell(s.symbol)} ${stat(s.signal)} <span class="muted small">${esc(s.model)}</span></div>
      <div class="sig-k"><div><span class="l">Confidence</span><b>${fmt.pct(100 * s.confidence.confidence, 0)}</b><span class="muted small">agreement ${fmt.pct(100 * s.confidence.agreement, 0)}${s.confidence.ood_flag ? " · <span class='neg'>out-of-distribution</span>" : ""}</span></div>
        <div><span class="l">Hist. win rate (decile)</span><b>${fmt.pct(100 * s.confidence.hist_win_rate_decile, 1)}</b><span class="muted small">${n(s.confidence.hist_avg_bps_decile, 1)} bps avg</span></div>
        <div><span class="l">Regime</span><b>${esc(s.regime.label)}</b><span class="muted small">RL exposure ${fmt.pct(100 * s.regime.rl_exposure, 0)}</span></div>
        <div><span class="l">Risk check</span>${s.risk ? `${stat(s.risk.decision)} <span class="muted small">${s.risk.approved_qty}/${s.risk.requested_qty} sh</span>` : `<span class="muted">not traded</span>`}</div></div>
      <div class="shap">${s.top_features.map(f => { const w = Math.min(100, Math.abs(f.contribution) * 1e4 * 2); return `<div class="shap-r"><code>${esc(f.feature)}</code><div class="bar"><i style="width:${w}%;background:${f.contribution > 0 ? C.teal : C.red}"></i></div><span>${(f.contribution * 1e4).toFixed(1)} bps</span></div>`; }).join("")}</div>
      <div class="small">${esc(s.explanation)}</div>
      <div class="muted small">model versions ${esc(Object.entries(s.model_versions).filter(([k]) => ["LightGBM", "MLP", "LSTM", "DQN sizer"].includes(k)).map(([k, v]) => k + " " + v).join(" · "))} · ${ts(s.timestamp)} · ${esc(s.basis)}</div></div>`).join("");
  };
  $("#ago").onclick = e => busy(e.target, sig);
}

/* ================================================================= RISK MANAGEMENT (appended to the Risk Monitor page) */
async function riskInst() {
  const box = document.createElement("div"); view.prepend(box);
  box.innerHTML = `<div class="loader">Loading risk controller…</div>`;
  const [s, v, st] = await Promise.all([api("/api/riskctl/summary"), api("/api/riskctl/var"), api("/api/riskctl/stress")]);
  const ks = s.kill_switch, e = s.exposure;
  box.innerHTML = `
  <div class="card ${ks.active ? "danger" : ""}"><h3>Independent risk controller <span class="row">${stat(ks.active ? "KILL SWITCH ACTIVE" : "TRADING ALLOWED")}
      ${can("kill_switch") && !ks.active ? `<button class="btn kill" id="rk-kill">Kill switch</button>` : ""}${ks.active && (can("kill_switch") || can("risk_manage")) ? `<button class="btn" id="rk-rec">Request recovery</button>` : ""}</span></h3>
    ${ks.active ? `<div class="callout bad">Active since ${ts(ks.activated_at)} by ${esc(ks.activated_by)}: ${esc(ks.reason)} · ${ks.cancelled_orders} pending orders cancelled · positions are <b>not</b> liquidated by the simulated broker.</div>` : ""}
    <div class="grid g6" style="margin-top:8px">${kpi("VaR 99% (1d, hist.)", fmt.pct(v.hist_var_99, 2), `95%: ${fmt.pct(v.hist_var_95, 2)}`)}${kpi("CVaR 99% (1d)", fmt.pct(v.hist_cvar_99, 2), `95%: ${fmt.pct(v.hist_cvar_95, 2)}`)}
      ${kpi("Monte Carlo VaR 99%", fmt.pct(v.mc_var99_1d, 2), `10-day: ${fmt.pct(v.mc_var99_10d, 2)} · ${v.n_sims.toLocaleString()} paths`)}${kpi("Cornish-Fisher VaR 99%", fmt.pct(v.cornish_fisher_var_99, 2), "skew/kurtosis adjusted")}
      ${kpi("Drawdown now", fmt.pct(e.drawdown_now_pct, 2), `max ${fmt.pct(e.max_drawdown_pct)}`)}${kpi("Book VaR 99%", fmt.inr(e.book_var99_rs), "momentum holdings, hist. sim.")}</div>
    <div class="hint">${basis("BACKTEST")} ${esc(v.basis)}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Risk utilisation</h3><div id="ru" class="chart sm"></div></div>
    <div class="card"><h3>Sector exposure (% of capital) · ${esc(e.asof)}</h3><div id="rsec" class="chart sm"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Correlation · current holdings (60d)</h3><div id="rcor" class="chart"></div></div>
    <div class="card"><h3>Monte Carlo 10-day return distribution</h3><div id="rmc" class="chart"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Stress tests · historical</h3>${table([["Scenario", r => esc(r.scenario)], ["Ending", r => esc(r.end)], ["Platform", r => `<span class="${cls(r.Platform)}">${fmt.spct(r.Platform)}</span>`],
      ["Benchmark", r => `<span class="${cls(r.Benchmark)}">${fmt.spct(r.Benchmark)}</span>`], ["Momentum", r => r.Momentum == null ? "–" : fmt.spct(r.Momentum)]], st.historical)}</div>
    <div class="card"><h3>Stress tests · hypothetical</h3>${table([["Scenario", r => esc(r.scenario)], ["Platform", r => r.Platform == null ? "–" : `<span class="${cls(r.Platform)}">${fmt.spct(r.Platform)}</span>`],
      ["Momentum", r => r.Momentum == null ? "–" : fmt.spct(r.Momentum)], ["AI sleeve", r => r["AI sleeve"] == null ? "–" : (r.metric ? fmt.pct(r["AI sleeve"]) + " CAGR" : fmt.spct(r["AI sleeve"]))]], st.hypothetical)}
      <div class="hint">${esc(st.basis)}</div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Liquidity · holdings vs 20-day traded value</h3>${table([["Stock", r => `${symCell(r.sym)}`], ["Sector", r => esc(r.sector)], ["Position", r => fmt.inr(r.value_rs)],
      ["% of ADV", r => n(r.pct_of_adv, 3) + "%"], ["Days to exit @10%", r => n(r.days_to_exit_10pct, 3)], ["1d VaR99", r => fmt.pct(r.var99_1d_pct, 1)]], e.liquidity, { h: 320 })}</div>
    <div class="card"><h3>Risk limits ${can("risk_manage") ? `<span class="muted small">changes need approval</span>` : ""}</h3>${table([["Limit", r => `<code>${esc(r.key)}</code>`], ["Value", r => n(r.value, r.value > 100 ? 0 : 3)],
      ["Meaning", r => `<span class="small">${esc(r.description)}</span>`], ["Updated", r => `<span class="small">${ts(r.updated_at)} · ${esc(r.updated_by)}</span>`],
      ["", r => can("risk_manage") ? `<button class="btn" data-lim="${esc(r.key)}" data-val="${r.value}">Change</button>` : ""]], s.limits, { h: 320 })}</div></div>
  <div class="card" style="margin-top:16px"><h3>Pre-trade authorisation check</h3><div class="row">
      <input type="text" id="az-sym" value="SAIL" style="width:120px"><select id="az-side"><option>BUY</option><option>SELL</option></select>
      <input type="text" id="az-qty" value="500" style="width:90px"><input type="text" id="az-px" value="170" style="width:90px"><input type="text" id="az-day" value="20261021" style="width:110px">
      <button class="btn" id="az-go">Check (dry run)</button></div><div id="az-out" style="margin-top:10px"></div></div>
  <div class="card" style="margin-top:16px"><h3>Recent risk decisions</h3>${table([["Time", r => ts(r.ts)], ["Symbol", r => esc(r.symbol)], ["Strategy", r => esc(r.strategy)], ["Mode", r => esc(r.mode)],
    ["Req.", r => r.requested_qty], ["Appr.", r => r.approved_qty], ["Decision", r => stat(r.decision)], ["Rules", r => `<span class="small">${r.reasons.map(x => esc(x.rule)).join(", ")}</span>`]], s.decisions, { h: 300 })}</div>
  <h3 class="sect">Historical risk monitor ${basis("BACKTEST")}</h3>`;
  plot("ru", [{ type: "bar", orientation: "h", y: e.utilization.map(u => u.limit), x: e.utilization.map(u => u.utilization_pct), marker: { color: e.utilization.map(u => u.utilization_pct > 90 ? C.red : u.utilization_pct > 70 ? C.amber : C.teal) },
    text: e.utilization.map(u => `${u.utilization_pct.toFixed(0)}%`), textposition: "outside" }], { xaxis: { range: [0, 120], ticksuffix: "%" }, margin: { l: 150 }, hovermode: "closest" });
  plot("rsec", [{ type: "treemap", labels: Object.keys(e.sectors), parents: Object.keys(e.sectors).map(() => ""), values: Object.values(e.sectors), texttemplate: "%{label}<br>%{value:.1f}%",
    marker: { colors: Object.values(e.sectors), colorscale: [[0, "#eaf1ff"], [1, "#2563eb"]] } }], { margin: { l: 0, r: 0, t: 0, b: 0 } });
  plot("rcor", [{ type: "heatmap", z: e.corr.z, x: e.corr.symbols, y: e.corr.symbols, zmin: -1, zmax: 1, colorscale: [[0, "#1e3a8a"], [.5, "#ffffff"], [1, "#b91c1c"]] }], { margin: { l: 90, b: 80 }, xaxis: { tickangle: -45 } });
  const h = v.mc_hist_10d;
  plot("rmc", [{ type: "bar", x: h.edges.slice(0, -1).map((x, i) => (x + h.edges[i + 1]) / 2), y: h.counts, marker: { color: h.edges.slice(0, -1).map(x => x < -v.mc_var99_10d ? C.red : C.teal) } }],
    { xaxis: { ticksuffix: "%" }, bargap: 0, hovermode: "closest", showlegend: false });
  if ($("#rk-kill")) $("#rk-kill").onclick = killDialog;
  if ($("#rk-rec")) $("#rk-rec").onclick = async () => { const v2 = await confirmDialog("Request kill-switch recovery", `<label class="ctl">Why is it safe to resume?<input type="text" name="reason"></label>`, "Request approval");
    if (v2) try { const r = await send("POST", "/api/riskctl/kill/recover", { reason: v2.reason }); toast(`Approval #${r.id} requested — another user must approve`); shellPoll(); } catch (er) { toast(er.message); } };
  $$("[data-lim]").forEach(b => b.onclick = async () => {
    const v2 = await confirmDialog(`Change ${b.dataset.lim}`, `<label class="ctl">New value (current ${b.dataset.val})<input type="text" name="value" value="${b.dataset.val}"></label><label class="ctl">Reason<input type="text" name="reason"></label>`, "Request approval");
    if (v2) try { const r = await post("/api/riskctl/limits", { key: b.dataset.lim, value: +v2.value, reason: v2.reason }); toast(`Approval #${r.id} requested`); shellPoll(); } catch (er) { toast(er.message); } });
  $("#az-go").onclick = e2 => busy(e2.target, async () => {
    const r = await post("/api/riskctl/authorize", { symbol: $("#az-sym").value.trim().toUpperCase(), side: $("#az-side").value, qty: +$("#az-qty").value, price: +$("#az-px").value, trade_date: +$("#az-day").value });
    $("#az-out").innerHTML = `<div class="row">${stat(r.decision)} <b>${r.approved_qty}</b> of ${r.requested_qty} shares approved</div>` + table([["Rule", c => `<code>${esc(c.rule)}</code>`], ["Result", c => stat(c.result)], ["Detail", c => esc(c.detail)]], r.checks);
  });
}

/* ================================================================= EXECUTION ANALYTICS */
async function executionPage() {
  const [a, days, cyc, pos] = await Promise.all([api("/api/exec/orders"), api("/api/exec/days"), api("/api/exec/cycles"), api("/api/exec/positions")]);
  view.innerHTML = `
  <div class="grid g6">${kpi(`Orders ${basis("SIMULATED")}`, a.n, Object.entries(a.status_counts).map(([k, v]) => `${k} ${v}`).join(" · ") || "none yet")}
    ${kpi("Avg fill rate", a.avg_fill_rate == null ? "–" : fmt.pct(100 * a.avg_fill_rate))}${kpi("Avg shortfall", a.avg_shortfall_bps == null ? "–" : n(a.avg_shortfall_bps, 1) + " bps", "vs arrival price")}
    ${kpi("Transaction costs", fmt.inr(a.total_charges_rs), "STT, exchange, SEBI, stamp, GST, brokerage")}${kpi("Rejected", a.rejected, "risk + guardrails + data gate")}
    ${kpi("Execution quality", a.avg_quality == null ? "–" : n(a.avg_quality, 0) + " / 100", `latency p50 ${a.latency_ms_p50 == null ? "–" : n(a.latency_ms_p50, 0) + " ms"}`)}</div>
  <div class="callout" style="margin-top:12px">${esc(a.basis)} · broker adapter: <b>${esc(a.broker.adapter)}</b> · liquidation supported: <b>${a.broker.liquidate ? "yes" : "no"}</b> · ${esc(a.broker.note)}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Run an AI trade cycle (full decision chain)</h3><div class="row"><select id="cday">${days.map(x => `<option>${x}</option>`).join("")}</select>
      <select id="cmode"><option value="paper">Paper</option><option value="shadow">Shadow (never routed)</option></select><button class="btn pri" id="cgo" ${can("trade") || can("research") ? "" : "disabled"}>Run cycle</button></div>
      <div id="cout" class="hint">Market data → features → AI prediction → strategy → risk authorisation → execution decision → orders → fills → portfolio. Each stage is hash-chained in the audit store.</div></div>
    <div class="card"><h3>Order ticket ${can("trade") ? "" : `<span class="muted small">needs 'trade'</span>`}</h3><div class="row">
      <input type="text" id="o-sym" value="SAIL" style="width:110px"><select id="o-side"><option>BUY</option><option>SELL</option></select><input type="text" id="o-qty" value="300" style="width:80px">
      <select id="o-algo"><option>VWAP</option><option>TWAP</option><option>MARKET</option></select><select id="o-day">${days.map(x => `<option>${x}</option>`).join("")}</select>
      <select id="o-mode"><option value="paper">paper</option><option value="shadow">shadow</option></select>
      <input type="text" id="o-edge" placeholder="edge bps" style="width:90px"><button class="btn" id="o-est">Estimate</button><button class="btn pri" id="o-sub" ${can("trade") ? "" : "disabled"}>Submit</button></div>
      <div id="o-out" class="small" style="margin-top:8px"></div></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Slippage vs expected (bps)</h3><div id="eslip" class="chart sm"></div></div>
    <div class="card"><h3>Fill rate and quality by order</h3><div id="eq" class="chart sm"></div></div></div>
  <div class="card" style="margin-top:16px"><h3>Order blotter</h3>${table([["#", r => r.id], ["Time", r => ts(r.ts)], ["Day", r => r.trade_date], ["Symbol", r => `${symCell(r.symbol)}`],
    ["Side", r => esc(r.side)], ["Qty", r => r.qty], ["Filled", r => `${r.filled_qty} (${r.qty ? fmt.pct(100 * r.filled_qty / r.qty, 0) : "–"})`], ["Algo", r => esc(r.algo)], ["Mode", r => esc(r.mode)],
    ["Avg price", r => n(r.avg_price)], ["Shortfall", r => r.shortfall_bps == null ? "–" : n(r.shortfall_bps, 1)], ["Costs", r => r.charges_rs == null ? "–" : fmt.inr(r.charges_rs)],
    ["Quality", r => r.quality_score == null ? "–" : n(r.quality_score, 0)], ["Status", r => stat(r.status)], ["Reason", r => `<span class="small">${esc(r.reject_reason || "")}</span>`],
    ["", r => `<button class="btn" data-ord="${r.id}">Lifecycle</button>`]], a.orders, { h: 420 })}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Trade cycles</h3>${table([["Trace", r => `<a href="#/audit" data-trace="${esc(r.trace_id)}"><code>${esc(r.trace_id)}</code></a>`], ["Mode", r => esc(r.mode)], ["Status", r => stat(r.status)],
      ["Net P&L", r => r.summary.net_pnl_rs == null ? "–" : `<span class="${cls(r.summary.net_pnl_rs)}">${fmt.inr(r.summary.net_pnl_rs)}</span>`],
      ["Sim vs backtest", r => r.summary.sleeve_return_pct == null ? esc(r.summary.reason || r.summary.halted_at || "") : `${fmt.spct(r.summary.sleeve_return_pct)} / ${fmt.spct(r.summary.backtest_return_pct)}`]], cyc, { h: 320 })}</div>
    <div class="card"><h3>Positions &amp; ledger</h3>${table([["Mode", r => esc(r.mode)], ["Strategy", r => esc(r.strategy)], ["Symbol", r => esc(r.symbol)], ["Qty", r => r.qty], ["Avg", r => n(r.avg_price)], ["Realised", r => fmt.inr(r.realized_pnl)]], pos.positions.filter(p => p.qty !== 0), { h: 160 })}
      ${table([["Mode", r => esc(r.mode)], ["Strategy", r => esc(r.strategy)], ["Kind", r => esc(r.kind)], ["Amount", r => `<span class="${cls(r.amount)}">${fmt.inr(r.amount)}</span>`]], pos.ledger, { h: 160 })}</div></div>`;
  const f = a.orders.filter(o => o.vs_expected_bps != null);
  plot("eslip", [{ type: "bar", x: f.map(o => `#${o.id} ${o.symbol}`), y: f.map(o => o.vs_expected_bps), name: "vs expected", marker: { color: f.map(o => o.vs_expected_bps > 0 ? C.red : C.teal) } },
    { type: "scatter", mode: "markers", x: f.map(o => `#${o.id} ${o.symbol}`), y: f.map(o => o.shortfall_bps), name: "vs arrival", marker: { color: C.amber } }], { xaxis: { showticklabels: false } });
  plot("eq", [{ type: "scatter", mode: "markers", x: f.map(o => o.fill_rate), y: f.map(o => o.quality_score), text: f.map(o => `#${o.id} ${o.symbol} ${o.algo}`), marker: { color: C.teal, size: 9 } }],
    { xaxis: { title: "fill rate", tickformat: ".0%" }, yaxis: { title: "quality score" }, hovermode: "closest", showlegend: false });
  $$("[data-trace]").forEach(x => x.onclick = () => sessionStorage.trace = x.dataset.trace);
  $$("[data-ord]").forEach(b => b.onclick = async () => {
    const o = await api(`/api/exec/orders/${b.dataset.ord}`);
    confirmDialog(`Order #${o.id} · ${o.symbol} ${o.side} ${o.qty}`, `<div class="small">${table([["Time", e => ts(e.ts)], ["Status", e => stat(e.status)], ["Detail", e => `<code class="small">${esc(e.detail)}</code>`]], o.events)}
      ${table([["Bar", x => ts(x.bar_time)], ["Qty", x => x.qty], ["Price", x => n(x.price)], ["Slice", x => x.slice_no], ["Charges", x => n(x.charges)]], o.fills, { h: 200 })}
      ${o.estimate ? `<div class="hint">Expected ${n(o.estimate.expected_price)} · half-spread ${n(o.estimate.half_spread_bps, 1)} bps · impact ${n(o.estimate.impact_bps, 1)} bps · round trip ${n(o.estimate.roundtrip_cost_bps, 1)} bps</div>` : ""}</div>`, "Close");
  });
  const ord = () => ({ client_order_id: "ui-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), symbol: $("#o-sym").value.trim().toUpperCase(), side: $("#o-side").value, qty: +$("#o-qty").value,
    algo: $("#o-algo").value, trade_date: +$("#o-day").value, mode: $("#o-mode").value, expected_edge_bps: $("#o-edge").value ? +$("#o-edge").value : null });
  $("#o-est").onclick = e => busy(e.target, async () => {
    const r = await post("/api/exec/estimate", ord()), x = r.estimate;
    $("#o-out").innerHTML = `Arrival ${n(x.arrival_price)} (${esc(x.arrival_source)}) → expected ${n(x.expected_price)} · half-spread ${n(x.half_spread_bps, 1)} bps · impact ${n(x.impact_bps, 1)} bps ·
      entry charges ${fmt.inr(x.entry_charges.total)} · exit est. ${fmt.inr(x.exit_charges_est.total)} · <b>round trip ${n(x.roundtrip_cost_bps, 1)} bps (${fmt.inr(x.roundtrip_cost_rs)})</b> ·
      ${(100 * (x.participation_of_adv || 0)).toFixed(3)}% of ADV · venue ${esc(x.venue.venue)}${x.expected_net_bps != null ? ` · net edge <b class="${cls(x.expected_net_bps)}">${n(x.expected_net_bps, 1)} bps</b>` : ""}
      <br>${r.guardrails.length ? `<span class="neg">Guardrails: ${r.guardrails.map(esc).join("; ")}</span>` : `<span class="pos">Passes execution guardrails</span>`} · ${r.schedule.length} child order(s)`;
  });
  $("#o-sub").onclick = e => busy(e.target, async () => { const r = await post("/api/exec/orders", ord()); toast(`Order #${r.id}: ${r.status}${r.reject_reason ? " — " + r.reject_reason : ""}`); route(); });
  $("#cgo").onclick = e => busy(e.target, async () => {
    $("#cout").innerHTML = `<div class="loader">Running the full cycle on real 1-minute bars…</div>`;
    const r = await post("/api/exec/cycle", { day: +$("#cday").value, mode: $("#cmode").value });
    toast(r.status === "COMPLETED" ? `Cycle done: net ${fmt.inr(r.summary.net_pnl_rs)}` : `Cycle ${r.status}: ${r.reason}`); sessionStorage.trace = r.trace_id; route();
  });
}

/* ================================================================= AUDIT & COMPLIANCE */
async function auditPage() {
  const [ap, cyc] = await Promise.all([api("/api/governance/approvals"), api("/api/audit/traces").catch(() => [])]);
  const canAudit = can("audit_view");
  const [ev, vf, comp] = canAudit ? await Promise.all([api("/api/audit/events?limit=300"), api("/api/audit/verify"), api("/api/compliance/controls")]) : [null, null, null];
  const pend = ap.rows.filter(r => r.status === "PENDING");
  view.innerHTML = `
  <div class="grid g4">${kpi("Pending approvals", pend.length, "four-eyes: requester cannot approve", !!pend.length)}${canAudit ? kpi("Audit chain", vf.ok ? `<span class="pos">Intact</span>` : `<span class="neg">BROKEN at #${vf.broken_at}</span>`, `${vf.checked} events verified`) : ""}
    ${kpi("Trade cycles recorded", cyc.length, "full decision chain each")}${canAudit ? kpi("Audit events", ev.total, `<a href="/api/audit/export?fmt=csv" id="expcsv">Export CSV</a> · <a href="/api/audit/export?fmt=json" id="expjson">JSON</a>`) : ""}</div>
  <div class="card" style="margin-top:16px"><h3>Approval workflow</h3>${table([["#", r => r.id], ["Kind", r => `<code>${esc(r.kind)}</code>`], ["Request", r => `<b>${esc(r.title)}</b>`], ["By", r => esc(r.requested_by)], ["When", r => ts(r.requested_at)],
    ["Status", r => stat(r.status)], ["Decided", r => r.decided_by ? `${esc(r.decided_by)} · ${ts(r.decided_at)}` : "–"], ["Result", r => `<span class="small">${esc(JSON.stringify(r.result || "")).slice(0, 160)}</span>`],
    ["", r => r.status === "PENDING" && can("approve") && r.requested_by.toLowerCase() !== AUTH.user.username.toLowerCase() ? `<button class="btn pri" data-ap="${r.id}" data-ok="1">Approve</button><button class="btn" data-ap="${r.id}" data-ok="0">Reject</button>` : ""]], ap.rows, { h: 380 })}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Trade decision chains</h3>${table([["Trace", r => `<a href="#/audit" data-tr="${esc(r.trace_id)}"><code>${esc(r.trace_id)}</code></a>`], ["Day", r => r.trade_date], ["Mode", r => esc(r.mode)], ["Status", r => stat(r.status)], ["By", r => esc(r.requested_by)]], cyc, { h: 300 })}</div>
    <div class="card"><h3>Decision chain <span id="trv"></span></h3><div id="trace" class="muted small">Select a trace to see every stage: market data → features → prediction → strategy → risk → execution → order → fill → portfolio.</div></div></div>
  ${canAudit ? `<div class="card" style="margin-top:16px"><h3>Compliance controls</h3><div class="callout">${esc(comp.note)}</div>${table([["Requirement", r => `<span class="small">${esc(r.requirement)}</span>`], ["Responsible", r => esc(r.responsible)], ["Platform control", r => `<span class="small">${esc(r.platform_control)}</span>`], ["Status", r => stat(r.status.split(" ")[0])]], comp.rows)}</div>
  <div class="card" style="margin-top:16px"><h3>Audit log (tamper-evident) <span class="row"><input type="text" id="af" placeholder="filter action e.g. order, risk, approval"><button class="btn" id="afgo">Filter</button></span></h3><div id="alog">${auditTable(ev.rows)}</div></div>` :
    `<div class="card" style="margin-top:16px">Audit log and compliance view need the 'audit_view' permission.</div>`}`;
  $$("[data-ap]").forEach(b => b.onclick = async () => {
    const ok = b.dataset.ok === "1";
    const v = await confirmDialog(`${ok ? "Approve" : "Reject"} request #${b.dataset.ap}`, `<label class="ctl">Comment<input type="text" name="reason"></label>`, ok ? "Approve" : "Reject");
    if (v) try { const r = await post(`/api/governance/approvals/${b.dataset.ap}/decide`, { approve: ok, reason: v.reason }); toast(`#${r.id}: ${r.status}`); route(); shellPoll(); } catch (er) { toast(er.message); }
  });
  const showTrace = async id => {
    const t = await api(`/api/audit/trace/${encodeURIComponent(id)}`);
    $("#trv").innerHTML = t.verify.ok ? stat("CHAIN VERIFIED") : stat("CHAIN BROKEN");
    $("#trace").innerHTML = `<div class="chain">${t.stages.map(s => `<div class="cstage"><div class="cs-h"><span class="dot">${s.seq}</span><b>${esc(s.stage.replace(/_/g, " "))}</b> ${stat(s.status)} <span class="muted small">${ts(s.ts)}</span></div>
      <code class="small">${esc(JSON.stringify(s.detail)).slice(0, 400)}</code><div class="muted small">hash ${esc(s.hash.slice(0, 16))}…</div></div>`).join("")}</div>`;
  };
  $$("[data-tr]").forEach(a => a.onclick = () => showTrace(a.dataset.tr));
  if (sessionStorage.trace) { showTrace(sessionStorage.trace).catch(() => { }); delete sessionStorage.trace; }
  if (canAudit) {
    $("#afgo").onclick = async () => { const r = await api(`/api/audit/events?limit=300&action=${encodeURIComponent($("#af").value)}`); $("#alog").innerHTML = auditTable(r.rows); };
    [["#expcsv", "csv"], ["#expjson", "json"]].forEach(([id, f]) => $(id).onclick = async e => { e.preventDefault();
      const r = await fetch(`/api/audit/export?fmt=${f}`, { headers: { Authorization: "Bearer " + AUTH.token } }); const b = await r.blob();
      const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = `audit.${f}`; a.click(); });
  }
}
const auditTable = rows => table([["#", r => r.id], ["Time", r => ts(r.ts)], ["Actor", r => esc(r.actor)], ["Action", r => `<code>${esc(r.action)}</code>`], ["Entity", r => `${esc(r.entity || "")} ${esc(r.entity_id || "")}`],
  ["Detail", r => `<span class="small">${esc(JSON.stringify(r.detail)).slice(0, 200)}</span>`], ["Hash", r => `<code class="small">${esc(r.hash.slice(0, 12))}</code>`]], rows, { h: 460 });

/* ================================================================= SECURITY CENTER */
async function securityPage() {
  const [d, meInfo] = await Promise.all([api("/api/security/overview"), api("/api/auth/me")]);
  const admin = can("security_admin");
  view.innerHTML = `
  <div class="grid g6">${kpi("Signed in as", esc(d.me.username), esc(d.me.role_name), true)}${kpi("Active sessions", d.sessions.length, admin ? "all users" : "yours")}
    ${kpi("Failed sign-ins (24h)", d.failed_24h)}${kpi("Security alerts (7d)", d.alerts.length, d.alerts[0] ? esc(d.alerts[0].kind) : "none")}
    ${kpi("MFA", meInfo.mfa_enabled ? `<span class="pos">On</span>` : `<span class="neg">Off</span>`, meInfo.mfa_enabled ? "TOTP authenticator" : "enrol below")}
    ${kpi("API calls logged (7d)", d.access.length >= 200 ? "200+" : d.access.length)}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Account security status</h3>${table([["Check", r => esc(r.check)], ["Status", r => r.ok ? `<span class="pos">✔ OK</span>` : `<span class="neg">✖ action needed</span>`]], d.status)}
      <div class="row" style="margin-top:10px"><button class="btn" id="pwbtn">Change password</button>${meInfo.mfa_enabled ? "" : `<button class="btn pri" id="mfabtn">Enable MFA</button>`}</div><div id="mfaout"></div></div>
    <div class="card"><h3>Your permissions · ${esc(d.me.role_name)}</h3>${table([["Permission", p => `<code>${esc(p)}</code>`], ["Meaning", p => esc(d.permissions[p])]], d.me.permissions)}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Active sessions</h3>${table([["User", s => esc(s.username)], ["Started", s => ts(s.created_at)], ["Last seen", s => ts(s.last_seen)], ["IP", s => esc(s.ip)], ["Client", s => `<span class="small">${esc((s.user_agent || "").slice(0, 40))}</span>`],
      ["", s => `<button class="btn" data-rev="${esc(s.id)}">Revoke</button>`]], d.sessions, { h: 300 })}</div>
    <div class="card"><h3>Security alerts</h3>${table([["When", e => ts(e.ts)], ["Kind", e => `<code>${esc(e.kind)}</code>`], ["User", e => esc(e.username || "")], ["IP", e => esc(e.ip || "")], ["Detail", e => `<span class="small">${esc(JSON.stringify(e.detail))}</span>`]], d.alerts, { h: 300 })}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Recent sign-in activity</h3>${table([["When", e => ts(e.ts)], ["Result", e => e.kind === "login_success" ? `<span class="pos">success</span>` : `<span class="neg">${esc(e.kind.replace("_", " "))}</span>`], ["User", e => esc(e.username || "")], ["IP", e => esc(e.ip || "")], ["Detail", e => `<span class="small">${esc(JSON.stringify(e.detail))}</span>`]], d.logins, { h: 300 })}</div>
    <div class="card"><h3>API access history</h3>${table([["When", a => ts(a.ts)], ["User", a => esc(a.username || "")], ["Request", a => `<code class="small">${esc(a.method)} ${esc(a.path)}</code>`], ["Status", a => `<span class="${a.status >= 400 ? "neg" : ""}">${a.status}</span>`], ["ms", a => n(a.ms, 0)]], d.access, { h: 300 })}</div></div>
  ${admin ? `<div class="card" style="margin-top:16px"><h3>Sign in with Google ${stat(d.google.enabled ? "ENABLED" : "NOT CONFIGURED")}</h3>
    <div class="row"><input type="text" id="gcid" placeholder="OAuth client ID (....apps.googleusercontent.com)" value="${esc(d.google.client_id)}" style="flex:2">
      <input type="password" id="gsec" placeholder="${d.google.client_secret_set ? "client secret stored - enter to replace" : "client secret"}" autocomplete="off" style="flex:1"><button class="btn pri" id="gsave">Save</button></div>
    <div class="hint">In Google Cloud Console &rarr; APIs &amp; Services &rarr; Credentials, create an <b>OAuth client ID</b> (type: Web application) and add this
      <b>Authorised redirect URI</b>: <code>${esc(location.origin)}/api/auth/google/callback</code>. Then link each user's Google email below; only linked users can sign in with Google.
      The secret is stored encrypted in the vault and is never shown again.</div></div>
  <div class="card" style="margin-top:16px"><h3>Users &amp; roles <button class="btn" id="unew">Add user</button></h3>${table([["User", u => `<b>${esc(u.username)}</b>`],
      ["Google email", u => `<span class="small">${esc(u.email || "-")}</span> <button class="btn" data-gmail="${u.id}" data-cur="${esc(u.email || "")}">${u.email ? "Change" : "Link"}</button>`], ["Role", u => `<select data-role="${u.id}">${Object.entries(d.roles).map(([k, v]) => `<option value="${k}" ${k === u.role ? "selected" : ""}>${esc(v.name)}</option>`).join("")}</select>`],
      ["MFA", u => u.mfa_enabled ? "on" : "off"], ["Failed", u => u.failed_count], ["Locked until", u => u.locked_until ? ts(u.locked_until) : "–"], ["Last sign-in", u => u.last_login_at ? `${ts(u.last_login_at)} · ${esc(u.last_login_ip)}` : "–"],
      ["Status", u => u.disabled ? stat("DISABLED") : stat("ACTIVE")], ["", u => `<button class="btn" data-unlock="${u.id}">Unlock</button><button class="btn" data-dis="${u.id}" data-v="${u.disabled ? 0 : 1}">${u.disabled ? "Enable" : "Disable"}</button>${u.mfa_enabled ? `<button class="btn" data-mfar="${u.id}">Reset MFA</button>` : ""}`]], d.users)}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>IP allow-list ${stat(d.ip_whitelist_enabled ? "ENABLED" : "DISABLED")}</h3><div class="row"><input type="text" id="wlc" placeholder="203.0.113.0/24"><input type="text" id="wln" placeholder="note"><button class="btn" id="wladd">Add</button></div>
      ${table([["CIDR", w => `<code>${esc(w.cidr)}</code>`], ["Note", w => esc(w.note)], ["By", w => esc(w.created_by)], ["", w => `<button class="btn" data-wl="${w.id}">Remove</button>`]], d.ip_whitelist)}
      <div class="hint">Enable/disable through Settings (critical setting → approval). Loopback is always allowed so the local console cannot be locked out.</div>
      <div class="row" style="margin-top:8px"><button class="btn" id="wltog">${d.ip_whitelist_enabled ? "Request disable" : "Request enable"}</button></div></div>
    <div class="card"><h3>Broker API credentials (encrypted vault)</h3>${d.credentials ? `<div class="row"><input type="text" id="cp" placeholder="provider e.g. kotak" style="width:120px"><input type="text" id="cn" placeholder="name e.g. api_key" style="width:130px"><input type="password" id="cs" placeholder="secret" autocomplete="off"><button class="btn" id="cadd">Store</button></div>
      ${table([["Provider", c => esc(c.provider)], ["Name", c => esc(c.name)], ["Secret", c => `<code>${esc(c.masked)}</code>`], ["Stored", c => ts(c.created_at)], ["Rotated", c => ts(c.rotated_at)], ["", c => `<button class="btn" data-cdel="${c.id}">Delete</button>`]], d.credentials)}
      <div class="hint">Secrets are Fernet-encrypted with a key derived from the master key outside the project folder. They can be written or rotated, never read back through the API.</div>` : "Needs credentials_manage."}</div></div>` : ""}`;
  $$("[data-rev]").forEach(b => b.onclick = () => busy(b, async () => { await send("DELETE", `/api/security/sessions/${b.dataset.rev}`); route(); }));
  $("#pwbtn").onclick = async () => {
    const v = await confirmDialog("Change password", `<label class="ctl">Current password<input type="password" name="old" autocomplete="current-password"></label><label class="ctl">New password (12+ chars, upper, lower, digit, symbol)<input type="password" name="new" autocomplete="new-password"></label>`, "Change");
    if (v) try { await post("/api/auth/password", { old_password: v.old, new_password: v.new }); delete sessionStorage.mustChange; banner(""); toast("Password changed · other sessions signed out"); route(); } catch (er) { toast(er.message); }
  };
  if ($("#mfabtn")) $("#mfabtn").onclick = e => busy(e.target, async () => {
    const r = await send("POST", "/api/auth/mfa/begin");
    $("#mfaout").innerHTML = `<div class="callout">Add this key to your authenticator app (Google Authenticator, Authy…): <code>${esc(r.secret)}</code><br><span class="small">${esc(r.otpauth_uri)}</span>
      <div class="row" style="margin-top:8px"><input type="text" id="mfacode" placeholder="6-digit code" maxlength="6"><button class="btn pri" id="mfaok">Verify &amp; enable</button></div></div>`;
    $("#mfaok").onclick = () => busy($("#mfaok"), async () => { await post("/api/auth/mfa/confirm", { code: $("#mfacode").value.trim() }); toast("MFA enabled"); route(); });
  });
  if (!admin) return;
  $("#unew").onclick = async () => {
    const v = await confirmDialog("Add user", `<label class="ctl">Username<input type="text" name="username"></label><label class="ctl">Initial password (must be changed at first sign-in)<input type="password" name="password" autocomplete="new-password"></label>
      <label class="ctl">Role<select name="role">${Object.entries(d.roles).map(([k, x]) => `<option value="${k}">${esc(x.name)}</option>`).join("")}</select></label>`, "Create");
    if (v) try { await post("/api/security/users", v); toast("User created"); route(); } catch (er) { toast(er.message); }
  };
  $("#gsave").onclick = e => busy(e.target, async () => {
    await send("PUT", "/api/governance/settings/google_client_id", { value: $("#gcid").value.trim() });
    if ($("#gsec").value) await post("/api/security/credentials", { provider: "google", name: "client_secret", secret: $("#gsec").value });
    $("#gsec").value = ""; toast("Google sign-in settings saved"); route();
  });
  $$("[data-gmail]").forEach(b => b.onclick = async () => {
    const v = await confirmDialog("Link Google account", `<label class="ctl">Google email (leave empty to unlink)<input type="text" name="email" value="${esc(b.dataset.cur)}"></label>`, "Save");
    if (v) try { await send("PUT", `/api/security/users/${b.dataset.gmail}/email`, { email: v.email }); toast("Saved"); route(); } catch (er) { toast(er.message); }
  });
  $$("[data-role]").forEach(s => s.onchange = async () => { try { await send("PATCH", `/api/security/users/${s.dataset.role}`, { role: s.value }); toast("Role changed · user's sessions revoked"); } catch (er) { toast(er.message); route(); } });
  $$("[data-unlock]").forEach(b => b.onclick = () => busy(b, async () => { await send("PATCH", `/api/security/users/${b.dataset.unlock}`, { unlock: true }); route(); }));
  $$("[data-dis]").forEach(b => b.onclick = () => busy(b, async () => { await send("PATCH", `/api/security/users/${b.dataset.dis}`, { disabled: b.dataset.v === "1" }); route(); }));
  $$("[data-mfar]").forEach(b => b.onclick = () => busy(b, async () => { await send("POST", `/api/security/users/${b.dataset.mfar}/mfa_reset`); route(); }));
  $("#wladd").onclick = e => busy(e.target, async () => { await post("/api/security/ip_whitelist", { cidr: $("#wlc").value.trim(), note: $("#wln").value }); route(); });
  $$("[data-wl]").forEach(b => b.onclick = () => busy(b, async () => { await send("DELETE", `/api/security/ip_whitelist/${b.dataset.wl}`); route(); }));
  $("#wltog").onclick = e => busy(e.target, async () => { const r = await send("PUT", "/api/governance/settings/ip_whitelist_enabled", { value: !d.ip_whitelist_enabled }); toast(r.pending ? `Approval #${r.pending.id} requested` : "Applied"); shellPoll(); });
  if ($("#cadd")) $("#cadd").onclick = e => busy(e.target, async () => { const r = await post("/api/security/credentials", { provider: $("#cp").value.trim(), name: $("#cn").value.trim(), secret: $("#cs").value }); $("#cs").value = ""; toast(`Stored as ${r.masked}`); route(); });
  $$("[data-cdel]").forEach(b => b.onclick = () => busy(b, async () => { await send("DELETE", `/api/security/credentials/${b.dataset.cdel}`); route(); }));
}

/* ================================================================= SYSTEM HEALTH */
async function healthPage() {
  const d = await api("/api/system/status");
  const rs = d.resources, rc = d.recovery, l = d.latency;
  view.innerHTML = `
  <div class="grid g6">${kpi("Uptime", rs.uptime_s > 86400 ? n(rs.uptime_s / 86400, 1) + " d" : rs.uptime_s > 3600 ? n(rs.uptime_s / 3600, 1) + " h" : n(rs.uptime_s / 60, 0) + " min", `PID memory ${n(rs.process_rss_mb, 0)} MB`, true)}
    ${kpi("API latency p50 / p95", l.p50_ms == null ? "–" : `${n(l.p50_ms, 1)} / ${n(l.p95_ms, 0)} ms`, `p99 ${l.p99_ms == null ? "–" : n(l.p99_ms, 0) + " ms"} · ${l.requests} requests`)}
    ${kpi("Error rate", fmt.pct(100 * l.error_rate, 2), `${l.errors} server errors`)}${kpi("CPU / memory", `${n(rs.cpu_pct, 0)}% / ${n(rs.mem_pct, 0)}%`, `${rs.threads} threads · disk free ${n(rs.disk_free_gb, 0)} GB`)}
    ${kpi("Last backup", rc.last_backup ? ts(rc.last_backup.ts).slice(5, 16) : "never", rc.rpo_seconds == null ? "RPO –" : `RPO ${n(rc.rpo_seconds / 60, 0)} min · ${esc(rc.last_backup.integrity)}`)}
    ${kpi("Measured RTO", rc.rto_ms == null ? "–" : n(rc.rto_ms, 0) + " ms", rc.last_restore_test ? "restore test " + ts(rc.last_restore_test.ts).slice(5, 16) : "no restore test yet")}</div>
  <div class="grid g4" style="margin-top:16px">${d.services.map(s => `<div class="card svc ${s.status.toLowerCase()}"><div class="row" style="justify-content:space-between"><b>${esc(s.service.replace(/_/g, " "))}</b>${stat(s.status)}</div>
    <div class="muted small">check ${n(s.latency_ms, 1)} ms${d.uptime[s.service] && d.uptime[s.service].availability_pct != null ? ` · availability 24h ${fmt.pct(d.uptime[s.service].availability_pct, 1)}` : ""}</div>
    <code class="small">${esc(JSON.stringify(s.detail)).slice(0, 180)}</code></div>`).join("")}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Latency by endpoint</h3>${table([["Route", r => `<code class="small">${esc(r.route)}</code>`], ["Calls", r => r.n], ["p50", r => n(r.p50_ms, 1)], ["p95", r => n(r.p95_ms, 1)], ["p99", r => n(r.p99_ms, 1)], ["Errors", r => r.errors]], d.routes, { h: 380 })}</div>
    <div class="card"><h3>Background jobs <span class="muted small">never place orders</span></h3>${table([["Job", j => `<code>${esc(j.job)}</code>`], ["Started", j => ts(j.started_at)], ["Status", j => stat(j.status)], ["ms", j => n(j.duration_ms, 0)]], d.jobs, { h: 380 })}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h3>Backups &amp; disaster recovery ${can("security_admin") ? `<span class="row"><button class="btn" id="bk">Back up now</button><button class="btn" id="rt">Run restore test</button></span>` : ""}</h3>
      ${table([["When", b => ts(b.ts)], ["Kind", b => esc(b.kind)], ["Size", b => b.bytes ? n(b.bytes / 1e6, 2) + " MB" : "–"], ["Integrity", b => stat(b.integrity === "ok" ? "OK" : b.integrity || "–")], ["ms", b => n(b.duration_ms, 0)]], rc.backups, { h: 260 })}
      <div class="hint"><b>Recovery procedure</b><ol>${rc.procedure.map(p => `<li>${esc(p)}</li>`).join("")}</ol></div></div>
    <div class="card"><h3>Resilience</h3>${table([["Circuit breaker", b => `<code>${esc(b.name)}</code>`], ["State", b => stat(b.state)], ["Failures", b => b.total_failures], ["Calls", b => b.total_calls], ["Last error", b => `<span class="small">${esc(b.last_error || "")}</span>`]], d.breakers)}
      <div class="hint">Feed interruptions (24h): <b>${d.feed_interruptions_24h}</b> · kill switch: <b>${d.kill_switch ? "ACTIVE" : "off"}</b> · Prometheus metrics at <code>/metrics</code> (localhost or security admin).<br>
      Safe degradation: if the database, data feed or model integrity check fails, order entry and trade cycles stop (fail closed) while read-only analytics keep working.</div></div></div>`;
  if ($("#bk")) $("#bk").onclick = e => busy(e.target, async () => { await send("POST", "/api/system/backup"); route(); });
  if ($("#rt")) $("#rt").onclick = e => busy(e.target, async () => { const r = await send("POST", "/api/system/restore_test"); toast(r.ok ? `Restore test OK in ${n(r.rto_ms, 0)} ms` : "Restore test failed"); route(); });
}

Object.assign(ROUTES, {
  portfolio: ["Portfolio Analytics", portfolioPage], ai: ["AI Intelligence Center", aiPage], risk: ["Risk Management", risk], execution: ["Execution Analytics", executionPage],
  audit: ["Audit & Compliance", auditPage],
  security: ["Security Center", securityPage], health: ["System Health", healthPage],
});
